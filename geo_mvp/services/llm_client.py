from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence


def _text(value: Any) -> str:
    return str(value or "").strip()


def _json_payload(raw: str) -> Any:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


def _json_object(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    text = _text(value)
    if text.startswith("```"):
        text = text.strip("`").replace("json\n", "", 1).strip()
    try:
        return json.loads(text)
    except (TypeError, json.JSONDecodeError):
        return None


def _join_url(base_url: str, suffix: str) -> str:
    base = _text(base_url).rstrip("/")
    if not base:
        return suffix
    if base.endswith(suffix):
        return base
    return f"{base}{suffix}"


def _content_from_response(payload: Any) -> str:
    if isinstance(payload, dict):
        choices = payload.get("choices")
        if isinstance(choices, list) and choices:
            message = choices[0].get("message") or {}
            content = message.get("content") if isinstance(message, dict) else ""
            if isinstance(content, str):
                return content.strip()
            if isinstance(content, list):
                return "\n".join(
                    _text(item.get("text") or item.get("content") if isinstance(item, dict) else item)
                    for item in content
                ).strip()
        output = payload.get("output")
        if isinstance(output, dict):
            content = output.get("text") or output.get("content")
            if isinstance(content, str):
                return content.strip()
        candidates = payload.get("candidates")
        if isinstance(candidates, list) and candidates:
            content = candidates[0].get("content") or {}
            parts = content.get("parts") if isinstance(content, dict) else []
            if isinstance(parts, list):
                return "\n".join(_text(part.get("text")) for part in parts if isinstance(part, dict)).strip()
        content = payload.get("content")
        if isinstance(content, list):
            return "\n".join(_text(item.get("text")) for item in content if isinstance(item, dict)).strip()
        if isinstance(content, str):
            return content.strip()
    return _text(payload)


@dataclass(frozen=True)
class LLMProvider:
    provider_id: str
    provider_name: str
    provider_type: str
    base_url: str
    api_key: str
    model_name: str
    default_for: str
    timeout_ms: int = 120000

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> "LLMProvider":
        return cls(
            provider_id=_text(row.get("provider_id")),
            provider_name=_text(row.get("provider_name")) or _text(row.get("provider_id")),
            provider_type=_text(row.get("provider_type")).lower() or "openai-compatible",
            base_url=_text(row.get("base_url")),
            api_key=_text(row.get("api_key")),
            model_name=_text(row.get("model_name")),
            default_for=_text(row.get("default_for")),
            timeout_ms=max(int(row.get("timeout_ms") or 120000), 1000),
        )

    @property
    def is_local(self) -> bool:
        return self.provider_type == "ollama"

    @property
    def is_template(self) -> bool:
        return self.provider_type in {"template", "template-only"}

    @property
    def configured(self) -> bool:
        if self.is_template:
            return True
        return bool(self.base_url and self.model_name and (self.api_key or self.is_local))


class LLMClient:
    def __init__(self, provider: LLMProvider) -> None:
        self.provider = provider

    def _request(
        self,
        *,
        method: str,
        url: str,
        payload: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Any:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            url=url,
            data=data,
            headers={"Content-Type": "application/json; charset=utf-8", **(headers or {})},
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=self.provider.timeout_ms / 1000) as response:
                return _json_payload(response.read().decode("utf-8"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError) as error:
            detail = ""
            if isinstance(error, urllib.error.HTTPError):
                try:
                    detail = error.read().decode("utf-8", errors="replace")[:500]
                except OSError:
                    detail = ""
            raise RuntimeError(f"{error}{': ' + detail if detail else ''}") from error

    def chat(
        self,
        *,
        messages: Sequence[Dict[str, str]],
        temperature: float = 0.2,
        response_format: Optional[Dict[str, Any]] = None,
        max_tokens: int = 4096,
    ) -> Dict[str, Any]:
        provider_type = self.provider.provider_type
        if provider_type in {"openai", "openai-compatible", "deepseek", "qwen", "moonshot", "zhipu"}:
            payload: Dict[str, Any] = {
                "model": self.provider.model_name,
                "messages": list(messages),
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            # NVIDIA's MiniMax endpoint otherwise spends the whole budget on hidden reasoning.
            if "minimax" in self.provider.model_name.lower():
                payload["chat_template_kwargs"] = {"enable_thinking": False}
            if response_format:
                payload["response_format"] = response_format
            response = self._request(
                method="POST",
                url=_join_url(self.provider.base_url, "/chat/completions"),
                payload=payload,
                headers={"Authorization": f"Bearer {self.provider.api_key}"},
            )
        elif provider_type in {"anthropic", "claude"}:
            system_parts = [_text(item.get("content")) for item in messages if item.get("role") == "system"]
            body_messages = [
                {"role": item.get("role") if item.get("role") in {"user", "assistant"} else "user", "content": item.get("content", "")}
                for item in messages
                if item.get("role") != "system"
            ]
            payload = {
                "model": self.provider.model_name,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "messages": body_messages,
            }
            if system_parts:
                payload["system"] = "\n\n".join(system_parts)
            response = self._request(
                method="POST",
                url=_join_url(self.provider.base_url or "https://api.anthropic.com/v1", "/messages"),
                payload=payload,
                headers={
                    "x-api-key": self.provider.api_key,
                    "anthropic-version": "2023-06-01",
                },
            )
        elif provider_type in {"gemini", "google", "google-gemini"}:
            contents: List[Dict[str, Any]] = []
            system_parts: List[Dict[str, str]] = []
            for item in messages:
                role = item.get("role")
                part = {"text": item.get("content", "")}
                if role == "system":
                    system_parts.append(part)
                else:
                    contents.append({"role": "model" if role == "assistant" else "user", "parts": [part]})
            payload = {
                "contents": contents,
                "generationConfig": {
                    "temperature": temperature,
                    "maxOutputTokens": max_tokens,
                },
            }
            if response_format and response_format.get("type") == "json_object":
                payload["generationConfig"]["responseMimeType"] = "application/json"
            if system_parts:
                payload["systemInstruction"] = {"parts": system_parts}
            base = self.provider.base_url or "https://generativelanguage.googleapis.com/v1beta"
            if "generateContent" in base:
                url = base
            else:
                url = f"{base.rstrip('/')}/models/{urllib.parse.quote(self.provider.model_name, safe='')}:generateContent"
            url = f"{url}{'&' if '?' in url else '?'}key={urllib.parse.quote(self.provider.api_key)}"
            response = self._request(method="POST", url=url, payload=payload)
        else:
            raise RuntimeError(f"不支持的线上模型接口类型：{provider_type}")

        content = _content_from_response(response)
        return {
            "content": content,
            "json": _json_object(content),
            "response": response,
            "model": self.provider.model_name,
            "vendor": self.provider.provider_name,
            "provider_id": self.provider.provider_id,
        }

    def generate_json(self, *, prompt: str, system: str, temperature: float = 0.2) -> Dict[str, Any]:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
        try:
            return self.chat(
                messages=messages,
                temperature=temperature,
                response_format={"type": "json_object"},
            )
        except RuntimeError as error:
            retryable = self.provider.provider_type in {
                "openai",
                "openai-compatible",
                "deepseek",
                "qwen",
                "moonshot",
                "zhipu",
            } and any(token in str(error).lower() for token in ("400", "422", "response_format"))
            if not retryable:
                raise
            return self.chat(messages=messages, temperature=temperature)

    def probe(self) -> Dict[str, Any]:
        provider_type = self.provider.provider_type
        if provider_type in {"openai", "openai-compatible", "deepseek", "qwen", "moonshot", "zhipu"}:
            url = _join_url(self.provider.base_url, "/models")
            response = self._request(method="GET", url=url, headers={"Authorization": f"Bearer {self.provider.api_key}"})
        elif provider_type in {"anthropic", "claude"}:
            url = _join_url(self.provider.base_url or "https://api.anthropic.com/v1", "/models")
            response = self._request(
                method="GET",
                url=url,
                headers={"x-api-key": self.provider.api_key, "anthropic-version": "2023-06-01"},
            )
        elif provider_type in {"gemini", "google", "google-gemini"}:
            base = self.provider.base_url or "https://generativelanguage.googleapis.com/v1beta"
            url = f"{base.rstrip('/')}/models?key={urllib.parse.quote(self.provider.api_key)}"
            response = self._request(method="GET", url=url)
        else:
            raise RuntimeError(f"不支持测试的线上模型接口类型：{provider_type}")
        return {"ok": True, "response": response}
