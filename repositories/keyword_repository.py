"""關鍵字存取層。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from database import TrendKeyword


class KeywordRepository:
    """管理趨勢關鍵字。"""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_active_keywords(self) -> list[TrendKeyword]:
        """取得啟用中的關鍵字。"""
        stmt = (
            select(TrendKeyword)
            .where(TrendKeyword.is_active.is_(True))
            .order_by(TrendKeyword.weight.desc(), TrendKeyword.id.asc())
        )
        return list(self.session.scalars(stmt))
