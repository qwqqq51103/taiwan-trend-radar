"""Event platform collector placeholder.

Most Taiwan event/ticketing platforms do not expose public APIs. This
collector intentionally does not fabricate records. Real candidate events are
collected by PublicEventCollector from explicit public sources such as
watchlist pages, RSS feeds, iCal feeds, and open data endpoints.
"""

from __future__ import annotations

from collectors.base_collector import BaseCollector
from config import AppConfig
from keyword_manager import KeywordConfig


class EventPlatformCollector(BaseCollector):
    """Keep the event_platform slot without emitting fake/stub signals."""

    source_name = "event_platform"

    def __init__(self, config: AppConfig, logger) -> None:
        self.config = config
        self.logger = logger
        self._logged = False

    def collect(self, keyword: KeywordConfig, window_days: int) -> list[dict]:
        if not self._logged:
            self.logger.info(
                "Event platform APIs are not configured; skipping KKTIX/Accupass/OPENTIX/Klook/KKday stubs."
            )
            self._logged = True
        return []
