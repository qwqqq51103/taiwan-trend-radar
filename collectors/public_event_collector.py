"""Collect candidate events from public watchlist sources."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
import hashlib
from pathlib import Path
import re
from urllib.parse import urljoin
from xml.etree import ElementTree

import requests

from collectors.base_collector import BaseCollector
from config import AppConfig
from keyword_manager import KeywordConfig


@dataclass(slots=True)
class EventSource:
    name: str
    url: str
    city: str
    category: str
    source_type: str
    provider: str
    notes: str


class _PublicEventHTMLParser(HTMLParser):
    """Small HTML parser for public pages without adding dependencies."""

    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self.links: list[tuple[str, str]] = []
        self._in_title = False
        self._current_href: str | None = None
        self._current_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {key.lower(): value or "" for key, value in attrs}
        if tag.lower() == "title":
            self._in_title = True
        elif tag.lower() == "meta":
            prop = attr_map.get("property") or attr_map.get("name")
            if prop in {"og:title", "twitter:title"} and attr_map.get("content"):
                self.title = attr_map["content"].strip()
        elif tag.lower() == "a" and attr_map.get("href"):
            self._current_href = attr_map["href"]
            self._current_text = []

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False
        elif tag.lower() == "a" and self._current_href:
            text = " ".join("".join(self._current_text).split())
            if text:
                self.links.append((text, self._current_href))
            self._current_href = None
            self._current_text = []

    def handle_data(self, data: str) -> None:
        if self._in_title and not self.title:
            self.title += data.strip()
        if self._current_href is not None:
            self._current_text.append(data)


class PublicEventCollector(BaseCollector):
    """Use public pages and feeds as event existence signals."""

    source_name = "public_event"
    DEFAULT_WATCHLIST_PATH = Path("data") / "watchlist_events.csv"
    EVENT_WORDS = {
        "活動",
        "展覽",
        "市集",
        "快閃",
        "演唱會",
        "音樂節",
        "祭",
        "展",
        "期間限定",
        "打卡",
        "藝文",
    }

    def __init__(self, config: AppConfig, logger) -> None:
        self.config = config
        self.logger = logger
        self.session = requests.Session()
        self.session.trust_env = False
        self._sources: list[EventSource] | None = None
        self._cache: dict[tuple[str, int], list[dict]] = {}
        self._logged_no_sources = False

    def collect(self, keyword: KeywordConfig, window_days: int) -> list[dict]:
        if not self.config.enable_live_collectors:
            return []

        sources = self._load_sources()
        if not sources:
            if not self._logged_no_sources:
                self.logger.info("Public event watchlist is empty; no public event candidates collected.")
                self._logged_no_sources = True
            return []

        results: list[dict] = []
        for source in sources:
            cache_key = (source.url, window_days)
            if cache_key not in self._cache:
                self._cache[cache_key] = self._collect_source(source, window_days)
            for record in self._cache[cache_key]:
                if self._matches_keyword(record, keyword):
                    results.append({**record, "source_keyword": keyword.keyword})
        return results

    def _load_sources(self) -> list[EventSource]:
        if self._sources is not None:
            return self._sources

        path = Path(getattr(self.config, "event_watchlist_path", "") or self.DEFAULT_WATCHLIST_PATH)
        if not path.exists():
            self._sources = []
            return self._sources

        sources: list[EventSource] = []
        with path.open("r", encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            for row in reader:
                if str(row.get("is_active", "1")).strip().lower() in {"0", "false", "no", "n"}:
                    continue
                url = str(row.get("url", "")).strip()
                if not url:
                    continue
                sources.append(
                    EventSource(
                        name=str(row.get("name", "")).strip(),
                        url=url,
                        city=str(row.get("city", "全台")).strip() or "全台",
                        category=str(row.get("category", "活動")).strip() or "活動",
                        source_type=self._detect_source_type(url, str(row.get("source_type", "")).strip()),
                        provider=str(row.get("provider", "")).strip(),
                        notes=str(row.get("notes", "")).strip(),
                    )
                )

        self._sources = sources
        self.logger.info("Loaded public event watchlist: count=%s, path=%s", len(sources), path)
        return sources

    def _collect_source(self, source: EventSource, window_days: int) -> list[dict]:
        try:
            if source.source_type == "rss":
                return self._collect_rss(source, window_days)
            if source.source_type == "ical":
                return self._collect_ical(source, window_days)
            if source.source_type == "culture_json":
                return self._collect_culture_json(source, window_days)
            return self._collect_html(source)
        except Exception as exc:
            self.logger.exception("Public event source failed: url=%s, error=%s", source.url, exc)
            return []

    def _collect_rss(self, source: EventSource, window_days: int) -> list[dict]:
        response = self.session.get(source.url, timeout=12)
        response.raise_for_status()
        root = ElementTree.fromstring(response.text)
        cutoff = datetime.now(self.config.timezone) - timedelta(days=window_days)
        records: list[dict] = []
        for item in root.findall(".//item")[:30]:
            title = unescape(item.findtext("title", default="")).strip()
            link = item.findtext("link", default=source.url).strip()
            description = unescape(item.findtext("description", default="")).strip()
            published_at = self._parse_rss_date(item.findtext("pubDate", default=""))
            if published_at is not None and published_at < cutoff:
                continue
            if not title:
                continue
            records.append(self._build_event_record(source, title, link, published_at, {"description": description}))
        return records

    def _collect_ical(self, source: EventSource, window_days: int) -> list[dict]:
        response = self.session.get(source.url, timeout=12)
        response.raise_for_status()
        cutoff = datetime.now(self.config.timezone) - timedelta(days=window_days)
        horizon = datetime.now(self.config.timezone) + timedelta(days=60)
        records: list[dict] = []
        for event in self._parse_ical_events(response.text):
            title = event.get("SUMMARY", "").strip()
            if not title:
                continue
            event_time = self._parse_ical_datetime(event.get("DTSTART", ""))
            if event_time is not None and not (cutoff <= event_time <= horizon):
                continue
            records.append(
                self._build_event_record(
                    source,
                    title,
                    event.get("URL") or source.url,
                    event_time,
                    {"location": event.get("LOCATION"), "description": event.get("DESCRIPTION")},
                )
            )
        return records

    def _collect_html(self, source: EventSource) -> list[dict]:
        response = self.session.get(source.url, timeout=12)
        response.raise_for_status()
        parser = _PublicEventHTMLParser()
        parser.feed(response.text[:800_000])

        records: list[dict] = []
        title = source.name or self._clean_title(parser.title)
        if title:
            records.append(self._build_event_record(source, title, source.url, None, {"page_title": parser.title}))

        for link_text, href in parser.links[:120]:
            clean_text = self._clean_title(link_text)
            if not clean_text or not self._looks_like_event(clean_text):
                continue
            link = urljoin(source.url, href)
            records.append(self._build_event_record(source, clean_text, link, None, {"parent_url": source.url}))
            if len(records) >= 25:
                break
        return self._dedupe_records(records)

    def _collect_culture_json(self, source: EventSource, window_days: int) -> list[dict]:
        response = self.session.get(source.url, timeout=20)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, list):
            return []

        cutoff = datetime.now(self.config.timezone) - timedelta(days=window_days)
        horizon = datetime.now(self.config.timezone) + timedelta(days=90)
        records: list[dict] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or item.get("titile") or item.get("name") or "").strip()
            if not title:
                continue
            start_date = self._parse_date_like(str(item.get("startDate") or ""))
            end_date = self._parse_date_like(str(item.get("endDate") or "")) or start_date
            if end_date is not None and end_date < cutoff:
                continue
            if start_date is not None and start_date > horizon:
                continue

            url = str(item.get("sourceWebPromote") or item.get("webSales") or source.url).strip()
            city = self._infer_city(item, default=source.city)
            category = self._map_culture_category(item, default=source.category)
            provider = str(item.get("sourceWebName") or source.provider or "文化部 iCulture").strip()
            record_source = EventSource(
                name=source.name,
                url=source.url,
                city=city,
                category=category,
                source_type=source.source_type,
                provider=provider,
                notes=source.notes,
            )
            hit_rate = self._safe_int(item.get("hitRate"))
            records.append(
                self._build_event_record(
                    record_source,
                    title,
                    url,
                    start_date,
                    {
                        "uid": item.get("UID"),
                        "startDate": item.get("startDate"),
                        "endDate": item.get("endDate"),
                        "locationName": item.get("locationName"),
                        "location": item.get("location"),
                        "sourceWebName": item.get("sourceWebName"),
                        "onSales": item.get("onSales"),
                        "hitRate": hit_rate,
                    },
                    external_seed=str(item.get("UID") or url or title),
                    view_count=hit_rate,
                )
            )
            if len(records) >= 1000:
                break
        return self._dedupe_records(records)

    def _build_event_record(
        self,
        source: EventSource,
        name: str,
        url: str,
        published_at: datetime | None,
        raw_extra: dict | None = None,
        external_seed: str | None = None,
        view_count: int = 0,
    ) -> dict:
        raw_json = {
            "provider": source.provider,
            "source_type": source.source_type,
            "notes": source.notes,
            "candidate_only": True,
            **(raw_extra or {}),
        }
        return self.build_result(
            source=self.source_name,
            source_keyword="",
            external_id=self._external_id(external_seed or url or name),
            name=name[:255],
            category=source.category,
            city=source.city,
            url=url,
            published_at=published_at,
            mention_count=1,
            post_count=1,
            view_count=view_count,
            like_count=0,
            comment_count=0,
            share_count=0,
            favorite_count=0,
            review_count=0,
            rating=0,
            search_score=6,
            raw_json=raw_json,
        )

    def _matches_keyword(self, record: dict, keyword: KeywordConfig) -> bool:
        raw_json = record.get("raw_json") or {}
        haystack = " ".join(
            str(value)
            for value in [
                record.get("name"),
                record.get("city"),
                record.get("category"),
                raw_json.get("provider"),
                raw_json.get("locationName"),
                raw_json.get("location"),
            ]
            if value
        ).lower()
        tokens = [token.lower() for token in re.split(r"\s+", keyword.keyword.strip()) if token.strip()]
        if any(token and token in haystack for token in tokens):
            return True
        if keyword.city and keyword.city != "全台" and keyword.city.lower() in haystack:
            return True
        category_tokens = [token for token in re.split(r"[/\s]+", keyword.category) if token]
        return any(token.lower() in haystack for token in category_tokens)

    @classmethod
    def _looks_like_event(cls, text: str) -> bool:
        if len(text) < 4 or len(text) > 80:
            return False
        return any(word in text for word in cls.EVENT_WORDS)

    @staticmethod
    def _detect_source_type(url: str, explicit: str) -> str:
        if explicit:
            return explicit.lower()
        lowered = url.lower()
        if lowered.endswith((".ics", ".ical")):
            return "ical"
        if "cloud.culture.tw" in lowered or "searchshowaction.do" in lowered:
            return "culture_json"
        if "rss" in lowered or lowered.endswith((".xml", ".rss")):
            return "rss"
        return "html"

    @staticmethod
    def _clean_title(value: str) -> str:
        value = unescape(value or "")
        value = re.sub(r"\s+", " ", value).strip()
        value = re.sub(r"\s*[|｜-]\s*(官方網站|活動頁|首頁|KKTIX|ACCUPASS|OPENTIX).*$", "", value, flags=re.I)
        return value.strip()

    @staticmethod
    def _parse_rss_date(value: str) -> datetime | None:
        if not value:
            return None
        try:
            parsed = parsedate_to_datetime(value)
            if parsed.tzinfo is None:
                return parsed.replace(tzinfo=timezone.utc)
            return parsed
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _parse_ical_events(text: str) -> list[dict[str, str]]:
        events: list[dict[str, str]] = []
        current: dict[str, str] | None = None
        logical_lines: list[str] = []
        for raw_line in text.splitlines():
            if raw_line.startswith((" ", "\t")) and logical_lines:
                logical_lines[-1] += raw_line[1:]
            else:
                logical_lines.append(raw_line.strip())

        for line in logical_lines:
            if line == "BEGIN:VEVENT":
                current = {}
                continue
            if line == "END:VEVENT":
                if current is not None:
                    events.append(current)
                current = None
                continue
            if current is None or ":" not in line:
                continue
            key, value = line.split(":", 1)
            key = key.split(";", 1)[0].upper()
            current[key] = value.replace("\\n", " ").replace("\\,", ",")
        return events

    def _parse_ical_datetime(self, value: str) -> datetime | None:
        if not value:
            return None
        for fmt in ("%Y%m%dT%H%M%SZ", "%Y%m%dT%H%M%S", "%Y%m%d"):
            try:
                parsed = datetime.strptime(value, fmt)
                if fmt.endswith("Z"):
                    return parsed.replace(tzinfo=timezone.utc).astimezone(self.config.timezone)
                return parsed.replace(tzinfo=self.config.timezone)
            except ValueError:
                continue
        return None

    def _parse_date_like(self, value: str) -> datetime | None:
        if not value:
            return None
        value = value.strip()
        for fmt in ("%Y/%m/%d", "%Y-%m-%d", "%Y/%m/%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
            try:
                return datetime.strptime(value, fmt).replace(tzinfo=self.config.timezone)
            except ValueError:
                continue
        return self._parse_ical_datetime(value)

    @classmethod
    def _infer_city(cls, item: dict, default: str) -> str:
        text = " ".join(
            str(value)
            for value in [
                item.get("cityName"),
                item.get("location"),
                item.get("locationName"),
                item.get("showInfo"),
                item.get("showinfo"),
            ]
            if value
        )
        city_aliases = {
            "台北": "台北",
            "臺北": "台北",
            "新北": "新北",
            "桃園": "桃園",
            "台中": "台中",
            "臺中": "台中",
            "台南": "台南",
            "臺南": "台南",
            "高雄": "高雄",
            "基隆": "基隆",
            "新竹": "新竹",
            "苗栗": "苗栗",
            "彰化": "彰化",
            "南投": "南投",
            "雲林": "雲林",
            "嘉義": "嘉義",
            "屏東": "屏東",
            "宜蘭": "宜蘭",
            "花蓮": "花蓮",
            "台東": "台東",
            "臺東": "台東",
            "澎湖": "澎湖",
            "金門": "金門",
            "連江": "連江",
        }
        for token, city in city_aliases.items():
            if token in text:
                return city
        return default or "全台"

    @staticmethod
    def _map_culture_category(item: dict, default: str) -> str:
        raw_category = str(item.get("category") or "").strip()
        category_map = {
            "1": "音樂",
            "2": "戲劇",
            "3": "舞蹈",
            "4": "親子活動",
            "5": "獨立音樂",
            "6": "展覽",
            "7": "講座",
            "8": "電影",
            "11": "綜藝",
            "13": "競賽",
            "14": "徵選",
            "15": "藝文活動",
        }
        return category_map.get(raw_category, raw_category or default or "藝文活動")

    @staticmethod
    def _safe_int(value) -> int:
        try:
            return max(int(float(value or 0)), 0)
        except (TypeError, ValueError):
            return 0

    @classmethod
    def _dedupe_records(cls, records: list[dict]) -> list[dict]:
        deduped: dict[str, dict] = {}
        for record in records:
            deduped[record["external_id"]] = record
        return list(deduped.values())

    @staticmethod
    def _external_id(value: str) -> str:
        digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]
        return f"public-event-{digest}"
