"""每日指標存取層。"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from database import TrendItem, TrendMetricDaily


class MetricRepository:
    """處理每日指標寫入與查詢。"""

    def __init__(self, session: Session) -> None:
        self.session = session

    def save_daily_metric(self, item_id: int, metric_date: date, record: dict) -> TrendMetricDaily:
        """同日同來源做 upsert，並合併指標數值。"""
        stmt = select(TrendMetricDaily).where(
            TrendMetricDaily.item_id == item_id,
            TrendMetricDaily.source == record["source"],
            TrendMetricDaily.metric_date == metric_date,
        )
        metric = self.session.scalar(stmt)
        if metric is None:
            metric = TrendMetricDaily(
                item_id=item_id,
                source=record["source"],
                metric_date=metric_date,
                mention_count=max(int(record.get("mention_count", 0)), 0),
                post_count=max(int(record.get("post_count", 0)), 0),
                view_count=max(int(record.get("view_count", 0)), 0),
                like_count=max(int(record.get("like_count", 0)), 0),
                comment_count=max(int(record.get("comment_count", 0)), 0),
                share_count=max(int(record.get("share_count", 0)), 0),
                favorite_count=max(int(record.get("favorite_count", 0)), 0),
                review_count=max(int(record.get("review_count", 0)), 0),
                rating=Decimal(str(record.get("rating", 0) or 0)),
                search_score=Decimal(str(record.get("search_score", 0) or 0)),
                published_at=record.get("published_at"),
                raw_json=record.get("raw_json"),
            )
            self.session.add(metric)
            self.session.flush()
            return metric

        metric.mention_count += max(int(record.get("mention_count", 0)), 0)
        metric.post_count += max(int(record.get("post_count", 0)), 0)
        metric.view_count = max(metric.view_count, max(int(record.get("view_count", 0)), 0))
        metric.like_count = max(metric.like_count, max(int(record.get("like_count", 0)), 0))
        metric.comment_count = max(metric.comment_count, max(int(record.get("comment_count", 0)), 0))
        metric.share_count = max(metric.share_count, max(int(record.get("share_count", 0)), 0))
        metric.favorite_count = max(metric.favorite_count, max(int(record.get("favorite_count", 0)), 0))
        metric.review_count = max(metric.review_count, max(int(record.get("review_count", 0)), 0))
        metric.rating = max(metric.rating, Decimal(str(record.get("rating", 0) or 0)))
        metric.search_score = max(metric.search_score, Decimal(str(record.get("search_score", 0) or 0)))
        metric.published_at = record.get("published_at") or metric.published_at
        metric.raw_json = record.get("raw_json") or metric.raw_json
        self.session.flush()
        return metric

    def get_metrics_for_range(self, start_date: date, end_date: date) -> list[TrendMetricDaily]:
        """取得指定日期範圍內的 metrics。"""
        stmt = (
            select(TrendMetricDaily)
            .where(TrendMetricDaily.metric_date >= start_date, TrendMetricDaily.metric_date <= end_date)
            .order_by(TrendMetricDaily.item_id.asc(), TrendMetricDaily.metric_date.asc())
        )
        return list(self.session.scalars(stmt))

    def get_items_with_history(self, start_date: date, end_date: date) -> dict[int, dict]:
        """回傳評分所需的 item 與其歷史 metrics。"""
        metrics = self.get_metrics_for_range(start_date, end_date)
        item_ids = sorted({metric.item_id for metric in metrics})
        items = {}
        if not item_ids:
            return items

        item_stmt = select(TrendItem).where(TrendItem.id.in_(item_ids))
        item_map = {item.id: item for item in self.session.scalars(item_stmt)}

        result: dict[int, dict] = defaultdict(lambda: {"item": None, "metrics": []})
        for metric in metrics:
            result[metric.item_id]["item"] = item_map.get(metric.item_id)
            result[metric.item_id]["metrics"].append(metric)
        return dict(result)
