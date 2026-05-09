"""YouTube Data API collector."""

from __future__ import annotations

from datetime import datetime, timedelta
import re
from zoneinfo import ZoneInfo

import requests

from collectors.base_collector import BaseCollector
from config import AppConfig
from keyword_manager import KeywordConfig


class YouTubeCollector(BaseCollector):
    """Collect YouTube videos and classify likely Shorts."""

    source_name = "youtube"

    def __init__(self, config: AppConfig, logger) -> None:
        self.config = config
        self.logger = logger
        self.session = requests.Session()
        self.session.trust_env = False
        self.disabled_reason: str | None = None

    def collect(self, keyword: KeywordConfig, window_days: int) -> list[dict]:
        if not self.config.enable_live_collectors:
            if self.config.enable_fake_data:
                return [
                    self.build_fake_result(
                        keyword=keyword,
                        window_days=window_days,
                        suffix="youtube-fake-mode",
                        name=f"{keyword.city}{keyword.category} YouTube sample",
                        extra={"url": "https://www.youtube.com/", "search_score": 10 * window_days},
                    )
                ]
            return []
        if self.disabled_reason:
            return (
                [
                    self.build_fake_result(
                        keyword=keyword,
                        window_days=window_days,
                        suffix=f"youtube-{self.disabled_reason}",
                        name=f"{keyword.city}{keyword.category} YouTube sample",
                        extra={"url": "https://www.youtube.com/", "search_score": 10 * window_days},
                    )
                ]
                if self.config.enable_fake_data
                else []
            )
        if not self.config.youtube_api_key:
            if self.config.enable_fake_data:
                return [
                    self.build_fake_result(
                        keyword=keyword,
                        window_days=window_days,
                        suffix="youtube-fallback",
                        name=f"{keyword.city}{keyword.category} YouTube sample",
                        extra={"url": "https://www.youtube.com/", "search_score": 10 * window_days},
                    )
                ]
            return []

        try:
            search_items = self._search_videos(keyword.keyword, window_days)
            if not search_items:
                return []

            video_ids = [item["id"]["videoId"] for item in search_items if item.get("id", {}).get("videoId")]
            details_map = self._fetch_video_details(video_ids)
            results = []
            for item in search_items:
                video_id = item.get("id", {}).get("videoId")
                if not video_id:
                    continue
                search_snippet = item.get("snippet", {})
                details = details_map.get(video_id, {})
                snippet = details.get("snippet") or search_snippet
                stats = details.get("statistics", {})
                content_details = details.get("contentDetails", {})
                duration_seconds = self._parse_iso8601_duration(content_details.get("duration"))
                is_short = self._is_short_candidate(snippet, duration_seconds)
                results.append(
                    self.build_result(
                        source=self.source_name,
                        source_keyword=keyword.keyword,
                        external_id=video_id,
                        name=snippet.get("title", ""),
                        category=keyword.category,
                        city=keyword.city,
                        url=self._video_url(video_id, is_short),
                        published_at=self._parse_datetime(snippet.get("publishedAt")),
                        mention_count=1,
                        post_count=1,
                        view_count=int(stats.get("viewCount", 0) or 0),
                        like_count=int(stats.get("likeCount", 0) or 0),
                        comment_count=int(stats.get("commentCount", 0) or 0),
                        share_count=0,
                        favorite_count=int(stats.get("favoriteCount", 0) or 0),
                        review_count=0,
                        rating=0,
                        search_score=8 if is_short else 0,
                        raw_json={
                            "search": item,
                            "snippet": snippet,
                            "statistics": stats,
                            "contentDetails": content_details,
                            "duration_seconds": duration_seconds,
                            "is_short_candidate": is_short,
                            "youtube_video_duration_filter": self.config.youtube_video_duration,
                        },
                    )
                )
            return results
        except Exception as exc:
            self.disabled_reason = "source-disabled"
            self.logger.exception("YouTube Collector failed: keyword=%s, error=%s", keyword.keyword, exc)
            if self.config.enable_fake_data:
                return [
                    self.build_fake_result(
                        keyword=keyword,
                        window_days=window_days,
                        suffix="youtube-error",
                        name=f"{keyword.keyword} YouTube sample",
                        extra={"url": "https://www.youtube.com/", "search_score": 5 * window_days},
                    )
                ]
            return []

    def _search_videos(self, query: str, window_days: int) -> list[dict]:
        taipei_tz = ZoneInfo(self.config.app_timezone)
        published_after = datetime.now(taipei_tz) - timedelta(days=window_days)
        params = {
            "part": "snippet",
            "q": query,
            "type": "video",
            "order": "date",
            "maxResults": 10,
            "publishedAfter": published_after.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "regionCode": "TW",
            "relevanceLanguage": "zh-Hant",
            "key": self.config.youtube_api_key,
        }
        if self.config.youtube_video_duration in {"short", "medium", "long"}:
            params["videoDuration"] = self.config.youtube_video_duration

        response = self.session.get(
            "https://www.googleapis.com/youtube/v3/search",
            params=params,
            timeout=10,
        )
        response.raise_for_status()
        return response.json().get("items", [])

    def _fetch_video_details(self, video_ids: list[str]) -> dict[str, dict]:
        if not video_ids:
            return {}
        response = self.session.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={
                "part": "snippet,statistics,contentDetails",
                "id": ",".join(video_ids),
                "key": self.config.youtube_api_key,
            },
            timeout=10,
        )
        response.raise_for_status()
        items = response.json().get("items", [])
        return {item["id"]: item for item in items}

    @staticmethod
    def _is_short_candidate(snippet: dict, duration_seconds: int | None) -> bool:
        text = f"{snippet.get('title', '')} {snippet.get('description', '')}".lower()
        if "#shorts" in text or "#short" in text or "youtube shorts" in text:
            return True
        return duration_seconds is not None and duration_seconds <= 60

    @staticmethod
    def _video_url(video_id: str, is_short: bool) -> str:
        if is_short:
            return f"https://www.youtube.com/shorts/{video_id}"
        return f"https://www.youtube.com/watch?v={video_id}"

    @staticmethod
    def _parse_datetime(value: str | None) -> datetime | None:
        if not value:
            return None
        return datetime.fromisoformat(value.replace("Z", "+00:00"))

    @staticmethod
    def _parse_iso8601_duration(value: str | None) -> int | None:
        if not value:
            return None
        match = re.fullmatch(
            r"P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?",
            value,
        )
        if not match:
            return None
        days = int(match.group("days") or 0)
        hours = int(match.group("hours") or 0)
        minutes = int(match.group("minutes") or 0)
        seconds = int(match.group("seconds") or 0)
        return days * 86400 + hours * 3600 + minutes * 60 + seconds
