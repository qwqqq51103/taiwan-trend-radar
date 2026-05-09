"""Instagram Graph API collector."""

from __future__ import annotations

from datetime import datetime, timedelta
import hashlib
import re

import requests

from collectors.base_collector import BaseCollector
from config import AppConfig
from keyword_manager import KeywordConfig


class InstagramCollector(BaseCollector):
    """Collect authorized Instagram account media and limited hashtag media."""

    source_name = "instagram"

    def __init__(self, config: AppConfig, logger) -> None:
        self.config = config
        self.logger = logger
        self.session = requests.Session()
        self.session.trust_env = False
        self._logged_disabled = False
        self._media_cache: list[dict] | None = None
        self._hashtag_cache: dict[str, list[dict]] = {}

    def collect(self, keyword: KeywordConfig, window_days: int) -> list[dict]:
        if not self.config.enable_live_collectors:
            return []
        if not self.config.instagram_access_token or not self.config.instagram_business_account_id:
            if not self._logged_disabled:
                self.logger.info("Instagram Graph API not configured; skipping Instagram collector.")
                self._logged_disabled = True
            return []

        cutoff = datetime.now(self.config.timezone) - timedelta(days=window_days)
        records: list[dict] = []
        for media in self._get_account_media():
            if self._is_recent(media.get("timestamp"), cutoff) and self._matches_keyword(media, keyword):
                records.append(self._build_media_record(media, keyword))

        for tag in self._hashtags_for_keyword(keyword):
            for media in self._get_recent_hashtag_media(tag):
                if self._is_recent(media.get("timestamp"), cutoff):
                    records.append(self._build_media_record(media, keyword, hashtag=tag))
        return self._dedupe(records)

    def _get_account_media(self) -> list[dict]:
        if self._media_cache is not None:
            return self._media_cache

        url = self._graph_url(f"{self.config.instagram_business_account_id}/media")
        params = {
            "fields": "id,caption,media_type,media_url,permalink,timestamp,like_count,comments_count",
            "limit": 50,
            "access_token": self.config.instagram_access_token,
        }
        try:
            response = self.session.get(url, params=params, timeout=15)
            response.raise_for_status()
            self._media_cache = response.json().get("data", [])
        except Exception as exc:
            self.logger.exception("Instagram account media request failed: error=%s", exc)
            self._media_cache = []
        return self._media_cache

    def _get_recent_hashtag_media(self, hashtag: str) -> list[dict]:
        normalized = hashtag.lstrip("#").strip()
        if not normalized:
            return []
        if normalized in self._hashtag_cache:
            return self._hashtag_cache[normalized]

        try:
            hashtag_id = self._find_hashtag_id(normalized)
            if not hashtag_id:
                self._hashtag_cache[normalized] = []
                return []

            url = self._graph_url(f"{hashtag_id}/recent_media")
            params = {
                "user_id": self.config.instagram_business_account_id,
                "fields": "id,caption,media_type,media_url,permalink,timestamp,like_count,comments_count",
                "limit": 30,
                "access_token": self.config.instagram_access_token,
            }
            response = self.session.get(url, params=params, timeout=15)
            response.raise_for_status()
            self._hashtag_cache[normalized] = response.json().get("data", [])
        except Exception as exc:
            self.logger.exception("Instagram hashtag media request failed: hashtag=%s, error=%s", normalized, exc)
            self._hashtag_cache[normalized] = []
        return self._hashtag_cache[normalized]

    def _find_hashtag_id(self, hashtag: str) -> str | None:
        url = self._graph_url("ig_hashtag_search")
        params = {
            "user_id": self.config.instagram_business_account_id,
            "q": hashtag,
            "access_token": self.config.instagram_access_token,
        }
        response = self.session.get(url, params=params, timeout=15)
        response.raise_for_status()
        data = response.json().get("data", [])
        if not data:
            return None
        return data[0].get("id")

    def _build_media_record(self, media: dict, keyword: KeywordConfig, hashtag: str | None = None) -> dict:
        caption = media.get("caption") or keyword.keyword
        published_at = self._parse_datetime(media.get("timestamp"))
        like_count = int(media.get("like_count") or 0)
        comment_count = int(media.get("comments_count") or 0)
        return self.build_result(
            source=self.source_name,
            source_keyword=keyword.keyword,
            external_id=f"instagram-{media.get('id')}",
            name=self._title_from_caption(caption),
            category=keyword.category,
            city=keyword.city,
            url=media.get("permalink") or "",
            published_at=published_at,
            mention_count=1,
            post_count=1,
            view_count=0,
            like_count=like_count,
            comment_count=comment_count,
            share_count=0,
            favorite_count=0,
            review_count=0,
            rating=0,
            search_score=12 if hashtag else 8,
            raw_json={"media": media, "matched_hashtag": hashtag},
        )

    def _hashtags_for_keyword(self, keyword: KeywordConfig) -> list[str]:
        configured = self._split_csv(self.config.instagram_hashtags)
        keyword_tags = [token for token in re.split(r"\s+", keyword.keyword) if token]
        return list(dict.fromkeys([*configured, *keyword_tags]))[:30]

    def _matches_keyword(self, media: dict, keyword: KeywordConfig) -> bool:
        text = f"{media.get('caption', '')} {keyword.city} {keyword.category}".lower()
        tokens = [token.lower() for token in re.split(r"\s+", keyword.keyword) if token]
        return any(token in text for token in tokens) or keyword.category.lower() in text

    def _graph_url(self, path: str) -> str:
        version = self.config.instagram_graph_api_version.strip("/") or "v24.0"
        return f"https://graph.facebook.com/{version}/{path.lstrip('/')}"

    @staticmethod
    def _split_csv(value: str) -> list[str]:
        return [part.strip().lstrip("#") for part in value.split(",") if part.strip()]

    @staticmethod
    def _is_recent(timestamp: str | None, cutoff: datetime) -> bool:
        parsed = InstagramCollector._parse_datetime(timestamp)
        return parsed is None or parsed >= cutoff

    @staticmethod
    def _parse_datetime(value: str | None) -> datetime | None:
        if not value:
            return None
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None

    @staticmethod
    def _title_from_caption(caption: str) -> str:
        title = " ".join((caption or "").split())
        return title[:80] or "Instagram media"

    @staticmethod
    def _dedupe(records: list[dict]) -> list[dict]:
        deduped: dict[str, dict] = {}
        for record in records:
            if not record.get("external_id"):
                digest = hashlib.sha256(str(record).encode("utf-8")).hexdigest()[:16]
                record["external_id"] = f"instagram-{digest}"
            deduped[record["external_id"]] = record
        return list(deduped.values())
