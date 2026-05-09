"""Collector 抽象基底。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any
import hashlib

from keyword_manager import KeywordConfig


class BaseCollector(ABC):
    """所有 collector 共用的抽象介面。"""

    source_name = "base"

    @abstractmethod
    def collect(self, keyword: KeywordConfig, window_days: int) -> list[dict]:
        """依關鍵字與觀察區間蒐集資料。"""

    @staticmethod
    def default_result() -> dict:
        """產生標準回傳格式骨架。"""
        return {
            "source": "",
            "source_keyword": "",
            "external_id": "",
            "name": "",
            "category": "",
            "city": "",
            "url": "",
            "published_at": None,
            "mention_count": 0,
            "post_count": 0,
            "view_count": 0,
            "like_count": 0,
            "comment_count": 0,
            "share_count": 0,
            "favorite_count": 0,
            "review_count": 0,
            "rating": 0,
            "search_score": 0,
            "raw_json": {},
        }

    def build_result(self, **kwargs: Any) -> dict:
        """建立符合統一格式的結果。"""
        result = self.default_result()
        result.update(kwargs)
        return result

    def build_fake_result(
        self,
        keyword: KeywordConfig,
        window_days: int,
        suffix: str,
        name: str,
        extra: dict | None = None,
    ) -> dict:
        """建立假資料，用於 API 不可用時測試流程。"""
        payload = extra or {}
        digest = hashlib.md5(f"{self.source_name}-{keyword.keyword}-{suffix}".encode("utf-8")).hexdigest()[:16]
        return self.build_result(
            source=self.source_name,
            source_keyword=keyword.keyword,
            external_id=f"{self.source_name}-{digest}",
            name=name,
            category=keyword.category,
            city=keyword.city,
            url=payload.get("url", ""),
            published_at=payload.get("published_at", datetime.now().astimezone()),
            mention_count=payload.get("mention_count", 1),
            post_count=payload.get("post_count", 1),
            view_count=payload.get("view_count", 1000 * window_days),
            like_count=payload.get("like_count", 80 * window_days),
            comment_count=payload.get("comment_count", 12 * window_days),
            share_count=payload.get("share_count", 10 * window_days),
            favorite_count=payload.get("favorite_count", 5 * window_days),
            review_count=payload.get("review_count", 0),
            rating=payload.get("rating", 0),
            search_score=payload.get("search_score", 0),
            raw_json=payload,
        )
