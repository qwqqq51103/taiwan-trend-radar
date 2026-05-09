"""報告與寄信紀錄存取層。"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from database import TrendEmailLog, TrendReport


class ReportRepository:
    """管理報告與寄信記錄。"""

    def __init__(self, session: Session) -> None:
        self.session = session

    def upsert_report(
        self,
        report_date: date,
        report_type: str,
        title: str,
        content: str,
        source_items: dict | None,
    ) -> TrendReport:
        """每日報告 upsert。"""
        stmt = select(TrendReport).where(
            TrendReport.report_date == report_date,
            TrendReport.report_type == report_type,
        )
        report = self.session.scalar(stmt)
        if report is None:
            report = TrendReport(
                report_date=report_date,
                report_type=report_type,
                title=title,
                content=content,
                source_items=source_items,
            )
            self.session.add(report)
        else:
            report.title = title
            report.content = content
            report.source_items = source_items
        self.session.flush()
        return report

    def get_report(self, report_date: date, report_type: str = "daily") -> TrendReport | None:
        """讀取指定日期報告。"""
        stmt = select(TrendReport).where(
            TrendReport.report_date == report_date,
            TrendReport.report_type == report_type,
        )
        return self.session.scalar(stmt)

    def log_email_result(
        self,
        log_date: date,
        receiver_email: str,
        subject: str,
        status: str,
        error_message: str | None,
        sent_at: datetime,
    ) -> TrendEmailLog:
        """寫入寄信結果。"""
        log = TrendEmailLog(
            log_date=log_date,
            receiver_email=receiver_email,
            subject=subject,
            status=status,
            error_message=error_message,
            sent_at=sent_at,
        )
        self.session.add(log)
        self.session.flush()
        return log
