"""Generate and store daily trend reports."""

from __future__ import annotations

from datetime import date
import json
from pathlib import Path

import requests

from repositories.report_repository import ReportRepository
from repositories.score_repository import ScoreRepository


class AIReporter:
    """Create a human-readable daily report from scored trend rows."""

    ACTIONABLE_STAGES = {"A_ALREADY_VIRAL", "B_FAST_GROWING", "C_EARLY_SIGNAL", "D_HIGH_POTENTIAL"}
    OBSERVE_STAGES = {"C_EARLY_SIGNAL", "D_HIGH_POTENTIAL"}
    SPONSORED_STAGE = "E_SPONSORED_SUSPECT"
    SOURCE_CATALOG = [
        {"source": "youtube", "label": "YouTube Data API", "role": "影片討論、觀看數、按讚、留言等社群擴散訊號"},
        {"source": "news", "label": "Google News RSS", "role": "新聞曝光與近期報導訊號"},
        {"source": "google_trends", "label": "Google Trends / pytrends", "role": "搜尋升溫訊號；非官方 API，可能 429 或缺資料"},
        {"source": "public_event", "label": "文化部 iCulture / watchlist 公開活動來源", "role": "活動存在訊號，不代表爆紅"},
        {"source": "google_places", "label": "Google Places API", "role": "地點評價、評論數與地圖人氣訊號；需 Google Maps API key"},
        {"source": "instagram", "label": "Instagram Graph API", "role": "授權帳號或 hashtag 的社群互動訊號；需 Meta token"},
        {"source": "tiktok", "label": "TikTok Research API", "role": "公開 TikTok 影片互動訊號；需 Research API 審核與 token"},
        {"source": "threads", "label": "Threads API", "role": "授權 Threads 帳號內容表現；不是全平台熱門搜尋"},
    ]

    def __init__(self, config, score_repository: ScoreRepository, report_repository: ReportRepository, logger) -> None:
        self.config = config
        self.score_repository = score_repository
        self.report_repository = report_repository
        self.logger = logger
        self._last_llm_error: str | None = None

    def generate_daily_report(self, report_date: date) -> dict:
        top_rows = self.score_repository.get_top_scores(score_date=report_date, limit=60)
        items = [self._serialize_row(score, item) for score, item in top_rows]
        title = f"今日台灣爆紅趨勢雷達 {report_date.isoformat()}"

        content = ""
        generation_source = "template"
        generation_label = "本機模板"
        fallback_reason: str | None = None

        if self.config.has_llm_config and items:
            content = self._generate_with_llm(report_date, items)
            if content:
                generation_source = "openai"
                generation_label = "OpenAI 模型分析"
                self.logger.info("LLM report generation succeeded: model=%s", self.config.llm_model)
            else:
                fallback_reason = self._last_llm_error or "OpenAI 回傳空內容"
                content = self._generate_with_template(report_date, items)
        else:
            if not self.config.has_llm_config:
                fallback_reason = "未設定 OPENAI_API_KEY / LLM_BASE_URL / LLM_MODEL"
            elif not items:
                fallback_reason = "今日沒有可分析的趨勢資料"
            content = self._generate_with_template(report_date, items)

        content = self._prepend_generation_notice(
            content=content,
            report_date=report_date,
            generation_label=generation_label,
            generation_source=generation_source,
            fallback_reason=fallback_reason,
        )

        self.report_repository.upsert_report(
            report_date=report_date,
            report_type="daily",
            title=title,
            content=content,
            source_items={
                "items": items,
                "generation": {
                    "source": generation_source,
                    "label": generation_label,
                    "model": self.config.llm_model if generation_source == "openai" else None,
                    "fallback_reason": fallback_reason,
                },
            },
        )
        return {
            "title": title,
            "content": content,
            "items": items,
            "generation_source": generation_source,
            "generation_label": generation_label,
        }

    def _generate_with_llm(self, report_date: date, items: list[dict]) -> str:
        self._last_llm_error = None
        prompt_path = Path("prompts") / "daily_trend_report_prompt.txt"
        prompt_text = prompt_path.read_text(encoding="utf-8")
        payload = {
            "model": self.config.llm_model,
            "temperature": 0.4,
            "messages": [
                {"role": "system", "content": prompt_text},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "report_date": report_date.isoformat(),
                            "source_catalog": self.SOURCE_CATALOG,
                            "items": items,
                        },
                        ensure_ascii=False,
                        indent=2,
                    ),
                },
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.config.openai_api_key}",
            "Content-Type": "application/json",
        }
        try:
            response = requests.post(
                f"{self.config.llm_base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=60,
            )
            if not response.ok:
                error_detail = self._openai_error_detail(response)
                self._last_llm_error = error_detail
                self.logger.error("OpenAI API error detail: %s", error_detail)
                response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"].strip()
        except Exception as exc:
            if not self._last_llm_error:
                self._last_llm_error = str(exc)
            self.logger.exception("LLM report generation failed; using template fallback: error=%s", exc)
            return ""

    @staticmethod
    def _openai_error_detail(response: requests.Response) -> str:
        try:
            data = response.json()
        except ValueError:
            return f"status={response.status_code}, body={response.text[:1000]}"

        error = data.get("error")
        if isinstance(error, dict):
            message = error.get("message") or data
            error_type = error.get("type")
            error_code = error.get("code")
            return f"status={response.status_code}, type={error_type}, code={error_code}, message={message}"
        return f"status={response.status_code}, body={str(data)[:1000]}"

    def _prepend_generation_notice(
        self,
        content: str,
        report_date: date,
        generation_label: str,
        generation_source: str,
        fallback_reason: str | None,
    ) -> str:
        lines = [
            "## 報告產生資訊",
            "",
            f"- 報告產生來源：{generation_label}",
            f"- 報告日期：{report_date.isoformat()}",
        ]
        if generation_source == "openai":
            lines.append(f"- 使用模型：{self.config.llm_model}")
        elif fallback_reason:
            lines.append(f"- 使用本機模板原因：{fallback_reason}")
        lines.append("")
        return "\n".join(lines) + content.lstrip()

    def _generate_with_template(self, report_date: date, items: list[dict]) -> str:
        if not items:
            return (
                "# 今日台灣爆紅趨勢雷達\n\n"
                "今日資料不足，尚無法形成可信的趨勢判斷。\n\n"
                f"報告日期：{report_date.isoformat()}"
            )

        actionable = [item for item in items if self._is_actionable(item)]
        observe = [
            item
            for item in items
            if item not in actionable
            and item["trend_stage"] in self.OBSERVE_STAGES
            and item["trend_stage"] != self.SPONSORED_STAGE
        ]
        sponsored = [item for item in items if item["trend_stage"] == self.SPONSORED_STAGE]
        not_recommended = [
            item
            for item in items
            if item["trend_stage"] == "F_NOT_RECOMMENDED"
            or (item["confidence"] == "LOW" and item not in actionable and item not in observe and item not in sponsored)
        ]

        source_counts = self._count_sources(items)
        lines = ["# 今日台灣爆紅趨勢雷達", ""]
        lines.extend(self._render_briefing(report_date, actionable, observe, sponsored, source_counts))
        lines.extend(self._render_item_section("## 優先拍攝", actionable[:5], mode="action"))
        lines.extend(self._render_item_section("## 可觀察題材", observe[:8], mode="observe"))
        lines.extend(self._render_item_section("## 疑似業配或資料偏單一", sponsored[:8], mode="sponsored"))
        lines.extend(self._render_item_section("## 暫不建議跟拍", not_recommended[:8], mode="skip"))
        lines.append(f"報告日期：{report_date.isoformat()}")
        return "\n".join(lines)

    @staticmethod
    def _is_actionable(item: dict) -> bool:
        if item["trend_stage"] == "E_SPONSORED_SUSPECT":
            return False
        if item["confidence"] == "LOW":
            return False
        return item["trend_stage"] in AIReporter.ACTIONABLE_STAGES

    @staticmethod
    def _count_sources(items: list[dict]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for item in items:
            for source in item["summary"].get("platforms", []):
                counts[source] = counts.get(source, 0) + 1
        return dict(sorted(counts.items(), key=lambda pair: pair[0]))

    def _render_briefing(
        self,
        report_date: date,
        actionable: list[dict],
        observe: list[dict],
        sponsored: list[dict],
        source_counts: dict[str, int],
    ) -> list[str]:
        source_text = ", ".join(f"{source}:{count}" for source, count in source_counts.items()) or "無"
        if actionable:
            conclusion = f"今日有 {len(actionable)} 個題材達到可拍攝門檻，建議先看優先拍攝清單。"
        elif observe:
            conclusion = "今日尚未出現高可信度可立即跟拍題材，但有早期訊號可觀察。"
        else:
            conclusion = "今日訊號偏弱或偏單一，建議保守觀察。"

        return [
            "## 今日結論",
            "",
            f"- 結論：{conclusion}",
            f"- 可觀察題材：{len(observe)} 個",
            f"- 疑似業配或資料偏單一：{len(sponsored)} 個",
            f"- 來源分布：{source_text}",
            "- 判斷原則：疑似業配或 LOW 可信度題材不放入優先拍攝，避免被單一平台訊號誤導。",
            "",
        ]

    def _render_item_section(self, title: str, items: list[dict], mode: str) -> list[str]:
        lines = [title, ""]
        if not items:
            lines.extend(["- 目前沒有符合條件的題材。", ""])
            return lines

        for index, item in enumerate(items, start=1):
            lines.extend(self._render_item(index, item, mode))
            lines.append("")
        return lines

    def _render_item(self, index: int, item: dict, mode: str) -> list[str]:
        summary = item["summary"]
        platforms = ", ".join(summary.get("platforms", [])) or "無"
        today_signal = summary.get("today_signal", 0)
        avg_3_signal = summary.get("avg_3_signal", 0)
        decision = self._decision_label(mode)
        reason = self._reason_sentence(item, platforms, today_signal, avg_3_signal)
        next_step = self._next_step(item, mode)

        return [
            f"### {index}. {item['name']}",
            f"- 決策：{decision}",
            f"- 分數：{item['final_score']}，可信度：{item['confidence']}，階段：{self._stage_label(item['trend_stage'])}",
            f"- 類型：{item['category']}，城市：{item['city']}",
            f"- 訊號：來源 {platforms}，今日訊號 {today_signal}，三日均值 {avg_3_signal}",
            f"- 資料來源：{self._source_link_text(item)}",
            f"- 判斷：{reason}",
            f"- 下一步：{next_step}",
        ]

    @staticmethod
    def _decision_label(mode: str) -> str:
        if mode == "action":
            return "建議排入今日拍攝"
        if mode == "observe":
            return "先觀察，不急著跟拍"
        if mode == "sponsored":
            return "疑似推廣或來源偏單一，需人工確認"
        return "暫不建議跟拍"

    @staticmethod
    def _stage_label(stage: str) -> str:
        labels = {
            "A_ALREADY_VIRAL": "已爆紅",
            "B_FAST_GROWING": "快速成長",
            "C_EARLY_SIGNAL": "早期訊號",
            "D_HIGH_POTENTIAL": "高潛力",
            "E_SPONSORED_SUSPECT": "疑似業配或來源偏單一",
            "F_NOT_RECOMMENDED": "不建議",
        }
        return labels.get(stage, stage)

    @staticmethod
    def _reason_sentence(item: dict, platforms: str, today_signal: float, avg_3_signal: float) -> str:
        if item["trend_stage"] == "E_SPONSORED_SUSPECT":
            return f"目前訊號主要來自 {platforms}，可能有推廣或單一來源放大的情況，需要人工確認自然互動。"
        if item["confidence"] == "LOW":
            return "資料量或平台分布不足，分數可能被少量訊號拉高，暫時不宜直接投入拍攝成本。"
        if avg_3_signal and today_signal > avg_3_signal:
            return "今日訊號高於三日均值，代表有短期升溫跡象，可進一步確認現場或社群回饋。"
        return "訊號相對穩定，可作為備選題材，但仍需人工確認是否有足夠畫面與故事性。"

    @staticmethod
    def _next_step(item: dict, mode: str) -> str:
        name = item["name"]
        city = item["city"]
        if mode == "action":
            return f"安排拍攝腳本，確認 {city} 的現場可拍性，優先補齊開場畫面與 15 秒短影音鉤子。"
        if mode == "observe":
            return f"追蹤 {name} 是否在 YouTube、News 或其他平台同步升溫，再決定是否拍攝。"
        if mode == "sponsored":
            return "先不要直接跟拍，確認是否有自然討論、真實人流、非廣告型分享，再決定。"
        return "暫時不投入拍攝，等待更多平台訊號或更明確的成長曲線。"

    @staticmethod
    def _serialize_row(score, item) -> dict:
        return {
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
            "summary": score.summary or {},
            "source_links": AIReporter._serialize_source_links(item),
        }

    @staticmethod
    def _serialize_source_links(item) -> list[dict]:
        links = []
        for source in getattr(item, "sources", []) or []:
            if not source.url:
                continue
            links.append(
                {
                    "source": source.source,
                    "name": source.name,
                    "url": source.url,
                    "published_at": source.published_at.isoformat() if source.published_at else None,
                }
            )
        deduped: dict[tuple[str, str], dict] = {}
        for link in links:
            deduped[(link["source"], link["url"])] = link
        return list(deduped.values())[:8]

    @staticmethod
    def _source_link_text(item: dict) -> str:
        links = item.get("source_links") or []
        if not links:
            return "無可驗證連結"
        parts = []
        for link in links[:3]:
            parts.append(f"{link.get('source')} - {link.get('url')}")
        return "；".join(parts)
