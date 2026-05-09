"""TikTok Research API collector."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re

import requests

from collectors.base_collector import BaseCollector
from config import AppConfig
from keyword_manager import KeywordConfig


class TikTokResearchCollector(BaseCollector):
    """Collect public TikTok video signals through the approved Research API."""

    source_name = "tiktok"
    FIELDS = (
        "id,video_description,create_time,region_code,share_count,view_count,"
        "like_count,comment_count,favorites_count,hashtag_names,username"
    )

    def __init__(self, config: AppConfig, logger) -> None:
        self.config = config
        self.logger = logger
        self.session = requests.Session()
        self.session.trust_env = False
        self._logged_disabled = False
        self._cache: dict[tuple[str, int], list[dict]] = {}

    def collect(self, keyword: KeywordConfig, window_days: int) -> list[dict]:
        if not self.config.enable_live_collectors:
            return []
        if not self.config.tiktok_research_access_token:
            if not self._logged_disabled:
                self.logger.info("TikTok Research API not configured; skipping TikTok collector.")
                self._logged_disabled = True
            return []

        cache_key = (keyword.keyword, window_days)
        if cache_key not in self._cache:
            self._cache[cache_key] = self._query_videos(keyword, window_days)
        return [self._build_video_record(video, keyword) for video in self._cache[cache_key]]

    def _query_videos(self, keyword: KeywordConfig, window_days: int) -> list[dict]:
        end_date = datetime.now(timezone.utc).date()
        start_date = end_date - timedelta(days=min(max(window_days, 1), 30))
        conditions = [
            {"operation": "EQ", "field_name": "keyword", "field_values": [keyword.keyword]},
        ]
        regions = self._split_csv(self.config.tiktok_region_codes)
        if regions:
            conditions.append({"operation": "IN", "field_name": "region_code", "field_values": regions})

        body = {
            "query": {"and": conditions},
            "start_date": start_date.strftime("%Y%m%d"),
            "end_date": end_date.strftime("%Y%m%d"),
            "max_count": 50,
            "is_random": False,
        }
        headers = {
            "Authorization": f"Bearer {self.config.tiktok_research_access_token}",
            "Content-Type": "application/json",
        }
        try:
            response = self.session.post(
                "https://open.tiktokapis.com/v2/research/video/query/",
                params={"fields": self.FIELDS},
                headers=headers,
                json=body,
                timeout=20,
            )
            response.raise_for_status()
            return response.json().get("data", {}).get("videos", [])
        except Exception as exc:
            self.logger.exception("TikTok Research API request failed: keyword=%s, error=%s", keyword.keyword, exc)
            return []

    def _build_video_record(self, video: dict, keyword: KeywordConfig) -> dict:
        video_id = str(video.get("id") or "")
        username = str(video.get("username") or "")
        description = video.get("video_description") or keyword.keyword
        return self.build_result(
            source=self.source_name,
            source_keyword=keyword.keyword,
            external_id=f"tiktok-{video_id}",
            name=self._title_from_description(description),
            category=keyword.category,
            city=keyword.city,
            url=self._video_url(username, video_id),
            published_at=self._parse_create_time(video.get("create_time")),
            mention_count=1,
            post_count=1,
            view_count=int(video.get("view_count") or 0),
            like_count=int(video.get("like_count") or 0),
            comment_count=int(video.get("comment_count") or 0),
            share_count=int(video.get("share_count") or 0),
            favorite_count=int(video.get("favorites_count") or 0),
            review_count=0,
            rating=0,
            search_score=15,
            raw_json={"video": video},
        )

    @staticmethod
    def _video_url(username: str, video_id: str) -> str:
        if username and video_id:
            return f"https://www.tiktok.com/@{username}/video/{video_id}"
        if video_id:
            return f"https://www.tiktok.com/video/{video_id}"
        return "https://www.tiktok.com/"

    @staticmethod
    def _split_csv(value: str) -> list[str]:
        return [part.strip().upper() for part in value.split(",") if part.strip()]

    @staticmethod
    def _parse_create_time(value) -> datetime | None:
        try:
            return datetime.fromtimestamp(int(value), tz=timezone.utc)
        except (TypeError, ValueError, OSError):
            return None

    @staticmethod
    def _title_from_description(value: str) -> str:
        title = " ".join(re.sub(r"#\S+", "", value or "").split())
        return title[:80] or "TikTok video"
