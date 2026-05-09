"""News / RSS Collector。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import hashlib
from urllib.parse import quote_plus
from xml.etree import ElementTree

import requests

from collectors.base_collector import BaseCollector
from config import AppConfig
from keyword_manager import KeywordConfig


class NewsCollector(BaseCollector):
    """優先使用公開 RSS 來源蒐集新聞訊號。"""

    source_name = "news"

    def __init__(self, config: AppConfig, logger) -> None:
        self.config = config
        self.logger = logger
        self.session = requests.Session()
        self.session.trust_env = False
        self.disabled_reason: str | None = None

    def collect(self, keyword: KeywordConfig, window_days: int) -> list[dict]:
        if not self.config.enable_live_collectors:
            return self._fallback(keyword, window_days, "fake-mode")
        if self.disabled_reason:
            return self._fallback(keyword, window_days, self.disabled_reason)
        try:
            feed_url = (
                "https://news.google.com/rss/search"
                f"?q={quote_plus(keyword.keyword)}"
                "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
            )
            response = self.session.get(feed_url, timeout=10)
            response.raise_for_status()
            root = ElementTree.fromstring(response.text)
            items = root.findall(".//item")[:8]
            results = []
            seen_external_ids = set()
            cutoff = datetime.now(self.config.timezone) - timedelta(days=window_days)
            for item in items:
                title = item.findtext("title", default="")
                link = item.findtext("link", default="")
                pub_date = item.findtext("pubDate", default="")
                published_at = self._parse_rss_date(pub_date)
                if published_at is not None and published_at < cutoff:
                    continue
                external_id = self._build_external_id(link or title)
                if external_id in seen_external_ids:
                    continue
                seen_external_ids.add(external_id)
                results.append(
                    self.build_result(
                        source=self.source_name,
                        source_keyword=keyword.keyword,
                        external_id=external_id,
                        name=title,
                        category=keyword.category,
                        city=keyword.city,
                        url=link,
                        published_at=published_at,
                        mention_count=1,
                        post_count=1,
                        view_count=0,
                        like_count=0,
                        comment_count=0,
                        share_count=0,
                        favorite_count=0,
                        review_count=0,
                        rating=0,
                        search_score=0,
                        raw_json={"pub_date": pub_date, "link": link},
                    )
                )
            if results:
                return results
            return self._fallback(keyword, window_days, "empty")
        except Exception as exc:
            self.disabled_reason = "source-disabled"
            self.logger.exception("News Collector 失敗: keyword=%s, error=%s", keyword.keyword, exc)
            return self._fallback(keyword, window_days, "exception")

    def _fallback(self, keyword: KeywordConfig, window_days: int, reason: str) -> list[dict]:
        if not self.config.enable_fake_data:
            return []
        return [
            self.build_fake_result(
                keyword=keyword,
                window_days=window_days,
                suffix=f"news-{reason}",
                name=f"{keyword.keyword} 媒體觀察",
                extra={"url": "https://news.google.com/", "mention_count": 2},
            )
        ]

    @staticmethod
    def _parse_rss_date(value: str) -> datetime | None:
        if not value:
            return None
        try:
            parsed = parsedate_to_datetime(value)
            if parsed.tzinfo is None:
                return parsed.replace(tzinfo=timezone.utc)
            return parsed
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _build_external_id(value: str) -> str:
        digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]
        return f"news-{digest}"
