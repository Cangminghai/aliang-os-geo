from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from ..config import _load_dotenv


def _normalize_text(value: Any) -> str:
    return str(value or "").strip()


def safe_json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def strip_code_fence(text: str) -> str:
    stripped = text.strip()
    matched = re.match(r"^```(?:json)?\s*([\s\S]*?)\s*```$", stripped, flags=re.IGNORECASE)
    return matched.group(1).strip() if matched else stripped


def extract_json_object(value: Any) -> Optional[Dict[str, Any]]:
    if isinstance(value, dict):
        return value
    if isinstance(value, list):
        return {"items": value}
    text = strip_code_fence(_normalize_text(value))
    if not text:
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            parsed = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return None
    if isinstance(parsed, dict):
        return parsed
    if isinstance(parsed, list):
        return {"items": parsed}
    return None


@dataclass(frozen=True)
class CodexSettings:
    base_url: str
    api_key: str
    model: str
    timeout_ms: int
    vendor: str
    fallback_enabled: bool

    @classmethod
    def from_env(cls) -> "CodexSettings":
        _load_dotenv()
        base_url = (
            os.getenv("GEO_CODEX_BASE_URL", "").strip()
            or os.getenv("GEO_DRAFT_LLM_BASE_URL", "https://api.openai.com/v1").strip()
            or "https://api.openai.com/v1"
        )
        api_key = os.getenv("GEO_CODEX_API_KEY", "").strip()
        model = os.getenv("GEO_CODEX_MODEL", "").strip()
        timeout_text = os.getenv("GEO_CODEX_TIMEOUT_MS", "").strip() or os.getenv("GEO_DRAFT_TIMEOUT_MS", "60000")
        fallback_text = os.getenv("GEO_CODEX_FALLBACK", "true").strip().lower()
        return cls(
            base_url=base_url.rstrip("/"),
            api_key=api_key,
            model=model,
            timeout_ms=max(int(timeout_text or 60000), 1000),
            vendor=os.getenv("GEO_CODEX_VENDOR", "codex-api").strip() or "codex-api",
            fallback_enabled=fallback_text not in {"0", "false", "no", "off"},
        )

    @property
    def available(self) -> bool:
        return bool(self.api_key and self.model)


class CodexClient:
    def __init__(self, settings: Optional[CodexSettings] = None) -> None:
        self.settings = settings or CodexSettings.from_env()

    def chat(
        self,
        *,
        messages: Sequence[Dict[str, str]],
        temperature: float = 0.2,
        response_format: Optional[Dict[str, Any]] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if not self.settings.available:
            raise RuntimeError("GEO_CODEX_API_KEY or GEO_CODEX_MODEL is not configured")
        payload: Dict[str, Any] = {
            "model": self.settings.model,
            "messages": list(messages),
            "temperature": temperature,
        }
        if response_format:
            payload["response_format"] = response_format
        if extra:
            payload.update(extra)
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            url=f"{self.settings.base_url}/chat/completions",
            data=data,
            headers={
                "Content-Type": "application/json; charset=utf-8",
                "Authorization": f"Bearer {self.settings.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.settings.timeout_ms / 1000) as response:
                raw = response.read().decode("utf-8")
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise RuntimeError(str(error)) from error
        try:
            response_payload: Any = json.loads(raw)
        except json.JSONDecodeError:
            response_payload = raw
        return {
            "request": payload,
            "response": response_payload,
            "content": self.extract_content(response_payload),
            "model": self.settings.model,
            "vendor": self.settings.vendor,
        }

    @staticmethod
    def extract_content(response_payload: Any) -> str:
        if isinstance(response_payload, dict):
            choices = response_payload.get("choices", [])
            if isinstance(choices, list) and choices:
                message = choices[0].get("message", {})
                if isinstance(message, dict):
                    content = message.get("content")
                    if isinstance(content, str):
                        return content.strip()
                    if isinstance(content, list):
                        parts: List[str] = []
                        for item in content:
                            if isinstance(item, dict):
                                parts.append(_normalize_text(item.get("text") or item.get("content")))
                            else:
                                parts.append(_normalize_text(item))
                        return "\n".join([part for part in parts if part]).strip()
        return _normalize_text(response_payload)
