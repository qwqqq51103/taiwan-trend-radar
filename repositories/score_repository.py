"""評分結果存取層。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from database import TrendItem, TrendScore


class ScoreRepository:
    """管理每日分數。"""

    def __init__(self, session: Session) -> None:
        self.session = session

    def upsert_score(self, item_id: int, score_date: date, payload: dict) -> TrendScore:
        """同日評分結果 upsert。"""
        stmt = select(TrendScore).where(
            TrendScore.item_id == item_id,
            TrendScore.score_date == score_date,
        )
        score = self.session.scalar(stmt)
        values = {
            "growth_score": Decimal(str(payload["growth_score"])),
            "platform_score": Decimal(str(payload["platform_score"])),
            "engagement_score": Decimal(str(payload["engagement_score"])),
            "freshness_score": Decimal(str(payload["freshness_score"])),
            "shooting_score": Decimal(str(payload["shooting_score"])),
            "final_score": Decimal(str(payload["final_score"])),
            "trend_stage": payload["trend_stage"],
            "confidence": payload["confidence"],
            "platform_count": int(payload["platform_count"]),
            "summary": payload["summary"],
        }

        if score is None:
            score = TrendScore(item_id=item_id, score_date=score_date, **values)
            self.session.add(score)
        else:
            for key, value in values.items():
                setattr(score, key, value)
        self.session.flush()
        return score

    def get_top_scores(self, score_date: date, limit: int = 20) -> list[tuple[TrendScore, TrendItem]]:
        """取得指定日期分數最高的項目。"""
        stmt = (
            select(TrendScore, TrendItem)
            .join(TrendItem, TrendItem.id == TrendScore.item_id)
            .options(selectinload(TrendItem.sources))
            .where(TrendScore.score_date == score_date)
            .order_by(desc(TrendScore.final_score), TrendScore.id.asc())
            .limit(limit)
        )
        return list(self.session.execute(stmt).all())

    def get_all_scores(self, score_date: date) -> list[tuple[TrendScore, TrendItem]]:
        """Return every scored item for a date, ordered by score."""
        stmt = (
            select(TrendScore, TrendItem)
            .join(TrendItem, TrendItem.id == TrendScore.item_id)
            .options(selectinload(TrendItem.sources))
            .where(TrendScore.score_date == score_date)
            .order_by(desc(TrendScore.final_score), TrendScore.id.asc())
        )
        return list(self.session.execute(stmt).all())
