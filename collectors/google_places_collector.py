"""Google Places Collector。"""

from __future__ import annotations

from datetime import datetime
from urllib.parse import quote_plus

import requests

from collectors.base_collector import BaseCollector
from config import AppConfig
from keyword_manager import KeywordConfig


class GooglePlacesCollector(BaseCollector):
    """透過 Google Places API 蒐集地點與評論訊號。"""

    source_name = "google_places"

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
        if not self.config.google_maps_api_key:
            return self._fallback(keyword, window_days, "missing-key")

        try:
            query = f"{keyword.keyword} {keyword.city}".strip()
            response = self.session.get(
                "https://maps.googleapis.com/maps/api/place/textsearch/json",
                params={
                    "query": query,
                    "language": "zh-TW",
                    "region": "tw",
                    "key": self.config.google_maps_api_key,
                },
                timeout=10,
            )
            response.raise_for_status()
            items = response.json().get("results", [])[:8]
            results = []
            for item in items:
                place_id = item.get("place_id")
                name = item.get("name", "")
                maps_url = f"https://www.google.com/maps/search/?api=1&query={quote_plus(name)}&query_place_id={place_id}"
                formatted_address = item.get("formatted_address", "")
                results.append(
                    self.build_result(
                        source=self.source_name,
                        source_keyword=keyword.keyword,
                        external_id=place_id or f"place-{keyword.id}-{name}",
                        name=name,
                        category=keyword.category,
                        city=keyword.city,
                        url=maps_url,
                        published_at=datetime.now(self.config.timezone),
                        mention_count=1,
                        post_count=1,
                        view_count=0,
                        like_count=0,
                        comment_count=0,
                        share_count=0,
                        favorite_count=0,
                        review_count=int(item.get("user_ratings_total", 0) or 0),
                        rating=float(item.get("rating", 0) or 0),
                        search_score=0,
                        raw_json={
                            "address": formatted_address,
                            "types": item.get("types", []),
                            "business_status": item.get("business_status"),
                        },
                    )
                )
            return results
        except Exception as exc:
            self.disabled_reason = "source-disabled"
            self.logger.exception("Google Places Collector 失敗: keyword=%s, error=%s", keyword.keyword, exc)
            return self._fallback(keyword, window_days, "exception")

    def _fallback(self, keyword: KeywordConfig, window_days: int, reason: str) -> list[dict]:
        if not self.config.enable_fake_data:
            return []
        return [
            self.build_fake_result(
                keyword=keyword,
                window_days=window_days,
                suffix=f"places-{reason}",
                name=f"{keyword.city}{keyword.category} 熱門地標",
                extra={
                    "url": "https://www.google.com/maps",
                    "review_count": 120 * window_days,
                    "rating": 4.6,
                },
            )
        ]
