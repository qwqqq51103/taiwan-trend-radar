"""Instagram collector placeholder."""

from __future__ import annotations

from collectors.base_collector import BaseCollector
from keyword_manager import KeywordConfig


class InstagramCollectorStub(BaseCollector):
    """Reserved for a future Instagram Graph API integration."""

    source_name = "instagram"

    def __init__(self, logger) -> None:
        self.logger = logger
        self._logged_stub_notice = False

    def collect(self, keyword: KeywordConfig, window_days: int) -> list[dict]:
        if not self._logged_stub_notice:
            self.logger.info("Instagram Collector Stub not implemented; skipping this collect run")
            self._logged_stub_notice = True
        return []
