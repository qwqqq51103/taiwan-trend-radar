"""Google Trends Collector。"""

from __future__ import annotations

from datetime import datetime

from pytrends.request import TrendReq

from collectors.base_collector import BaseCollector
from config import AppConfig
from keyword_manager import KeywordConfig


class GoogleTrendsCollector(BaseCollector):
    """使用 pytrends 取得搜尋趨勢分數。"""

    source_name = "google_trends"

    def __init__(self, config: AppConfig, logger) -> None:
        self.config = config
        self.logger = logger
        self.disabled_reason: str | None = None

    def collect(self, keyword: KeywordConfig, window_days: int) -> list[dict]:
        if not self.config.enable_live_collectors:
            return self._fallback(keyword, window_days, reason="fake-mode")
        if self.disabled_reason:
            return self._fallback(keyword, window_days, reason=self.disabled_reason)
        try:
            pytrends = TrendReq(
                hl="zh-TW",
                tz=-480,
                timeout=(5, 10),
                requests_args={
                    "proxies": {"http": None, "https": None},
                },
            )
            timeframe = f"now {window_days}-d"
            pytrends.build_payload([keyword.keyword], timeframe=timeframe, geo="TW")
            interest_df = pytrends.interest_over_time()
            if interest_df.empty:
                return self._fallback(keyword, window_days, reason="empty")

            scores = interest_df[keyword.keyword].tolist()
            if not scores:
                return self._fallback(keyword, window_days, reason="no-score")

            score = float(scores[-1])
            peak_score = float(max(scores))
            avg_score = float(sum(scores) / len(scores))
            return [
                self.build_result(
                    source=self.source_name,
                    source_keyword=keyword.keyword,
                    external_id=f"trends-{keyword.id}",
                    name=keyword.keyword,
                    category=keyword.category,
                    city=keyword.city,
                    url="https://trends.google.com/trends/explore?geo=TW",
                    published_at=datetime.now(self.config.timezone),
                    mention_count=1,
                    post_count=0,
                    view_count=0,
                    like_count=0,
                    comment_count=0,
                    share_count=0,
                    favorite_count=0,
                    review_count=0,
                    rating=0,
                    search_score=score,
                    raw_json={
                        "timeframe": timeframe,
                        "score": score,
                        "peak_score": peak_score,
                        "avg_score": avg_score,
                    },
                )
            ]
        except Exception as exc:
            self.disabled_reason = "source-disabled"
            self.logger.exception("Google Trends Collector 失敗: keyword=%s, error=%s", keyword.keyword, exc)
            return self._fallback(keyword, window_days, reason="exception")

    def _fallback(self, keyword: KeywordConfig, window_days: int, reason: str) -> list[dict]:
        if not self.config.enable_fake_data:
            return []
        return [
            self.build_fake_result(
                keyword=keyword,
                window_days=window_days,
                suffix=f"trends-{reason}",
                name=keyword.keyword,
                extra={
                    "url": "https://trends.google.com/trends/explore?geo=TW",
                    "search_score": 15 * window_days,
                    "raw_reason": reason,
                },
            )
        ]
