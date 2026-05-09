"""專案設定管理。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo
import os

from dotenv import load_dotenv


load_dotenv()


def _get_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


@dataclass(slots=True)
class AppConfig:
    """集中管理環境變數設定。"""

    mysql_host: str
    mysql_port: int
    mysql_user: str
    mysql_password: str
    mysql_database: str
    mysql_connect_timeout: int
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    email_receiver: str
    youtube_api_key: str
    youtube_video_duration: str
    google_maps_api_key: str
    openai_api_key: str
    instagram_access_token: str
    instagram_business_account_id: str
    instagram_graph_api_version: str
    instagram_hashtags: str
    tiktok_research_access_token: str
    tiktok_region_codes: str
    tiktok_hashtags: str
    threads_access_token: str
    threads_api_base_url: str
    app_timezone: str
    llm_base_url: str
    llm_model: str
    enable_fake_data: bool
    enable_live_collectors: bool
    event_watchlist_path: str
    log_level: str

    @property
    def timezone(self) -> ZoneInfo:
        return ZoneInfo(self.app_timezone)

    @property
    def sqlalchemy_url(self) -> str:
        return (
            "mysql+mysqlconnector://"
            f"{self.mysql_user}:{self.mysql_password}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}"
            "?charset=utf8mb4"
        )

    @property
    def has_email_config(self) -> bool:
        placeholder_values = {"your_email@gmail.com", "your_app_password", "receiver@gmail.com"}
        configured_values = [self.smtp_host, self.smtp_user, self.smtp_password, self.email_receiver]
        return all(configured_values) and not any(value in placeholder_values for value in configured_values)

    @property
    def has_llm_config(self) -> bool:
        return bool(self.openai_api_key and self.llm_base_url and self.llm_model)

    @classmethod
    def from_env(cls) -> "AppConfig":
        required_vars = [
            "MYSQL_HOST",
            "MYSQL_PORT",
            "MYSQL_USER",
            "MYSQL_DATABASE",
        ]
        missing = [name for name in required_vars if not os.getenv(name)]
        if missing:
            joined = ", ".join(missing)
            raise ValueError(f"缺少必要環境變數: {joined}")

        enable_fake_data = _get_bool("ENABLE_FAKE_DATA", default=True)
        enable_live_collectors = _get_bool("ENABLE_LIVE_COLLECTORS", default=not enable_fake_data)

        return cls(
            mysql_host=os.getenv("MYSQL_HOST", "127.0.0.1"),
            mysql_port=int(os.getenv("MYSQL_PORT", "3306")),
            mysql_user=os.getenv("MYSQL_USER", "root"),
            mysql_password=os.getenv("MYSQL_PASSWORD", ""),
            mysql_database=os.getenv("MYSQL_DATABASE", "trend_radar"),
            mysql_connect_timeout=int(os.getenv("MYSQL_CONNECT_TIMEOUT", "10")),
            smtp_host=os.getenv("SMTP_HOST", ""),
            smtp_port=int(os.getenv("SMTP_PORT", "465")),
            smtp_user=os.getenv("SMTP_USER", ""),
            smtp_password=os.getenv("SMTP_PASSWORD", ""),
            email_receiver=os.getenv("EMAIL_RECEIVER", ""),
            youtube_api_key=os.getenv("YOUTUBE_API_KEY", ""),
            youtube_video_duration=os.getenv("YOUTUBE_VIDEO_DURATION", "any").strip().lower(),
            google_maps_api_key=os.getenv("GOOGLE_MAPS_API_KEY", ""),
            openai_api_key=os.getenv("OPENAI_API_KEY", ""),
            instagram_access_token=os.getenv("INSTAGRAM_ACCESS_TOKEN", ""),
            instagram_business_account_id=os.getenv("INSTAGRAM_BUSINESS_ACCOUNT_ID", ""),
            instagram_graph_api_version=os.getenv("INSTAGRAM_GRAPH_API_VERSION", "v24.0"),
            instagram_hashtags=os.getenv("INSTAGRAM_HASHTAGS", ""),
            tiktok_research_access_token=os.getenv("TIKTOK_RESEARCH_ACCESS_TOKEN", ""),
            tiktok_region_codes=os.getenv("TIKTOK_REGION_CODES", "TW"),
            tiktok_hashtags=os.getenv("TIKTOK_HASHTAGS", ""),
            threads_access_token=os.getenv("THREADS_ACCESS_TOKEN", ""),
            threads_api_base_url=os.getenv("THREADS_API_BASE_URL", "https://graph.threads.net/v1.0").rstrip("/"),
            app_timezone=os.getenv("APP_TIMEZONE", "Asia/Taipei"),
            llm_base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
            llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
            enable_fake_data=enable_fake_data,
            enable_live_collectors=enable_live_collectors,
            event_watchlist_path=os.getenv("EVENT_WATCHLIST_PATH", "data/watchlist_events.csv"),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
        )


def ensure_runtime_directories() -> None:
    for directory in ("logs", "collectors", "repositories", "prompts", "sql", "data"):
        Path(directory).mkdir(parents=True, exist_ok=True)
