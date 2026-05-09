"""Threads API collector."""

from __future__ import annotations

from datetime import datetime, timedelta
import re

import requests

from collectors.base_collector import BaseCollector
from config import AppConfig
from keyword_manager import KeywordConfig


class ThreadsCollector(BaseCollector):
    """Collect authorized Threads account posts and post insights."""

    source_name = "threads"

    def __init__(self, config: AppConfig, logger) -> None:
        self.config = config
        self.logger = logger
        self.session = requests.Session()
        self.session.trust_env = False
        self._logged_disabled = False
        self._threads_cache: list[dict] | None = None
        self._insights_cache: dict[str, dict[str, int]] = {}

    def collect(self, keyword: KeywordConfig, window_days: int) -> list[dict]:
        if not self.config.enable_live_collectors:
            return []
        if not self.config.threads_access_token:
            if not self._logged_disabled:
                self.logger.info("Threads API not configured; skipping Threads collector.")
                self._logged_disabled = True
            return []

        cutoff = datetime.now(self.config.timezone) - timedelta(days=window_days)
        records: list[dict] = []
        for thread in self._get_threads():
            if not self._is_recent(thread.get("timestamp"), cutoff):
                continue
            if not self._matches_keyword(thread, keyword):
                continue
            records.append(self._build_thread_record(thread, keyword))
        return records

    def _get_threads(self) -> list[dict]:
        if self._threads_cache is not None:
            return self._threads_cache

        url = f"{self.config.threads_api_base_url}/me/threads"
        params = {
            "fields": "id,media_type,media_url,permalink,username,text,timestamp,shortcode,thumbnail_url",
            "limit": 50,
            "access_token": self.config.threads_access_token,
        }
        try:
            response = self.session.get(url, params=params, timeout=15)
            response.raise_for_status()
            self._threads_cache = response.json().get("data", [])
        except Exception as exc:
            self.logger.exception("Threads posts request failed: error=%s", exc)
            self._threads_cache = []
        return self._threads_cache

    def _get_insights(self, thread_id: str) -> dict[str, int]:
        if thread_id in self._insights_cache:
            return self._insights_cache[thread_id]

        url = f"{self.config.threads_api_base_url}/{thread_id}/insights"
        params = {
            "metric": "views,likes,replies,reposts,quotes",
            "access_token": self.config.threads_access_token,
        }
        try:
            response = self.session.get(url, params=params, timeout=15)
            response.raise_for_status()
            values = {}
            for item in response.json().get("data", []):
                metric_name = item.get("name")
                metric_value = 0
                raw_values = item.get("values") or []
                if raw_values:
                    metric_value = int(raw_values[0].get("value") or 0)
                values[str(metric_name)] = metric_value
            self._insights_cache[thread_id] = values
        except Exception as exc:
            self.logger.exception("Threads insights request failed: thread_id=%s, error=%s", thread_id, exc)
            self._insights_cache[thread_id] = {}
        return self._insights_cache[thread_id]

    def _build_thread_record(self, thread: dict, keyword: KeywordConfig) -> dict:
        thread_id = str(thread.get("id") or "")
        text = thread.get("text") or keyword.keyword
        insights = self._get_insights(thread_id)
        replies = int(insights.get("replies") or 0)
        reposts = int(insights.get("reposts") or 0)
        quotes = int(insights.get("quotes") or 0)
        return self.build_result(
            source=self.source_name,
            source_keyword=keyword.keyword,
            external_id=f"threads-{thread_id}",
            name=self._title_from_text(text),
            category=keyword.category,
            city=keyword.city,
            url=thread.get("permalink") or "",
            published_at=self._parse_datetime(thread.get("timestamp")),
            mention_count=1,
            post_count=1,
            view_count=int(insights.get("views") or 0),
            like_count=int(insights.get("likes") or 0),
            comment_count=replies,
            share_count=reposts + quotes,
            favorite_count=0,
            review_count=0,
            rating=0,
            search_score=10,
            raw_json={"thread": thread, "insights": insights},
        )

    def _matches_keyword(self, thread: dict, keyword: KeywordConfig) -> bool:
        text = f"{thread.get('text', '')} {keyword.category} {keyword.city}".lower()
        tokens = [token.lower() for token in re.split(r"\s+", keyword.keyword) if token]
        return any(token in text for token in tokens) or keyword.category.lower() in text

    @staticmethod
    def _is_recent(timestamp: str | None, cutoff: datetime) -> bool:
        parsed = ThreadsCollector._parse_datetime(timestamp)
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
    def _title_from_text(text: str) -> str:
        title = " ".join((text or "").split())
        return title[:80] or "Threads post"
