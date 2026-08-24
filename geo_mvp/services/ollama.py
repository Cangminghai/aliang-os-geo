from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

try:
    import requests
except ImportError:  # pragma: no cover - optional at runtime
    requests = None

from ..config import OllamaSettings


class OllamaClient:
    def __init__(self, settings: OllamaSettings, timeout: int = 180) -> None:
        self.settings = settings
        self.timeout = timeout
        self.base_url = settings.base_url.rstrip("/")

    def _check_requests(self) -> None:
        if requests is None:
            raise RuntimeError("当前 Python 环境未安装 requests，无法调用 Ollama。")

    def _request(self, method: str, path: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        self._check_requests()
        body = None
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        response = requests.request(
            method=method,
            url=f"{self.base_url}{path}",
            data=body,
            headers={"Content-Type": "application/json; charset=utf-8"},
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def health(self) -> Dict[str, Any]:
        try:
            tags = self._request("GET", "/api/tags")
            return {
                "ok": True,
                "base_url": self.base_url,
                "models": [item.get("name", "") for item in tags.get("models", []) if item.get("name")],
            }
        except Exception as error:  # pragma: no cover - runtime dependent
            return {
                "ok": False,
                "base_url": self.base_url,
                "error": str(error),
                "models": [],
            }

    def list_models(self) -> List[str]:
        data = self.health()
        return data.get("models", [])

    def generate(
        self,
        model: str,
        prompt: str,
        *,
        system: str = "",
        response_format: str = "",
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "system": system,
            "stream": False,
        }
        if response_format:
            payload["format"] = response_format
        if options:
            payload["options"] = options
        return self._request("POST", "/api/generate", payload)

    def generate_text(
        self,
        model: str,
        prompt: str,
        *,
        system: str = "",
        options: Optional[Dict[str, Any]] = None,
    ) -> str:
        data = self.generate(model, prompt, system=system, options=options)
        return str(data.get("response", "")).strip()

    def generate_json(
        self,
        model: str,
        prompt: str,
        *,
        system: str = "",
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        text = self.generate_text(
            model=model,
            prompt=prompt,
            system=system,
            options=options,
        )
        try:
            return json.loads(text)
        except json.JSONDecodeError as error:
            raise RuntimeError(f"Ollama 返回了非 JSON 文本: {error}: {text[:300]}") from error
