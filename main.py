"""Taiwan Trend Radar command entrypoint."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
import hashlib
import time

from sqlalchemy.exc import IntegrityError

from ai_reporter import AIReporter
from collectors.event_platform_collector import EventPlatformCollector
from collectors.google_places_collector import GooglePlacesCollector
from collectors.google_trends_collector import GoogleTrendsCollector
from collectors.instagram_collector import InstagramCollector
from collectors.news_collector import NewsCollector
from collectors.public_event_collector import PublicEventCollector
from collectors.threads_collector import ThreadsCollector
from collectors.tiktok_research_collector import TikTokResearchCollector
from collectors.youtube_collector import YouTubeCollector
from config import AppConfig, ensure_runtime_directories
from database import Base, create_db_engine, create_session_factory, session_scope
from email_sender import EmailSender
from keyword_manager import KeywordManager
from logger_config import setup_logger
from repositories.item_repository import ItemRepository
from repositories.keyword_repository import KeywordRepository
from repositories.metric_repository import MetricRepository
from repositories.report_repository import ReportRepository
from repositories.score_repository import ScoreRepository
from scoring import TrendScorer


class TrendRadarApp:
    """Application service for collect, score, report, send, and daily workflows."""

    WINDOWS = (1, 3, 7)

    def __init__(self, config: AppConfig, logger) -> None:
        self.config = config
        self.logger = logger
        self.engine = create_db_engine(config)
        self.session_factory = create_session_factory(self.engine)

    def initialize_schema(self) -> None:
        try:
            Base.metadata.create_all(self.engine)
        except Exception as exc:
            self.logger.warning("Auto schema creation failed. Import SQL manually if needed: %s", exc)

    def run_collect(self, metric_date: date | None = None) -> dict:
        metric_date = metric_date or datetime.now(self.config.timezone).date()
        self.logger.info("Collect start: metric_date=%s", metric_date)
        collectors = self._build_collectors()
        total_records = 0
        total_errors = 0
        total_duplicates = 0
        seen_source_ids = set()
        source_stats = defaultdict(lambda: {"fetched": 0, "written": 0, "duplicates": 0, "errors": 0})

        with session_scope(self.session_factory) as session:
            keyword_manager = KeywordManager(KeywordRepository(session))
            item_repository = ItemRepository(session)
            metric_repository = MetricRepository(session)
            self.logger.info("Loading active keywords")
            keywords = keyword_manager.get_active_keywords()
            self.logger.info(
                "Loaded active keywords: count=%s, collectors=%s, live_collectors=%s, fake_data=%s",
                len(keywords),
                ",".join(collector.source_name for collector in collectors),
                self.config.enable_live_collectors,
                self.config.enable_fake_data,
            )
            now_dt = datetime.now(self.config.timezone)

            for keyword_index, keyword in enumerate(keywords, start=1):
                for collector in collectors:
                    for window_days in self.WINDOWS:
                        started_at = time.monotonic()
                        self.logger.info(
                            "Collect source start: keyword=%s/%s '%s', collector=%s, window_days=%s",
                            keyword_index,
                            len(keywords),
                            keyword.keyword,
                            collector.source_name,
                            window_days,
                        )
                        try:
                            records = collector.collect(keyword, window_days)
                        except Exception as exc:
                            total_errors += 1
                            source_stats[collector.source_name]["errors"] += 1
                            self.logger.exception(
                                "Collector failed: collector=%s, keyword=%s, window_days=%s, error=%s",
                                collector.source_name,
                                keyword.keyword,
                                window_days,
                                exc,
                            )
                            continue

                        elapsed_seconds = time.monotonic() - started_at
                        source_stats[collector.source_name]["fetched"] += len(records)
                        self.logger.info(
                            "Collect source done: keyword=%s, collector=%s, window_days=%s, records=%s, elapsed=%.2fs",
                            keyword.keyword,
                            collector.source_name,
                            window_days,
                            len(records),
                            elapsed_seconds,
                        )

                        for record in records:
                            try:
                                sanitized = self._sanitize_record(record, keyword)
                                source_key = (sanitized["source"], sanitized["external_id"])
                                if source_key in seen_source_ids:
                                    total_duplicates += 1
                                    source_stats[collector.source_name]["duplicates"] += 1
                                    self.logger.info(
                                        "Duplicate source skipped in current run: collector=%s, keyword=%s, window_days=%s, external_id=%s",
                                        collector.source_name,
                                        keyword.keyword,
                                        window_days,
                                        sanitized["external_id"],
                                    )
                                    continue
                                with session.begin_nested():
                                    item = item_repository.upsert_item_and_source(sanitized, now_dt=now_dt)
                                    metric_repository.save_daily_metric(
                                        item_id=item.id,
                                        metric_date=metric_date,
                                        record=sanitized,
                                    )
                                seen_source_ids.add(source_key)
                                total_records += 1
                                source_stats[collector.source_name]["written"] += 1
                            except Exception as exc:
                                if self._is_duplicate_source_error(exc):
                                    total_duplicates += 1
                                    source_stats[collector.source_name]["duplicates"] += 1
                                    self.logger.info(
                                        "Duplicate source skipped: collector=%s, keyword=%s, window_days=%s, external_id=%s",
                                        collector.source_name,
                                        keyword.keyword,
                                        window_days,
                                        record.get("external_id"),
                                    )
                                    continue

                                total_errors += 1
                                source_stats[collector.source_name]["errors"] += 1
                                self.logger.exception(
                                    "Record write failed: collector=%s, keyword=%s, window_days=%s, external_id=%s, error=%s",
                                    collector.source_name,
                                    keyword.keyword,
                                    window_days,
                                    record.get("external_id"),
                                    exc,
                                )

        stats_summary = {source: dict(stats) for source, stats in source_stats.items()}
        self.logger.info(
            "Collect complete: records=%s, duplicates=%s, errors=%s, by_source=%s",
            total_records,
            total_duplicates,
            total_errors,
            stats_summary,
        )
        return {
            "records": total_records,
            "duplicates": total_duplicates,
            "errors": total_errors,
            "by_source": stats_summary,
        }

    def run_score(self, score_date: date | None = None) -> list[dict]:
        score_date = score_date or datetime.now(self.config.timezone).date()
        self.logger.info("Score start: score_date=%s", score_date)
        with session_scope(self.session_factory) as session:
            scorer = TrendScorer(
                metric_repository=MetricRepository(session),
                score_repository=ScoreRepository(session),
                logger=self.logger,
                timezone=self.config.timezone,
            )
            return scorer.calculate_scores(score_date=score_date)

    def run_report(self, report_date: date | None = None) -> dict:
        report_date = report_date or datetime.now(self.config.timezone).date()
        self.logger.info("Report start: report_date=%s", report_date)
        with session_scope(self.session_factory) as session:
            reporter = AIReporter(
                config=self.config,
                score_repository=ScoreRepository(session),
                report_repository=ReportRepository(session),
                logger=self.logger,
            )
            result = reporter.generate_daily_report(report_date=report_date)
            self.logger.info("Report complete: title=%s", result["title"])
            return result

    def run_send(self, report_date: date | None = None) -> bool:
        report_date = report_date or datetime.now(self.config.timezone).date()
        self.logger.info("Send start: report_date=%s", report_date)
        sender = EmailSender(
            config=self.config,
            session_factory=self.session_factory,
            logger=self.logger,
        )
        return sender.send_daily_report(report_date=report_date)

    def run_daily(self, target_date: date | None = None) -> dict:
        target_date = target_date or datetime.now(self.config.timezone).date()
        self.logger.info("Daily start: target_date=%s", target_date)
        collect_result = self.run_collect(metric_date=target_date)
        score_result = self.run_score(score_date=target_date)
        report_result = self.run_report(report_date=target_date)
        send_result = self.run_send(report_date=target_date)
        summary = {
            "collect": collect_result,
            "score_count": len(score_result),
            "report_title": report_result["title"],
            "email_sent": send_result,
        }
        self.logger.info("Daily complete: %s", summary)
        return summary

    def _build_collectors(self) -> list:
        return [
            YouTubeCollector(self.config, self.logger),
            GoogleTrendsCollector(self.config, self.logger),
            GooglePlacesCollector(self.config, self.logger),
            EventPlatformCollector(self.config, self.logger),
            PublicEventCollector(self.config, self.logger),
            NewsCollector(self.config, self.logger),
            InstagramCollector(self.config, self.logger),
            TikTokResearchCollector(self.config, self.logger),
            ThreadsCollector(self.config, self.logger),
        ]

    @staticmethod
    def _sanitize_record(record: dict, keyword) -> dict:
        required_defaults = {
            "source": "",
            "source_keyword": keyword.keyword,
            "external_id": "",
            "name": keyword.keyword,
            "category": keyword.category,
            "city": keyword.city,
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
        sanitized = {**required_defaults, **record}
        if not sanitized.get("external_id"):
            digest = hashlib.md5(
                f"{sanitized['source']}|{sanitized['name']}|{sanitized['city']}".encode("utf-8")
            ).hexdigest()[:20]
            sanitized["external_id"] = f"{sanitized['source']}-{digest}"
        if isinstance(sanitized.get("published_at"), str):
            try:
                sanitized["published_at"] = datetime.fromisoformat(
                    sanitized["published_at"].replace("Z", "+00:00")
                )
            except ValueError:
                sanitized["published_at"] = None
        sanitized["raw_json"] = TrendRadarApp._make_json_safe(sanitized.get("raw_json", {}))
        return sanitized

    @staticmethod
    def _make_json_safe(value):
        if isinstance(value, dict):
            return {str(key): TrendRadarApp._make_json_safe(item) for key, item in value.items()}
        if isinstance(value, list):
            return [TrendRadarApp._make_json_safe(item) for item in value]
        if isinstance(value, tuple):
            return [TrendRadarApp._make_json_safe(item) for item in value]
        if isinstance(value, set):
            return [TrendRadarApp._make_json_safe(item) for item in sorted(value, key=str)]
        if isinstance(value, datetime):
            return value.isoformat()
        if isinstance(value, date):
            return value.isoformat()
        if isinstance(value, Decimal):
            return float(value)
        return value

    @staticmethod
    def _is_duplicate_source_error(exc: Exception) -> bool:
        if not isinstance(exc, IntegrityError):
            return False
        text = str(exc)
        return "Duplicate entry" in text and "uq_source_external" in text


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Taiwan Trend Radar V1")
    parser.add_argument(
        "command",
        choices=["collect", "score", "report", "send", "daily"],
        nargs="?",
        default="daily",
        help="Workflow to run. Defaults to daily.",
    )
    return parser.parse_args()


def main() -> None:
    ensure_runtime_directories()
    config = AppConfig.from_env()
    logger = setup_logger(config.log_level)
    app = TrendRadarApp(config=config, logger=logger)
    app.initialize_schema()
    args = parse_args()

    command_map = {
        "collect": app.run_collect,
        "score": app.run_score,
        "report": app.run_report,
        "send": app.run_send,
        "daily": app.run_daily,
    }
    result = command_map[args.command]()
    if result is not None:
        if args.command == "collect":
            logger.info("Command result: records=%s, errors=%s", result.get("records"), result.get("errors"))
        elif args.command == "score":
            logger.info("Command result: score_count=%s", len(result))
        elif args.command == "report":
            logger.info("Command result: title=%s, item_count=%s", result.get("title"), len(result.get("items", [])))
        elif args.command == "send":
            logger.info("Command result: email_sent=%s", result)
        else:
            logger.info("Command result: %s", result)


if __name__ == "__main__":
    main()
