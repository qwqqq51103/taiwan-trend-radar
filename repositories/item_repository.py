"""趨勢項目存取層。"""

from __future__ import annotations

import re
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from database import TrendItem, TrendItemSource


class ItemRepository:
    """管理趨勢項目與來源映射。"""

    def __init__(self, session: Session) -> None:
        self.session = session

    @staticmethod
    def normalize_name(name: str) -> str:
        """保守正規化名稱，避免過度合流。"""
        normalized = name.strip().lower()
        normalized = re.sub(r"\s+", " ", normalized)
        normalized = re.sub(r"[^\w\u4e00-\u9fff]+", "", normalized)
        return normalized or name.strip().lower()

    def _find_existing_item(self, normalized_name: str, category: str, city: str) -> TrendItem | None:
        stmt = select(TrendItem).where(
            TrendItem.normalized_name == normalized_name,
            TrendItem.category == category,
            TrendItem.city == city,
        )
        return self.session.scalar(stmt)

    def _find_source_mapping(self, source: str, external_id: str) -> TrendItemSource | None:
        stmt = select(TrendItemSource).where(
            TrendItemSource.source == source,
            TrendItemSource.external_id == external_id,
        )
        return self.session.scalar(stmt)

    def upsert_item_and_source(self, record: dict, now_dt: datetime) -> TrendItem:
        """依來源與外部 ID 建立或更新 item。"""
        existing_source = self._find_source_mapping(record["source"], record["external_id"])
        if existing_source:
            item = existing_source.item
            item.display_name = record["name"]
            item.canonical_url = record.get("url") or item.canonical_url
            item.last_seen_at = now_dt
            existing_source.source_keyword = record["source_keyword"]
            existing_source.name = record["name"]
            existing_source.url = record.get("url")
            existing_source.published_at = record.get("published_at")
            existing_source.raw_json = record.get("raw_json")
            self.session.flush()
            return item

        normalized_name = self.normalize_name(record["name"])
        item = self._find_existing_item(normalized_name, record["category"], record["city"])
        if item is None:
            item = TrendItem(
                normalized_name=normalized_name,
                display_name=record["name"],
                category=record["category"],
                city=record["city"],
                canonical_url=record.get("url"),
                primary_source=record["source"],
                first_seen_at=now_dt,
                last_seen_at=now_dt,
            )
            self.session.add(item)
            self.session.flush()
        else:
            item.display_name = record["name"]
            item.canonical_url = record.get("url") or item.canonical_url
            item.last_seen_at = now_dt

        source_mapping = TrendItemSource(
            item_id=item.id,
            source=record["source"],
            source_keyword=record["source_keyword"],
            external_id=record["external_id"],
            name=record["name"],
            url=record.get("url"),
            published_at=record.get("published_at"),
            raw_json=record.get("raw_json"),
        )
        self.session.add(source_mapping)
        self.session.flush()
        return item
