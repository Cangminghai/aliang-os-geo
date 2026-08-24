from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, replace
from typing import Any, Dict, Optional

from ..config import OllamaSettings, _load_dotenv
from ..models import now_text
from .codex_client import CodexSettings
from .llm_client import LLMClient, LLMProvider
from .ollama import OllamaClient


def _json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def _text(value: Any) -> str:
    return str(value or "").strip()


def _strip_code_fence(text: str) -> str:
    stripped = text.strip()
    matched = re.match(r"^```(?:json)?\s*([\s\S]*?)\s*```$", stripped, flags=re.IGNORECASE)
    return matched.group(1).strip() if matched else stripped


def _extract_first_dict(value: Any) -> Optional[Dict[str, Any]]:
    if isinstance(value, dict):
        if {"title", "summary", "body_markdown"} & set(value.keys()):
            return value
        for key in ("data", "result", "article", "draft", "content"):
            if key in value:
                nested = _extract_first_dict(value[key])
                if nested:
                    return nested
    if isinstance(value, list):
        for item in value:
            nested = _extract_first_dict(item)
            if nested:
                return nested
    if isinstance(value, str):
        try:
            parsed = json.loads(_strip_code_fence(value))
        except json.JSONDecodeError:
            return None
        return _extract_first_dict(parsed)
    return None


def _coerce_draft_payload(value: Any, fallback: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    payload = _extract_first_dict(value)
    if payload:
        body_markdown = _text(payload.get("body_markdown") or payload.get("body"))
        if body_markdown:
            return {
                "title": _text(payload.get("title")) or _text(fallback.get("title")),
                "summary": _text(payload.get("summary")) or _text(fallback.get("summary")),
                "body_markdown": body_markdown,
                "meta": payload.get("meta", fallback.get("meta", {})),
            }
    if isinstance(value, str):
        text = _strip_code_fence(value)
        if text and ("#" in text or len(text) > 80):
            merged = dict(fallback)
            merged["body_markdown"] = text
            return merged
    return None


@dataclass(frozen=True)
class DraftWriterSettings:
    mode: str
    vendor: str

    @classmethod
    def from_env(cls) -> "DraftWriterSettings":
        _load_dotenv()
        mode = os.getenv("GEO_DRAFT_MODE", "online").strip().lower() or "online"
        return cls(mode=mode, vendor=os.getenv("GEO_DRAFT_VENDOR", mode).strip() or mode)


def _legacy_online_provider() -> Dict[str, Any]:
    settings = CodexSettings.from_env()
    if not settings.available:
        return {}
    return {
        "provider_id": "codex-env",
        "provider_name": settings.vendor,
        "provider_type": "openai-compatible",
        "base_url": settings.base_url,
        "api_key": settings.api_key,
        "model_name": settings.model,
        "default_for": "文章生成,文章审稿",
        "timeout_ms": settings.timeout_ms,
    }


def _template_result(*, settings: DraftWriterSettings, request_body: Dict[str, Any], template_seed: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "ok": True,
        "mode": "template",
        "vendor": settings.vendor or "template",
        "draft": template_seed,
        "generated_at": now_text(),
        "request_payload": _json_text(request_body),
        "response_payload": _json_text({"ok": True, "mode": "template"}),
        "error_message": "",
    }


def generate_article_draft(
    *,
    article_task_id: str,
    title_hint: str,
    generator_prompt: str,
    template_seed: Dict[str, Any],
    metadata: Optional[Dict[str, Any]] = None,
    ollama_settings: Optional[OllamaSettings] = None,
    ollama_client: Optional[OllamaClient] = None,
    use_ollama: bool = True,
    ollama_health: Optional[Dict[str, Any]] = None,
    draft_mode: Optional[str] = None,
    provider: Optional[Dict[str, Any]] = None,
    llm_client: Optional[LLMClient] = None,
) -> Dict[str, Any]:
    del ollama_settings, ollama_client, ollama_health
    settings = DraftWriterSettings.from_env()
    requested_mode = _text(draft_mode).lower()
    if requested_mode:
        settings = replace(settings, mode=requested_mode, vendor=requested_mode)
    request_body = {
        "articleTaskId": article_task_id,
        "title": title_hint,
        "prompt": generator_prompt,
        "templateDraft": template_seed,
        "meta": metadata or {},
    }

    if settings.mode in {"template", "template-only"} or not use_ollama:
        return _template_result(settings=settings, request_body=request_body, template_seed=template_seed)

    provider_row = dict(provider or _legacy_online_provider())
    if not provider_row:
        return {
            "ok": False,
            "mode": "online-api",
            "vendor": settings.vendor or "online-api",
            "draft": {},
            "generated_at": now_text(),
            "request_payload": _json_text(request_body),
            "response_payload": "",
            "error_message": "未配置可用的线上文章生成接口，请到系统面板配置并启用 API。",
        }

    remote_provider = LLMProvider.from_row(provider_row)
    if remote_provider.is_local:
        return {
            "ok": False,
            "mode": "online-api",
            "vendor": remote_provider.provider_name,
            "draft": {},
            "generated_at": now_text(),
            "request_payload": _json_text(request_body),
            "response_payload": "",
            "error_message": "文章生成仅允许线上 API，本地模型接口已停用。",
        }
    if remote_provider.is_template:
        return _template_result(settings=settings, request_body=request_body, template_seed=template_seed)
    if not remote_provider.configured:
        return {
            "ok": False,
            "mode": "online-api",
            "vendor": remote_provider.provider_name,
            "draft": {},
            "generated_at": now_text(),
            "request_payload": _json_text(request_body),
            "response_payload": "",
            "error_message": "线上模型接口缺少 Base URL、模型名称或 API 密钥。",
        }

    client = llm_client or LLMClient(remote_provider)
    try:
        response = client.generate_json(
            prompt=generator_prompt,
            system=(
                "You are the GEO article writing controller. Return only valid JSON with title, "
                "summary, body_markdown, and optional meta fields. Do not wrap JSON in Markdown fences."
            ),
            temperature=0.35,
        )
        draft = _coerce_draft_payload(response.get("json") or response.get("content"), template_seed)
    except RuntimeError as error:
        return {
            "ok": False,
            "mode": "online-api",
            "vendor": remote_provider.provider_name,
            "draft": {},
            "generated_at": now_text(),
            "request_payload": _json_text(request_body),
            "response_payload": "",
            "error_message": str(error),
        }
    return {
        "ok": bool(draft),
        "mode": "online-api",
        "vendor": remote_provider.provider_name,
        "draft": draft or {},
        "generated_at": now_text(),
        "request_payload": _json_text(request_body),
        "response_payload": _json_text(response.get("response")),
        "error_message": "" if draft else "线上模型接口未返回合法文章 JSON/Markdown。",
    }
