"""Keyword configuration for collectors."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from repositories.keyword_repository import KeywordRepository


@dataclass(slots=True)
class KeywordConfig:
    """Keyword payload used by collectors."""

    id: int
    keyword: str
    category: str
    city: str
    weight: Decimal
    notes: str | None = None


class KeywordManager:
    """Load active DB keywords and append curated activity verification terms."""

    DEFAULT_ACTIVITY_KEYWORDS = [
        ("台北 展覽", "展覽", "台北", "公開活動驗證關鍵字"),
        ("台北 市集", "市集", "台北", "公開活動驗證關鍵字"),
        ("台北 快閃", "快閃活動", "台北", "公開活動驗證關鍵字"),
        ("台中 市集", "市集", "台中", "公開活動驗證關鍵字"),
        ("高雄 展覽", "展覽", "高雄", "公開活動驗證關鍵字"),
        ("全台 期間限定", "期間限定活動", "全台", "公開活動驗證關鍵字"),
        ("親子 活動", "親子活動", "全台", "公開活動驗證關鍵字"),
        ("演唱會", "演唱會", "全台", "公開活動驗證關鍵字"),
    ]

    def __init__(self, keyword_repository: KeywordRepository) -> None:
        self.keyword_repository = keyword_repository

    def get_active_keywords(self) -> list[KeywordConfig]:
        """Return active keywords plus built-in public-event verification terms."""
        keywords = self.keyword_repository.get_active_keywords()
        configs = [
            KeywordConfig(
                id=item.id,
                keyword=item.keyword,
                category=item.category,
                city=item.city,
                weight=item.weight,
                notes=item.notes,
            )
            for item in keywords
        ]

        existing = {item.keyword for item in configs}
        next_id = -1
        for keyword, category, city, notes in self.DEFAULT_ACTIVITY_KEYWORDS:
            if keyword in existing:
                continue
            configs.append(
                KeywordConfig(
                    id=next_id,
                    keyword=keyword,
                    category=category,
                    city=city,
                    weight=Decimal("1.00"),
                    notes=notes,
                )
            )
            next_id -= 1
        return configs
