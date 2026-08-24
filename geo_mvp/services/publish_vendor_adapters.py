from __future__ import annotations

from typing import Any, Dict, Iterable


def _normalize_text(value: Any) -> str:
    return str(value or "").strip()


def _request_body(envelope: Dict[str, Any]) -> Dict[str, Any]:
    value = envelope.get("request_body", {})
    return value if isinstance(value, dict) else {}


def _task(envelope: Dict[str, Any]) -> Dict[str, Any]:
    value = _request_body(envelope).get("task", {})
    return value if isinstance(value, dict) else {}


def _channel(envelope: Dict[str, Any]) -> Dict[str, Any]:
    value = _request_body(envelope).get("channel", {})
    return value if isinstance(value, dict) else {}


def _channel_mapping(envelope: Dict[str, Any]) -> Dict[str, Any]:
    value = envelope.get("channel_mapping", {})
    return value if isinstance(value, dict) else {}


def _reference_request(envelope: Dict[str, Any]) -> Dict[str, Any]:
    value = _request_body(envelope).get("referenceRequest", {})
    return value if isinstance(value, dict) else {}


def _dot_get(container: Any, path: str) -> Any:
    current = container
    for part in str(path or "").split("."):
        token = part.strip()
        if not token:
            continue
        if isinstance(current, dict):
            current = current.get(token)
            continue
        if isinstance(current, list):
            try:
                index = int(token)
            except ValueError:
                return None
            if index < 0 or index >= len(current):
                return None
            current = current[index]
            continue
        return None
    return current


def _template_context(envelope: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "envelope": envelope,
        "request_body": _request_body(envelope),
        "task": _task(envelope),
        "channel": _channel(envelope),
        "channel_mapping": _channel_mapping(envelope),
        "reference_request": _reference_request(envelope),
        "action_shape": envelope.get("action_shape", {}) if isinstance(envelope.get("action_shape"), dict) else {},
    }


def _render_template_value(value: Any, context: Dict[str, Any]) -> Any:
    if isinstance(value, dict):
        return {key: _render_template_value(item, context) for key, item in value.items()}
    if isinstance(value, list):
        return [_render_template_value(item, context) for item in value]
    if not isinstance(value, str):
        return value
    text = value.strip()
    if text.startswith("{{") and text.endswith("}}"):
        path = text[2:-2].strip()
        return _dot_get(context, path)
    return value


def _first_text_by_paths(payload: Dict[str, Any], paths: Iterable[str]) -> str:
    for path in paths:
        value = _dot_get(payload, path)
        if value in (None, ""):
            continue
        return _normalize_text(value)
    return ""


def _first_bool_by_paths(payload: Dict[str, Any], paths: Iterable[str], default: bool) -> bool:
    for path in paths:
        value = _dot_get(payload, path)
        if value in (None, ""):
            continue
        if isinstance(value, bool):
            return value
        text = _normalize_text(value).lower()
        if text in {"true", "1", "yes", "ok", "success"}:
            return True
        if text in {"false", "0", "no"}:
            return False
    return default


def build_vendor_payload(*, adapter_name: str, envelope: Dict[str, Any], template: Dict[str, Any] | None = None) -> Dict[str, Any]:
    adapter_key = _normalize_text(adapter_name) or "passthrough"
    task = _task(envelope)
    channel = _channel(envelope)
    channel_mapping = _channel_mapping(envelope)
    reference_request = _reference_request(envelope)

    if adapter_key == "media_compare_v1":
        return {
            "vendor": "媒介比价",
            "project_id": _normalize_text(task.get("projectId")),
            "publish_task_id": _normalize_text(task.get("publishTaskId")),
            "article_task_id": _normalize_text(task.get("articleTaskId")),
            "keyword": _normalize_text(task.get("keyword")),
            "title": _normalize_text(task.get("title")),
            "summary": _normalize_text(task.get("summary")),
            "content_markdown": _normalize_text(task.get("content")),
            "platform": _normalize_text(channel.get("platformKey")),
            "media_name": _normalize_text(channel.get("channelName")),
            "account_name": _normalize_text(channel.get("channelName")),
            "channel_type": _normalize_text(channel.get("channelType")),
            "estimated_cost": channel.get("estimatedCost"),
            "resolved_channel_id": _normalize_text(channel_mapping.get("resolved_channel_id")),
            "resolved_platform_id": _normalize_text(channel_mapping.get("resolved_platform_id")),
            "reference_request": reference_request,
        }

    if adapter_key == "media_box_v1":
        return {
            "vendor": "媒介盒子",
            "order": {
                "project_id": _normalize_text(task.get("projectId")),
                "publish_task_id": _normalize_text(task.get("publishTaskId")),
                "article_task_id": _normalize_text(task.get("articleTaskId")),
                "keyword": _normalize_text(task.get("keyword")),
                "is_republish": bool(task.get("isRepublish")),
            },
            "channel": {
                "platform_key": _normalize_text(channel.get("platformKey")),
                "channel_name": _normalize_text(channel.get("channelName")),
                "channel_type": _normalize_text(channel.get("channelType")),
                "vendor_name": _normalize_text(channel.get("vendorName")),
                "resolved_channel_id": _normalize_text(channel_mapping.get("resolved_channel_id")),
                "resolved_platform_id": _normalize_text(channel_mapping.get("resolved_platform_id")),
            },
            "article": {
                "title": _normalize_text(task.get("title")),
                "summary": _normalize_text(task.get("summary")),
                "body_markdown": _normalize_text(task.get("content")),
            },
            "reference_request": reference_request,
        }

    if adapter_key == "request_body_only":
        return _request_body(envelope)

    if adapter_key == "templated_json":
        return _render_template_value(template or {}, _template_context(envelope))

    return envelope


def normalize_vendor_response(
    *,
    adapter_name: str,
    response: Any,
    fallback_vendor: str,
    response_extract: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    adapter_key = _normalize_text(adapter_name) or "passthrough"
    response_dict = response if isinstance(response, dict) else {"raw": response}

    if adapter_key == "templated_json":
        extract = response_extract or {}
        ok = _first_bool_by_paths(
            response_dict,
            extract.get("ok_paths", ["success", "ok"]),
            True,
        )
        return {
            "ok": ok,
            "vendor": _first_text_by_paths(response_dict, extract.get("vendor_paths", ["vendor"])) or fallback_vendor,
            "external_order_id": _first_text_by_paths(
                response_dict,
                extract.get("order_id_paths", ["orderId", "external_order_id", "id"]),
            ),
            "publish_url": _first_text_by_paths(
                response_dict,
                extract.get("publish_url_paths", ["url", "publish_url", "publishedUrl"]),
            ),
            "error_message": _first_text_by_paths(
                response_dict,
                extract.get("error_paths", ["error", "message"]),
            ),
            "response_payload": response_dict,
        }

    if adapter_key in {"media_compare_v1", "media_box_v1"}:
        ok = bool(response_dict.get("success", response_dict.get("ok", False)))
        return {
            "ok": ok,
            "vendor": _normalize_text(response_dict.get("vendor")) or fallback_vendor,
            "external_order_id": _normalize_text(
                response_dict.get("orderId")
                or response_dict.get("external_order_id")
                or response_dict.get("id")
            ),
            "publish_url": _normalize_text(
                response_dict.get("url")
                or response_dict.get("publish_url")
                or response_dict.get("publishedUrl")
            ),
            "error_message": _normalize_text(response_dict.get("error") or response_dict.get("message")),
            "response_payload": response_dict,
        }

    ok = bool(response_dict.get("success", response_dict.get("ok", True)))
    return {
        "ok": ok,
        "vendor": _normalize_text(response_dict.get("vendor")) or fallback_vendor,
        "external_order_id": _normalize_text(
            response_dict.get("orderId")
            or response_dict.get("external_order_id")
            or response_dict.get("id")
            or response_dict.get("articleId")
        ),
        "publish_url": _normalize_text(
            response_dict.get("url")
            or response_dict.get("publish_url")
            or response_dict.get("publishedUrl")
            or response_dict.get("link")
        ),
        "error_message": _normalize_text(response_dict.get("error") or response_dict.get("message")),
        "response_payload": response_dict,
    }
