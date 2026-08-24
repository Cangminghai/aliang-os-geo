from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from ..config import _load_dotenv
from ..models import now_text
from .assets import load_runtime_assets


def _safe_json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def _normalize_text(value: Any) -> str:
    return str(value or "").strip()


def _normalize_slug(value: Any) -> str:
    text = _normalize_text(value).lower()
    filtered = "".join(char if char.isalnum() else "_" for char in text)
    filtered = filtered.strip("_")
    return filtered or "unknown"


def _post_json(
    *,
    url: str,
    payload: Dict[str, Any],
    headers: Dict[str, str],
    timeout_seconds: float,
) -> Any:
    request = urllib.request.Request(
        url=url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8", **headers},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
        raw = response.read().decode("utf-8")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


@dataclass(frozen=True)
class PublisherSettings:
    mode: str
    vendor: str
    webhook_url: str
    webhook_token: str
    bridge_url: str
    bridge_token: str
    timeout_ms: int

    @classmethod
    def from_env(cls) -> "PublisherSettings":
        _load_dotenv()
        mode = (os.getenv("GEO_PUBLISH_MODE", "mock").strip().lower() or "mock")
        return cls(
            mode=mode,
            vendor=os.getenv("GEO_PUBLISH_VENDOR", mode).strip() or mode,
            webhook_url=os.getenv("GEO_PUBLISH_WEBHOOK_URL", "").strip(),
            webhook_token=os.getenv("GEO_PUBLISH_WEBHOOK_TOKEN", "").strip(),
            bridge_url=os.getenv("GEO_PUBLISH_BRIDGE_URL", "").strip(),
            bridge_token=os.getenv("GEO_PUBLISH_BRIDGE_TOKEN", "").strip(),
            timeout_ms=max(int(os.getenv("GEO_PUBLISH_TIMEOUT_MS", "30000") or 30000), 1000),
        )


def _load_publish_context() -> Dict[str, Any]:
    try:
        return load_runtime_assets()
    except Exception:
        return {
            "channel_catalog": {},
            "action_shapes": {"action_shapes": []},
        }


def _resolve_channel_mapping(payload: Dict[str, Any], channel_catalog: Dict[str, Any]) -> Dict[str, Any]:
    external_platform = _normalize_text(payload.get("platform_key"))
    external_channel_name = _normalize_text(payload.get("channel_name"))
    external_account_name = external_channel_name

    best_mapping: Dict[str, Any] | None = None
    for item in channel_catalog.get("channel_mappings", []):
        if not item or not item.get("enabled", True):
            continue
        mapping_platform = _normalize_text(item.get("external_platform"))
        mapping_channel = _normalize_text(item.get("external_channel_name"))
        mapping_account = _normalize_text(item.get("external_account_name"))
        if mapping_platform and mapping_platform != external_platform:
            continue
        if mapping_channel and mapping_channel != external_channel_name:
            continue
        if mapping_account and mapping_account != external_account_name:
            continue
        if best_mapping is None or int(item.get("priority", 0) or 0) > int(best_mapping.get("priority", 0) or 0):
            best_mapping = dict(item)

    registry_rows = [
        dict(item)
        for item in channel_catalog.get("channel_registry", [])
        if _normalize_text(item.get("channel_id"))
    ]
    registry_index = {
        _normalize_text(item.get("channel_id")): item
        for item in registry_rows
    }
    registry_row = registry_index.get(_normalize_text(best_mapping.get("internal_channel_id")) if best_mapping else "")
    if not registry_row:
        for item in registry_rows:
            if _normalize_text(item.get("channel_name")) == external_channel_name:
                registry_row = item
                break
            aliases = [_normalize_text(alias) for alias in item.get("aliases", []) if _normalize_text(alias)]
            if external_channel_name in aliases:
                registry_row = item
                break

    resolved_channel_id = _normalize_text((best_mapping or {}).get("internal_channel_id"))
    resolved_platform_id = _normalize_text((registry_row or {}).get("platform_id"))
    if not resolved_channel_id and registry_row:
        resolved_channel_id = _normalize_text(registry_row.get("channel_id"))
    if not resolved_platform_id and external_platform:
        resolved_platform_id = _normalize_slug(external_platform)
    if not resolved_channel_id:
        resolved_channel_id = f"derived_{_normalize_slug(external_platform)}_{_normalize_slug(external_channel_name)}"

    return {
        "external_platform": external_platform,
        "external_channel_name": external_channel_name,
        "external_account_name": external_account_name,
        "mapping_found": bool(best_mapping),
        "mapping": best_mapping or {},
        "registry": registry_row or {},
        "resolved_channel_id": resolved_channel_id,
        "resolved_platform_id": resolved_platform_id,
        "resolved_retry_group": _normalize_text((registry_row or {}).get("retry_group")),
    }


def _resolve_action_shape(payload: Dict[str, Any], action_shapes: Dict[str, Any]) -> Dict[str, Any]:
    desired_stage = "retry" if bool(payload.get("is_republish")) else "publish"
    desired_action = "原文重试" if bool(payload.get("is_republish")) else "直接发布"

    selected: Dict[str, Any] | None = None
    for item in action_shapes.get("action_shapes", []):
        if not item or not item.get("enabled", True):
            continue
        stage = _normalize_text(item.get("stage"))
        action_name = _normalize_text(item.get("external_action"))
        if stage != desired_stage:
            continue
        if action_name == desired_action:
            return dict(item)
        if selected is None:
            selected = dict(item)
    return selected or {
        "action_shape_id": "publish_direct_batch" if desired_stage == "publish" else "retry_single_article",
        "stage": desired_stage,
        "external_action": desired_action,
        "internal_action": "publish_pending_tasks" if desired_stage == "publish" else "prepare_regeneration_bootstrap",
        "branch_key": "deliver" if desired_stage == "publish" else "retry",
    }


def _build_publish_request(payload: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    assets = _load_publish_context()
    channel_mapping = _resolve_channel_mapping(payload, assets.get("channel_catalog", {}))
    action_shape = _resolve_action_shape(payload, assets.get("action_shapes", {}))

    article_id = _normalize_text(payload.get("publish_task_id")) or _normalize_text(payload.get("article_task_id"))
    third_party_action_payload = (
        {"articleId": article_id}
        if _normalize_text(action_shape.get("stage")) == "retry"
        else {"articleIds": [article_id]}
    )
    request_body = {
        "adapterVersion": "2026-04-26",
        "task": {
            "publishTaskId": _normalize_text(payload.get("publish_task_id")),
            "articleTaskId": _normalize_text(payload.get("article_task_id")),
            "projectId": _normalize_text(payload.get("project_id")),
            "keywordId": _normalize_text(payload.get("keyword_id")),
            "keyword": _normalize_text(payload.get("keyword")),
            "title": _normalize_text(payload.get("title")),
            "summary": _normalize_text(payload.get("summary")),
            "content": _normalize_text(payload.get("body_markdown")),
            "isRepublish": bool(payload.get("is_republish")),
        },
        "channel": {
            "channelName": _normalize_text(payload.get("channel_name")),
            "platformKey": _normalize_text(payload.get("platform_key")),
            "channelType": _normalize_text(payload.get("channel_type")),
            "vendorName": _normalize_text(payload.get("vendor_name")),
            "estimatedCost": float(payload.get("estimated_cost") or 0),
            "priceKnown": bool(payload.get("price_known")),
            "mapping": channel_mapping,
        },
        "actionShape": action_shape,
        "referenceRequest": {
            "headers": dict(action_shape.get("request", {}).get("headers", {})),
            "method": _normalize_text(action_shape.get("request", {}).get("method")) or "POST",
            "path": _normalize_text(action_shape.get("request", {}).get("path")),
            "body": third_party_action_payload,
        },
        "meta": {
            "modeHint": "retry" if bool(payload.get("is_republish")) else "publish",
            "requestToken": f"{_normalize_slug(payload.get('project_id'))}-{_normalize_slug(article_id)}",
            "generatedAt": now_text(),
        },
    }
    return request_body, channel_mapping, action_shape


def publish_article(payload: Dict[str, Any]) -> Dict[str, Any]:
    settings = PublisherSettings.from_env()
    request_body, channel_mapping, action_shape = _build_publish_request(payload)
    request_meta = {
        "channel_mapping": channel_mapping,
        "action_shape": action_shape,
        "request_body": request_body,
    }

    if settings.mode == "bridge":
        if not settings.bridge_url:
            return {
                "ok": False,
                "mode": "bridge",
                "vendor": settings.vendor or "bridge",
                "external_order_id": "",
                "publish_url": "",
                "published_at": "",
                "request_payload": _safe_json_dumps(request_meta),
                "response_payload": "",
                "error_message": "GEO_PUBLISH_BRIDGE_URL 未配置",
                "action_shape_id": _normalize_text(action_shape.get("action_shape_id")),
                "action_stage": _normalize_text(action_shape.get("stage")),
                "resolved_channel_id": channel_mapping.get("resolved_channel_id", ""),
                "resolved_platform_id": channel_mapping.get("resolved_platform_id", ""),
            }
        headers: Dict[str, str] = {}
        if settings.bridge_token:
            headers["Authorization"] = f"Bearer {settings.bridge_token}"
        try:
            response_data = _post_json(
                url=settings.bridge_url,
                payload=request_meta,
                headers=headers,
                timeout_seconds=settings.timeout_ms / 1000,
            )
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            return {
                "ok": False,
                "mode": "bridge",
                "vendor": settings.vendor or "bridge",
                "external_order_id": "",
                "publish_url": "",
                "published_at": "",
                "request_payload": _safe_json_dumps(request_meta),
                "response_payload": "",
                "error_message": str(error),
                "action_shape_id": _normalize_text(action_shape.get("action_shape_id")),
                "action_stage": _normalize_text(action_shape.get("stage")),
                "resolved_channel_id": channel_mapping.get("resolved_channel_id", ""),
                "resolved_platform_id": channel_mapping.get("resolved_platform_id", ""),
            }
        response_dict = response_data if isinstance(response_data, dict) else {}
        external_order_id = _normalize_text(
            response_dict.get("external_order_id")
            or response_dict.get("orderId")
            or response_dict.get("id")
            or response_dict.get("articleId")
            or (response_dict.get("data", {}) if isinstance(response_dict.get("data"), dict) else {}).get("id")
        )
        publish_url = _normalize_text(
            response_dict.get("publish_url")
            or response_dict.get("url")
            or response_dict.get("link")
            or response_dict.get("publishedUrl")
            or (response_dict.get("data", {}) if isinstance(response_dict.get("data"), dict) else {}).get("url")
        )
        success_flag = response_dict.get("ok")
        if success_flag is None:
            success_flag = response_dict.get("success")
        ok = bool(success_flag is not False and (external_order_id or publish_url or response_dict))
        error_message = "" if ok else _normalize_text(response_dict.get("error") or response_dict.get("message")) or "发布桥未返回成功标记"
        return {
            "ok": ok,
            "mode": "bridge",
            "vendor": _normalize_text(response_dict.get("vendor")) or settings.vendor or "bridge",
            "external_order_id": external_order_id,
            "publish_url": publish_url,
            "published_at": now_text() if ok else "",
            "request_payload": _safe_json_dumps(request_meta),
            "response_payload": _safe_json_dumps(response_data),
            "error_message": error_message,
            "action_shape_id": _normalize_text(action_shape.get("action_shape_id")),
            "action_stage": _normalize_text(action_shape.get("stage")),
            "resolved_channel_id": channel_mapping.get("resolved_channel_id", ""),
            "resolved_platform_id": channel_mapping.get("resolved_platform_id", ""),
        }

    if settings.mode == "webhook":
        if not settings.webhook_url:
            return {
                "ok": False,
                "mode": "webhook",
                "vendor": settings.vendor or "webhook",
                "external_order_id": "",
                "publish_url": "",
                "published_at": "",
                "request_payload": _safe_json_dumps(request_meta),
                "response_payload": "",
                "error_message": "GEO_PUBLISH_WEBHOOK_URL 未配置",
                "action_shape_id": _normalize_text(action_shape.get("action_shape_id")),
                "action_stage": _normalize_text(action_shape.get("stage")),
                "resolved_channel_id": channel_mapping.get("resolved_channel_id", ""),
                "resolved_platform_id": channel_mapping.get("resolved_platform_id", ""),
            }
        headers: Dict[str, str] = {}
        if settings.webhook_token:
            headers["Authorization"] = f"Bearer {settings.webhook_token}"
        try:
            response_data = _post_json(
                url=settings.webhook_url,
                payload=request_meta,
                headers=headers,
                timeout_seconds=settings.timeout_ms / 1000,
            )
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            return {
                "ok": False,
                "mode": "webhook",
                "vendor": settings.vendor or "webhook",
                "external_order_id": "",
                "publish_url": "",
                "published_at": "",
                "request_payload": _safe_json_dumps(request_meta),
                "response_payload": "",
                "error_message": str(error),
                "action_shape_id": _normalize_text(action_shape.get("action_shape_id")),
                "action_stage": _normalize_text(action_shape.get("stage")),
                "resolved_channel_id": channel_mapping.get("resolved_channel_id", ""),
                "resolved_platform_id": channel_mapping.get("resolved_platform_id", ""),
            }
        response_dict = response_data if isinstance(response_data, dict) else {}
        external_order_id = _normalize_text(
            response_dict.get("id")
            or response_dict.get("orderId")
            or response_dict.get("articleId")
            or (response_dict.get("data", {}) if isinstance(response_dict.get("data"), dict) else {}).get("id")
        )
        publish_url = _normalize_text(
            response_dict.get("url")
            or response_dict.get("link")
            or response_dict.get("publishedUrl")
            or (response_dict.get("data", {}) if isinstance(response_dict.get("data"), dict) else {}).get("url")
        )
        success_flag = response_dict.get("ok")
        if success_flag is None:
            success_flag = response_dict.get("success")
        if success_flag is None and isinstance(response_dict.get("data"), dict):
            success_flag = response_dict["data"].get("ok", response_dict["data"].get("success"))
        ok = bool(success_flag is not False and (external_order_id or publish_url or response_dict))
        error_message = ""
        if not ok:
            error_message = _normalize_text(
                response_dict.get("message")
                or response_dict.get("error")
                or (response_dict.get("data", {}) if isinstance(response_dict.get("data"), dict) else {}).get("message")
            ) or "发布接口未返回成功标记"
        return {
            "ok": ok,
            "mode": "webhook",
            "vendor": settings.vendor or "webhook",
            "external_order_id": external_order_id,
            "publish_url": publish_url,
            "published_at": now_text() if ok else "",
            "request_payload": _safe_json_dumps(request_meta),
            "response_payload": _safe_json_dumps(response_data),
            "error_message": error_message,
            "action_shape_id": _normalize_text(action_shape.get("action_shape_id")),
            "action_stage": _normalize_text(action_shape.get("stage")),
            "resolved_channel_id": channel_mapping.get("resolved_channel_id", ""),
            "resolved_platform_id": channel_mapping.get("resolved_platform_id", ""),
        }

    article_task_id = _normalize_text(payload.get("article_task_id")) or _normalize_text(payload.get("publish_task_id"))
    external_order_id = f"mock-{article_task_id}-{int(os.times().elapsed * 1000)}"
    publish_url = f"mock://geo-mvp/{external_order_id}"
    return {
        "ok": True,
        "mode": "mock",
        "vendor": settings.vendor or "mock",
        "external_order_id": external_order_id,
        "publish_url": publish_url,
        "published_at": now_text(),
        "request_payload": _safe_json_dumps(request_meta),
        "response_payload": _safe_json_dumps(
            {
                "ok": True,
                "mode": "mock",
                "publish_url": publish_url,
                "acceptedActionShape": _normalize_text(action_shape.get("action_shape_id")),
            }
        ),
        "error_message": "",
        "action_shape_id": _normalize_text(action_shape.get("action_shape_id")),
        "action_stage": _normalize_text(action_shape.get("stage")),
        "resolved_channel_id": channel_mapping.get("resolved_channel_id", ""),
        "resolved_platform_id": channel_mapping.get("resolved_platform_id", ""),
    }
