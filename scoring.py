"""Trend scoring rules."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from math import log1p

from repositories.metric_repository import MetricRepository
from repositories.score_repository import ScoreRepository


@dataclass(slots=True)
class AggregatedDayMetrics:
    """Aggregated signal for one item on one day."""

    signal_score: float = 0.0
    engagement_score: float = 0.0
    platform_count: int = 0


class TrendScorer:
    """Calculate daily trend scores from collected metrics."""

    SHOOTING_CATEGORY_SCORES = {
        "展覽": 90,
        "市集": 88,
        "快閃活動": 92,
        "期間限定活動": 90,
        "打卡景點": 94,
        "親子活動": 86,
        "演唱會": 88,
        "音樂節": 90,
        "音樂": 84,
        "戲劇": 78,
        "舞蹈": 78,
        "獨立音樂": 84,
        "講座": 62,
        "電影": 72,
        "藝文活動": 82,
        "Reels / TikTok / Shorts 話題": 95,
        "Threads 話題討論": 60,
        "IG 打卡場景": 94,
        "聯名 / IP 限定活動": 89,
    }

    CANDIDATE_ONLY_SOURCES = {"event_platform", "public_event"}
    MARKETING_HEAVY_SOURCES = {"event_platform", "public_event", "news"}

    def __init__(self, metric_repository: MetricRepository, score_repository: ScoreRepository, logger, timezone) -> None:
        self.metric_repository = metric_repository
        self.score_repository = score_repository
        self.logger = logger
        self.timezone = timezone

    def calculate_scores(self, score_date: date) -> list[dict]:
        """Calculate and persist scores for all items with recent metrics."""
        start_date = score_date - timedelta(days=7)
        items_with_history = self.metric_repository.get_items_with_history(start_date, score_date)
        score_payloads: list[dict] = []

        for item_id, payload in items_with_history.items():
            item = payload["item"]
            metrics = payload["metrics"]
            if item is None:
                continue

            daily_metrics = self._aggregate_metrics(metrics)
            if score_date not in daily_metrics:
                continue

            today = daily_metrics[score_date]
            yesterday = daily_metrics.get(score_date - timedelta(days=1), AggregatedDayMetrics())
            avg_3 = self._average_signal(daily_metrics, score_date, 3)
            avg_7 = self._average_signal(daily_metrics, score_date, 7)
            history_days = self._history_days_available(daily_metrics, score_date)
            newest_published_at = self._find_newest_published_at(metrics, score_date)
            today_sources = self._today_sources(metrics, score_date)

            growth_score = self._calculate_growth_score(today.signal_score, yesterday.signal_score, avg_3, avg_7)
            platform_score = min(100.0, today.platform_count * 28 + min(today.signal_score, 16))
            engagement_score = min(100.0, log1p(today.engagement_score + 1) * 18)
            freshness_score = self._calculate_freshness_score(item.first_seen_at, newest_published_at, score_date)
            shooting_score = self._calculate_shooting_score(item.category, item.display_name)

            candidate_only = self._is_candidate_only(today_sources)
            if candidate_only:
                growth_score = min(growth_score, 35.0)
                platform_score = min(platform_score, 35.0)

            final_score = (
                growth_score * 0.40
                + platform_score * 0.25
                + engagement_score * 0.20
                + freshness_score * 0.10
                + shooting_score * 0.05
            )

            confidence = self._determine_confidence(today.platform_count, history_days, candidate_only)
            sponsored_suspect = self._is_sponsored_suspect(today_sources, today, today.signal_score)
            trend_stage = self._determine_trend_stage(
                final_score=final_score,
                growth_score=growth_score,
                platform_score=platform_score,
                freshness_score=freshness_score,
                shooting_score=shooting_score,
                sponsored_suspect=sponsored_suspect,
            )

            summary = {
                "display_name": item.display_name,
                "category": item.category,
                "city": item.city,
                "today_signal": round(today.signal_score, 2),
                "yesterday_signal": round(yesterday.signal_score, 2),
                "avg_3_signal": round(avg_3, 2),
                "avg_7_signal": round(avg_7, 2),
                "platforms": sorted(today_sources),
                "history_days": history_days,
                "candidate_only": candidate_only,
                "sponsored_suspect": sponsored_suspect,
            }

            score_payload = {
                "item_id": item_id,
                "score_date": score_date,
                "growth_score": round(growth_score, 2),
                "platform_score": round(platform_score, 2),
                "engagement_score": round(engagement_score, 2),
                "freshness_score": round(freshness_score, 2),
                "shooting_score": round(shooting_score, 2),
                "final_score": round(final_score, 2),
                "trend_stage": trend_stage,
                "confidence": confidence,
                "platform_count": today.platform_count,
                "summary": summary,
            }
            self.score_repository.upsert_score(item_id=item_id, score_date=score_date, payload=score_payload)
            score_payloads.append(score_payload)

        self.logger.info("Score complete: count=%s", len(score_payloads))
        return score_payloads

    def _aggregate_metrics(self, metrics: list) -> dict[date, AggregatedDayMetrics]:
        grouped = defaultdict(lambda: {"signal": 0.0, "engagement": 0.0, "sources": set()})
        for metric in metrics:
            signal = (
                metric.mention_count * 4
                + metric.post_count * 8
                + metric.view_count / 500
                + metric.like_count / 20
                + metric.comment_count / 5
                + metric.share_count / 4
                + metric.favorite_count / 5
                + metric.review_count / 2
                + float(metric.rating) * 6
                + float(metric.search_score)
            )
            engagement = (
                metric.view_count / 1000
                + metric.like_count / 10
                + metric.comment_count * 2
                + metric.share_count * 2.5
                + metric.favorite_count * 1.5
                + metric.review_count
            )
            grouped[metric.metric_date]["signal"] += signal
            grouped[metric.metric_date]["engagement"] += engagement
            grouped[metric.metric_date]["sources"].add(metric.source)

        result = {}
        for metric_date, payload in grouped.items():
            result[metric_date] = AggregatedDayMetrics(
                signal_score=payload["signal"],
                engagement_score=payload["engagement"],
                platform_count=len(payload["sources"]),
            )
        return result

    @staticmethod
    def _average_signal(daily_metrics: dict[date, AggregatedDayMetrics], score_date: date, days: int) -> float:
        values = []
        for offset in range(1, days + 1):
            target_date = score_date - timedelta(days=offset)
            if target_date in daily_metrics:
                values.append(daily_metrics[target_date].signal_score)
        if not values:
            return 0.0
        return sum(values) / len(values)

    @staticmethod
    def _history_days_available(daily_metrics: dict[date, AggregatedDayMetrics], score_date: date) -> int:
        return sum(1 for metric_date in daily_metrics if metric_date < score_date)

    @staticmethod
    def _find_newest_published_at(metrics: list, score_date: date) -> datetime | None:
        published_times = [
            metric.published_at
            for metric in metrics
            if metric.metric_date == score_date and metric.published_at is not None
        ]
        return max(published_times) if published_times else None

    @staticmethod
    def _today_sources(metrics: list, score_date: date) -> set[str]:
        return {metric.source for metric in metrics if metric.metric_date == score_date}

    @staticmethod
    def _calculate_growth_score(today_signal: float, yesterday_signal: float, avg_3: float, avg_7: float) -> float:
        baselines = [value for value in [yesterday_signal, avg_3, avg_7] if value > 0]
        if not baselines:
            return min(45.0, 20.0 + today_signal / 3)

        ratios = [today_signal / baseline for baseline in baselines]
        ratio_component = sum(min(ratio, 4.0) for ratio in ratios) / len(ratios)
        delta_bonus = 0.0
        if today_signal > avg_3 > 0:
            delta_bonus += 12.0
        if today_signal > avg_7 > 0:
            delta_bonus += 12.0
        if today_signal > yesterday_signal > 0:
            delta_bonus += 8.0
        return min(100.0, ratio_component * 20 + delta_bonus)

    def _calculate_freshness_score(
        self,
        first_seen_at: datetime,
        newest_published_at: datetime | None,
        score_date: date,
    ) -> float:
        score = 45.0
        if newest_published_at is not None:
            now_dt = datetime.now(self.timezone)
            time_diff = now_dt - newest_published_at.astimezone(self.timezone)
            hours = max(time_diff.total_seconds() / 3600, 0)
            if hours <= 24:
                score = 95.0
            elif hours <= 72:
                score = 82.0
            elif hours <= 168:
                score = 68.0
            else:
                score = 50.0

        if first_seen_at.astimezone(self.timezone).date() == score_date:
            score = min(100.0, score + 8.0)
        return score

    def _calculate_shooting_score(self, category: str, display_name: str) -> float:
        score = self.SHOOTING_CATEGORY_SCORES.get(category, 65.0)
        visually_rich_keywords = ["快閃", "展覽", "夜景", "打卡", "聯名", "新開幕", "限定", "咖啡", "甜點", "市集"]
        if any(token in display_name for token in visually_rich_keywords):
            score = min(100.0, score + 5.0)
        return score

    @staticmethod
    def _determine_confidence(platform_count: int, history_days: int, candidate_only: bool) -> str:
        if candidate_only:
            return "LOW"
        if platform_count >= 3:
            confidence = "HIGH"
        elif platform_count >= 2:
            confidence = "MEDIUM"
        else:
            confidence = "LOW"

        if history_days == 0:
            return "LOW"
        if history_days < 2 and confidence == "HIGH":
            return "MEDIUM"
        return confidence

    @classmethod
    def _is_candidate_only(cls, today_sources: set[str]) -> bool:
        return bool(today_sources) and today_sources.issubset(cls.CANDIDATE_ONLY_SOURCES)

    @classmethod
    def _is_sponsored_suspect(cls, today_sources: set[str], today: AggregatedDayMetrics, today_signal: float) -> bool:
        if today_sources and today_sources.issubset(cls.MARKETING_HEAVY_SOURCES):
            return True
        if today.platform_count == 1 and today_signal > 60 and today.engagement_score < 20:
            return True
        return False

    @staticmethod
    def _determine_trend_stage(
        final_score: float,
        growth_score: float,
        platform_score: float,
        freshness_score: float,
        shooting_score: float,
        sponsored_suspect: bool,
    ) -> str:
        if sponsored_suspect:
            return "E_SPONSORED_SUSPECT"
        if final_score >= 80 and growth_score < 60 and platform_score >= 70:
            return "A_ALREADY_VIRAL"
        if growth_score >= 68 and platform_score >= 45:
            return "B_FAST_GROWING"
        if growth_score >= 45 and platform_score >= 25:
            return "C_EARLY_SIGNAL"
        if freshness_score >= 75 and shooting_score >= 75:
            return "D_HIGH_POTENTIAL"
        return "F_NOT_RECOMMENDED"
