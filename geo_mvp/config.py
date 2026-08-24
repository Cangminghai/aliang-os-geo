from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict

from .feishu_schema import DEFAULT_TABLE_IDS

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional at runtime
    load_dotenv = None


def _load_dotenv() -> None:
    if load_dotenv is not None:
        load_dotenv(encoding="utf-8")


@dataclass(frozen=True)
class FeishuSettings:
    app_id: str
    app_secret: str
    base_token: str
    table_ids: Dict[str, str]
    field_key_mode: str

    @classmethod
    def from_env(cls) -> "FeishuSettings":
        _load_dotenv()
        field_key_mode = (os.getenv("FEISHU_FIELD_KEY_MODE", "name").strip().lower() or "name")
        if field_key_mode not in {"id", "name"}:
            field_key_mode = "id"
        table_ids = {
            "intake": os.getenv("FEISHU_TABLE_INTAKE", "").strip() or DEFAULT_TABLE_IDS["intake"],
            "project": os.getenv("FEISHU_TABLE_PROJECT", "").strip() or DEFAULT_TABLE_IDS["project"],
            "brand_fact": os.getenv("FEISHU_TABLE_BRAND_FACT", "").strip() or DEFAULT_TABLE_IDS["brand_fact"],
            "keyword": os.getenv("FEISHU_TABLE_KEYWORD", "").strip() or DEFAULT_TABLE_IDS["keyword"],
            "template_library": os.getenv("FEISHU_TABLE_TEMPLATE_LIBRARY", "").strip() or DEFAULT_TABLE_IDS["template_library"],
            "article_task": os.getenv("FEISHU_TABLE_ARTICLE_TASK", "").strip() or DEFAULT_TABLE_IDS["article_task"],
            "publish_task": os.getenv("FEISHU_TABLE_PUBLISH_TASK", "").strip() or DEFAULT_TABLE_IDS["publish_task"],
            "detection_task": os.getenv("FEISHU_TABLE_DETECTION_TASK", "").strip() or DEFAULT_TABLE_IDS["detection_task"],
            "detection_result": os.getenv("FEISHU_TABLE_DETECTION_RESULT", "").strip() or DEFAULT_TABLE_IDS["detection_result"],
            "delivery": os.getenv("FEISHU_TABLE_DELIVERY", "").strip() or DEFAULT_TABLE_IDS["delivery"],
            "company": os.getenv("FEISHU_TABLE_COMPANY", "").strip() or DEFAULT_TABLE_IDS["company"],
            "company_profile": os.getenv("FEISHU_TABLE_COMPANY_PROFILE", "").strip() or DEFAULT_TABLE_IDS["company_profile"],
            "company_account": os.getenv("FEISHU_TABLE_COMPANY_ACCOUNT", "").strip() or DEFAULT_TABLE_IDS["company_account"],
            "channel_plan": os.getenv("FEISHU_TABLE_CHANNEL_PLAN", "").strip() or DEFAULT_TABLE_IDS["channel_plan"],
            "publish_overview": os.getenv("FEISHU_TABLE_PUBLISH_OVERVIEW", "").strip() or DEFAULT_TABLE_IDS["publish_overview"],
            "data_overview": os.getenv("FEISHU_TABLE_DATA_OVERVIEW", "").strip() or DEFAULT_TABLE_IDS["data_overview"],
        }
        return cls(
            app_id=os.getenv("FEISHU_APP_ID", "").strip(),
            app_secret=os.getenv("FEISHU_APP_SECRET", "").strip(),
            base_token=os.getenv("FEISHU_BASE_TOKEN", "").strip(),
            table_ids=table_ids,
            field_key_mode=field_key_mode,
        )


@dataclass(frozen=True)
class OllamaSettings:
    base_url: str
    writer_model: str
    review_model: str

    @classmethod
    def from_env(cls) -> "OllamaSettings":
        _load_dotenv()
        return cls(
            base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip(),
            writer_model=os.getenv("OLLAMA_WRITER_MODEL", "qwen2.5:7b").strip(),
            review_model=os.getenv("OLLAMA_REVIEW_MODEL", "qwen2.5:3b").strip(),
        )
