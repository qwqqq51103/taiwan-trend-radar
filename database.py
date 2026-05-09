"""資料庫模型與連線管理。"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from typing import Generator

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    DECIMAL,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    func,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

from config import AppConfig


class Base(DeclarativeBase):
    """SQLAlchemy Base。"""


class TrendKeyword(Base):
    """關鍵字資料表。"""

    __tablename__ = "trend_keywords"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    keyword: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False, default="全台")
    weight: Mapped[Decimal] = mapped_column(DECIMAL(8, 2), nullable=False, default=Decimal("1.00"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class TrendItem(Base):
    """跨來源整合後的趨勢項目。"""

    __tablename__ = "trend_items"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    normalized_name: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False, default="全台")
    canonical_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    primary_source: Mapped[str | None] = mapped_column(String(100), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    sources: Mapped[list["TrendItemSource"]] = relationship(back_populates="item", cascade="all, delete-orphan")
    metrics: Mapped[list["TrendMetricDaily"]] = relationship(back_populates="item", cascade="all, delete-orphan")
    scores: Mapped[list["TrendScore"]] = relationship(back_populates="item", cascade="all, delete-orphan")


class TrendItemSource(Base):
    """來源平台對應表。"""

    __tablename__ = "trend_item_sources"
    __table_args__ = (UniqueConstraint("source", "external_id", name="uq_source_external"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("trend_items.id", ondelete="CASCADE"), nullable=False)
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    source_keyword: Mapped[str] = mapped_column(String(255), nullable=False)
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    raw_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    item: Mapped[TrendItem] = relationship(back_populates="sources")


class TrendMetricDaily(Base):
    """每日來源指標。"""

    __tablename__ = "trend_metrics_daily"
    __table_args__ = (UniqueConstraint("item_id", "source", "metric_date", name="uq_metrics_daily"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("trend_items.id", ondelete="CASCADE"), nullable=False)
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    metric_date: Mapped[date] = mapped_column(Date, nullable=False)
    mention_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    post_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    view_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    like_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    comment_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    share_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    favorite_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    review_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    rating: Mapped[Decimal] = mapped_column(DECIMAL(4, 2), nullable=False, default=Decimal("0.00"))
    search_score: Mapped[Decimal] = mapped_column(DECIMAL(8, 2), nullable=False, default=Decimal("0.00"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    raw_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    item: Mapped[TrendItem] = relationship(back_populates="metrics")


class TrendScore(Base):
    """每日評分結果。"""

    __tablename__ = "trend_scores"
    __table_args__ = (UniqueConstraint("item_id", "score_date", name="uq_scores_daily"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("trend_items.id", ondelete="CASCADE"), nullable=False)
    score_date: Mapped[date] = mapped_column(Date, nullable=False)
    growth_score: Mapped[Decimal] = mapped_column(DECIMAL(8, 2), nullable=False, default=Decimal("0.00"))
    platform_score: Mapped[Decimal] = mapped_column(DECIMAL(8, 2), nullable=False, default=Decimal("0.00"))
    engagement_score: Mapped[Decimal] = mapped_column(DECIMAL(8, 2), nullable=False, default=Decimal("0.00"))
    freshness_score: Mapped[Decimal] = mapped_column(DECIMAL(8, 2), nullable=False, default=Decimal("0.00"))
    shooting_score: Mapped[Decimal] = mapped_column(DECIMAL(8, 2), nullable=False, default=Decimal("0.00"))
    final_score: Mapped[Decimal] = mapped_column(DECIMAL(8, 2), nullable=False, default=Decimal("0.00"))
    trend_stage: Mapped[str] = mapped_column(String(50), nullable=False)
    confidence: Mapped[str] = mapped_column(String(20), nullable=False)
    platform_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    item: Mapped[TrendItem] = relationship(back_populates="scores")


class TrendReport(Base):
    """每日產出的文字報告。"""

    __tablename__ = "trend_reports"
    __table_args__ = (UniqueConstraint("report_date", "report_type", name="uq_report_daily"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    report_date: Mapped[date] = mapped_column(Date, nullable=False)
    report_type: Mapped[str] = mapped_column(String(50), nullable=False, default="daily")
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_items: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class TrendEmailLog(Base):
    """寄信紀錄。"""

    __tablename__ = "trend_email_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    log_date: Mapped[date] = mapped_column(Date, nullable=False)
    receiver_email: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())


def create_db_engine(config: AppConfig) -> Engine:
    """建立資料庫引擎。"""
    return create_engine(
        config.sqlalchemy_url,
        connect_args={"connection_timeout": config.mysql_connect_timeout},
        pool_pre_ping=True,
        future=True,
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """建立 session factory。"""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


@contextmanager
def session_scope(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    """統一交易管理。"""
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
