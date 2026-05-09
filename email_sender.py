"""Email delivery for daily trend reports."""

from __future__ import annotations

import csv
from datetime import date, datetime
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from io import StringIO
import smtplib

from database import session_scope
from repositories.report_repository import ReportRepository
from repositories.score_repository import ScoreRepository


class EmailSender:
    """Send daily report email and attach the full scored item list."""

    def __init__(self, config, session_factory, logger) -> None:
        self.config = config
        self.session_factory = session_factory
        self.logger = logger

    def send_daily_report(self, report_date: date) -> bool:
        subject = f"【台灣爆紅趨勢雷達】{report_date.isoformat()} 今日報告"
        with session_scope(self.session_factory) as session:
            report_repository = ReportRepository(session)
            report = report_repository.get_report(report_date)
            if report is None:
                report_repository.log_email_result(
                    log_date=report_date,
                    receiver_email=self.config.email_receiver or "N/A",
                    subject=subject,
                    status="failed",
                    error_message="找不到今日報告",
                    sent_at=datetime.now(self.config.timezone),
                )
                return False

            if not self.config.has_email_config:
                report_repository.log_email_result(
                    log_date=report_date,
                    receiver_email=self.config.email_receiver or "N/A",
                    subject=subject,
                    status="skipped",
                    error_message="SMTP 設定不足，略過寄送",
                    sent_at=datetime.now(self.config.timezone),
                )
                self.logger.warning("SMTP 設定不足，略過寄送")
                return False

            attachment_csv = self._build_all_scores_csv(ScoreRepository(session), report_date)

            try:
                self._send_message(subject, report.content, attachment_csv, report_date)
                report_repository.log_email_result(
                    log_date=report_date,
                    receiver_email=self.config.email_receiver,
                    subject=subject,
                    status="success",
                    error_message=None,
                    sent_at=datetime.now(self.config.timezone),
                )
                self.logger.info("Email sent successfully: %s", self.config.email_receiver)
                return True
            except Exception as exc:
                report_repository.log_email_result(
                    log_date=report_date,
                    receiver_email=self.config.email_receiver,
                    subject=subject,
                    status="failed",
                    error_message=str(exc),
                    sent_at=datetime.now(self.config.timezone),
                )
                self.logger.exception("Email send failed: error=%s", exc)
                return False

    def _send_message(self, subject: str, content: str, attachment_csv: str, report_date: date) -> None:
        message = MIMEMultipart()
        message["Subject"] = subject
        message["From"] = self.config.smtp_user
        message["To"] = self.config.email_receiver
        message.attach(MIMEText(content, "plain", "utf-8"))

        if attachment_csv:
            attachment = MIMEApplication(attachment_csv.encode("utf-8-sig"), _subtype="csv")
            attachment.add_header(
                "Content-Disposition",
                "attachment",
                filename=f"trend_radar_all_items_{report_date.isoformat()}.csv",
            )
            message.attach(attachment)

        if self.config.smtp_port == 465:
            with smtplib.SMTP_SSL(self.config.smtp_host, self.config.smtp_port, timeout=30) as server:
                server.login(self.config.smtp_user, self.config.smtp_password)
                server.send_message(message)
            return

        with smtplib.SMTP(self.config.smtp_host, self.config.smtp_port, timeout=30) as server:
            server.starttls()
            server.login(self.config.smtp_user, self.config.smtp_password)
            server.send_message(message)

    def _build_all_scores_csv(self, score_repository: ScoreRepository, report_date: date) -> str:
        rows = score_repository.get_all_scores(report_date)
        if not rows:
            return ""

        output = StringIO()
        writer = csv.DictWriter(
            output,
            fieldnames=[
                "rank",
                "item_id",
                "name",
                "category",
                "city",
                "final_score",
                "growth_score",
                "platform_score",
                "engagement_score",
                "freshness_score",
                "shooting_score",
                "trend_stage",
                "confidence",
                "platform_count",
                "platforms",
                "today_signal",
                "yesterday_signal",
                "avg_3_signal",
                "avg_7_signal",
                "source_links",
            ],
        )
        writer.writeheader()

        for rank, (score, item) in enumerate(rows, start=1):
            summary = score.summary or {}
            writer.writerow(
                {
                    "rank": rank,
                    "item_id": item.id,
                    "name": item.display_name,
                    "category": item.category,
                    "city": item.city,
                    "final_score": float(score.final_score),
                    "growth_score": float(score.growth_score),
                    "platform_score": float(score.platform_score),
                    "engagement_score": float(score.engagement_score),
                    "freshness_score": float(score.freshness_score),
                    "shooting_score": float(score.shooting_score),
                    "trend_stage": score.trend_stage,
                    "confidence": score.confidence,
                    "platform_count": score.platform_count,
                    "platforms": ",".join(summary.get("platforms", [])),
                    "today_signal": summary.get("today_signal", ""),
                    "yesterday_signal": summary.get("yesterday_signal", ""),
                    "avg_3_signal": summary.get("avg_3_signal", ""),
                    "avg_7_signal": summary.get("avg_7_signal", ""),
                    "source_links": self._source_links_text(item),
                }
            )
        return output.getvalue()

    @staticmethod
    def _source_links_text(item) -> str:
        links = []
        for source in getattr(item, "sources", []) or []:
            if source.url:
                links.append(f"{source.source}: {source.url}")
        return " | ".join(dict.fromkeys(links))
