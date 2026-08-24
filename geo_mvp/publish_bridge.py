from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Tuple
from urllib.parse import urlparse

from .models import now_text
from .services.publish_vendor_adapters import build_vendor_payload, normalize_vendor_response


WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTBOX_DIR = WORKSPACE_ROOT / "output" / "publish_bridge_outbox"
DEFAULT_ROUTES_PATH = WORKSPACE_ROOT / "ops" / "publish_bridge_routes.json"


def _normalize_text(value: Any) -> str:
    return str(value or "").strip()


def _normalize_slug(value: Any) -> str:
    text = _normalize_text(value).lower()
    filtered = "".join(char if char.isalnum() else "_" for char in text)
    filtered = filtered.strip("_")
    return filtered or "unknown"


def _safe_json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def _read_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)
        file.write("\n")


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
class PublishBridgeSettings:
    token: str
    outbox_dir: Path
    routes_path: Path
    forward_timeout_ms: int

    @classmethod
    def from_env(cls) -> "PublishBridgeSettings":
        outbox_text = _normalize_text(os.getenv("GEO_PUBLISH_BRIDGE_OUTBOX_DIR"))
        routes_text = _normalize_text(os.getenv("GEO_PUBLISH_BRIDGE_ROUTES_PATH"))
        return cls(
            token=_normalize_text(os.getenv("GEO_PUBLISH_BRIDGE_TOKEN")),
            outbox_dir=Path(outbox_text).resolve() if outbox_text else DEFAULT_OUTBOX_DIR.resolve(),
            routes_path=Path(routes_text).resolve() if routes_text else DEFAULT_ROUTES_PATH.resolve(),
            forward_timeout_ms=max(int(os.getenv("GEO_PUBLISH_BRIDGE_FORWARD_TIMEOUT_MS", "30000") or 30000), 1000),
        )


def _load_routes(settings: PublishBridgeSettings) -> Dict[str, Any]:
    if not settings.routes_path.exists():
        return {"routes": [], "asset_version": "", "source": "missing"}
    return _read_json(settings.routes_path)


def _route_context(envelope: Dict[str, Any]) -> Dict[str, Any]:
    request_body = envelope.get("request_body", {}) if isinstance(envelope.get("request_body"), dict) else {}
    task = request_body.get("task", {}) if isinstance(request_body.get("task"), dict) else {}
    channel = request_body.get("channel", {}) if isinstance(request_body.get("channel"), dict) else {}
    channel_mapping = envelope.get("channel_mapping", {}) if isinstance(envelope.get("channel_mapping"), dict) else {}
    action_shape = envelope.get("action_shape", {}) if isinstance(envelope.get("action_shape"), dict) else {}
    return {
        "vendor_name": _normalize_text(channel.get("vendorName")),
        "platform_key": _normalize_text(channel.get("platformKey")),
        "channel_name": _normalize_text(channel.get("channelName")),
        "channel_type": _normalize_text(channel.get("channelType")),
        "resolved_channel_id": _normalize_text(channel_mapping.get("resolved_channel_id")),
        "resolved_platform_id": _normalize_text(channel_mapping.get("resolved_platform_id")),
        "resolved_retry_group": _normalize_text(channel_mapping.get("resolved_retry_group")),
        "action_stage": _normalize_text(action_shape.get("stage")),
        "action_shape_id": _normalize_text(action_shape.get("action_shape_id")),
        "is_republish": bool(task.get("isRepublish")),
        "project_id": _normalize_text(task.get("projectId")),
        "publish_task_id": _normalize_text(task.get("publishTaskId")),
    }


def _route_matches(route: Dict[str, Any], context: Dict[str, Any]) -> Tuple[bool, int]:
    match = route.get("match", {}) if isinstance(route.get("match"), dict) else {}
    if not match:
        return True, 0
    score = 0
    for key, expected in match.items():
        actual = context.get(key)
        if isinstance(expected, list):
            normalized_expected = [_normalize_text(item) for item in expected]
            candidate = str(actual) if isinstance(actual, bool) else _normalize_text(actual)
            if candidate not in normalized_expected:
                return False, 0
        elif isinstance(expected, bool):
            if bool(actual) is not expected:
                return False, 0
        else:
            if _normalize_text(actual) != _normalize_text(expected):
                return False, 0
        score += 1
    return True, score


def _resolve_route(envelope: Dict[str, Any], routes_payload: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    context = _route_context(envelope)
    best_route: Dict[str, Any] | None = None
    best_score = -1
    best_priority = -1
    for route in routes_payload.get("routes", []):
        if not route or not route.get("enabled", True):
            continue
        matched, score = _route_matches(dict(route), context)
        if not matched:
            continue
        priority = int(route.get("priority", 0) or 0)
        if score > best_score or (score == best_score and priority > best_priority):
            best_route = dict(route)
            best_score = score
            best_priority = priority
    if best_route is None:
        best_route = {
            "route_id": "fallback_outbox",
            "enabled": True,
            "priority": 0,
            "delivery": {
                "mode": "outbox",
                "vendor_name": "publish-bridge-outbox",
            },
        }
    return best_route, context


def _save_outbox(
    *,
    settings: PublishBridgeSettings,
    envelope: Dict[str, Any],
    route: Dict[str, Any],
    context: Dict[str, Any],
) -> Path:
    today = now_text()[:10].replace("-", "")
    vendor_slug = _normalize_slug(
        route.get("delivery", {}).get("vendor_name")
        or context.get("vendor_name")
        or context.get("platform_key")
        or "publish_bridge"
    )
    file_token = _normalize_slug(context.get("publish_task_id")) or uuid.uuid4().hex[:12]
    outbox_path = settings.outbox_dir / today / vendor_slug / f"{file_token}.json"
    payload = {
        "generated_at": now_text(),
        "route": route,
        "context": context,
        "envelope": envelope,
    }
    _write_json(outbox_path, payload)
    return outbox_path


def _forward_payload(
    *,
    settings: PublishBridgeSettings,
    envelope: Dict[str, Any],
    route: Dict[str, Any],
    context: Dict[str, Any],
) -> Dict[str, Any]:
    delivery = route.get("delivery", {}) if isinstance(route.get("delivery"), dict) else {}
    forward_url = _normalize_text(delivery.get("webhook_url"))
    if not forward_url:
        raise RuntimeError(f"route_id={_normalize_text(route.get('route_id'))} 缺少 webhook_url")

    payload_mode = _normalize_text(delivery.get("payload_mode")) or "adapter_envelope"
    if payload_mode == "request_body":
        forward_payload = envelope.get("request_body", {})
    elif payload_mode == "reference_request":
        forward_payload = envelope.get("request_body", {}).get("referenceRequest", {})
    elif payload_mode == "vendor_adapter":
        forward_payload = build_vendor_payload(
            adapter_name=_normalize_text(delivery.get("adapter_name")) or "passthrough",
            envelope=envelope,
        )
    elif payload_mode == "vendor_template":
        forward_payload = build_vendor_payload(
            adapter_name="templated_json",
            envelope=envelope,
            template=delivery.get("payload_template", {}) if isinstance(delivery.get("payload_template"), dict) else {},
        )
    else:
        forward_payload = envelope

    headers = dict(delivery.get("headers", {})) if isinstance(delivery.get("headers"), dict) else {}
    auth_token = _normalize_text(delivery.get("auth_token"))
    if auth_token:
        headers["Authorization"] = f"Bearer {auth_token}"

    response = _post_json(
        url=forward_url,
        payload=forward_payload if isinstance(forward_payload, dict) else {"payload": forward_payload},
        headers=headers,
        timeout_seconds=settings.forward_timeout_ms / 1000,
    )
    normalized = normalize_vendor_response(
        adapter_name="templated_json" if payload_mode == "vendor_template" else (_normalize_text(delivery.get("adapter_name")) or "passthrough"),
        response=response,
        fallback_vendor=_normalize_text(delivery.get("vendor_name")) or "publish-bridge-forward",
        response_extract=delivery.get("response_extract", {}) if isinstance(delivery.get("response_extract"), dict) else {},
    )
    return {
        "ok": bool(normalized.get("ok")),
        "success": bool(normalized.get("ok")),
        "mode": "bridge",
        "vendor": _normalize_text(normalized.get("vendor")) or _normalize_text(delivery.get("vendor_name")) or "publish-bridge-forward",
        "orderId": _normalize_text(normalized.get("external_order_id")) or _normalize_text(context.get("publish_task_id")),
        "url": _normalize_text(normalized.get("publish_url")) or forward_url,
        "routeId": _normalize_text(route.get("route_id")),
        "routeMode": "forward",
        "forwardedUrl": forward_url,
        "responsePayload": normalized.get("response_payload", {}),
        "error": _normalize_text(normalized.get("error_message")),
    }


def handle_publish_request(
    envelope: Dict[str, Any],
    *,
    settings: PublishBridgeSettings | None = None,
) -> Dict[str, Any]:
    settings = settings or PublishBridgeSettings.from_env()
    routes_payload = _load_routes(settings)
    route, context = _resolve_route(envelope, routes_payload)
    delivery = route.get("delivery", {}) if isinstance(route.get("delivery"), dict) else {}
    delivery_mode = _normalize_text(delivery.get("mode")) or "outbox"
    outbox_path = _save_outbox(settings=settings, envelope=envelope, route=route, context=context)

    if delivery_mode == "forward":
        try:
            forward_result = _forward_payload(
                settings=settings,
                envelope=envelope,
                route=route,
                context=context,
            )
        except (urllib.error.URLError, TimeoutError, OSError, RuntimeError) as error:
            return {
                "ok": False,
                "success": False,
                "mode": "bridge",
                "vendor": _normalize_text(delivery.get("vendor_name")) or "publish-bridge-forward",
                "orderId": _normalize_text(context.get("publish_task_id")),
                "url": f"bridge://failed/{_normalize_slug(context.get('publish_task_id'))}",
                "routeId": _normalize_text(route.get("route_id")),
                "routeMode": "forward",
                "outboxPath": str(outbox_path),
                "error": str(error),
            }
        forward_result["outboxPath"] = str(outbox_path)
        return forward_result

    generated_order_id = f"bridge-{_normalize_slug(context.get('publish_task_id'))}-{uuid.uuid4().hex[:8]}"
    return {
        "ok": True,
        "success": True,
        "mode": "bridge",
        "vendor": _normalize_text(delivery.get("vendor_name")) or "publish-bridge-outbox",
        "orderId": generated_order_id,
        "url": f"bridge://outbox/{outbox_path.name}",
        "routeId": _normalize_text(route.get("route_id")),
        "routeMode": "outbox",
        "outboxPath": str(outbox_path),
    }


def build_health_payload(settings: PublishBridgeSettings | None = None) -> Dict[str, Any]:
    settings = settings or PublishBridgeSettings.from_env()
    routes_payload = _load_routes(settings)
    route_count = len(routes_payload.get("routes", []))
    return {
        "ok": True,
        "service": "geo-publish-bridge",
        "routes_path": str(settings.routes_path),
        "routes_count": route_count,
        "outbox_dir": str(settings.outbox_dir),
    }


class PublishBridgeHandler(BaseHTTPRequestHandler):
    server_version = "GeoPublishBridge/0.1"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _read_json_body(self) -> Dict[str, Any]:
        content_length = int(self.headers.get("Content-Length", "0") or 0)
        if content_length <= 0:
            return {}
        raw = self.rfile.read(content_length)
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def _write_json(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _route(self) -> Tuple[str, str]:
        parsed = urlparse(self.path)
        return self.command.upper(), parsed.path

    def _authorized(self) -> bool:
        settings = PublishBridgeSettings.from_env()
        if not settings.token:
            return True
        auth_header = _normalize_text(self.headers.get("Authorization"))
        return auth_header == f"Bearer {settings.token}"

    def do_GET(self) -> None:  # noqa: N802
        method, path = self._route()
        if method == "GET" and path == "/health":
            self._write_json(HTTPStatus.OK, build_health_payload())
            return
        self._write_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"unsupported route: {path}"})

    def do_POST(self) -> None:  # noqa: N802
        _method, path = self._route()
        if not self._authorized():
            self._write_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "unauthorized"})
            return
        try:
            payload = self._read_json_body()
            if path == "/publish":
                self._write_json(HTTPStatus.OK, handle_publish_request(payload))
                return
            self._write_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"unsupported route: {path}"})
        except Exception as error:  # pragma: no cover - runtime path
            self._write_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {
                    "ok": False,
                    "error": str(error),
                    "path": path,
                },
            )


def serve(host: str, port: int) -> None:
    httpd = ThreadingHTTPServer((host, port), PublishBridgeHandler)
    print(
        json.dumps(
            {
                "ok": True,
                "service": "geo-publish-bridge",
                "host": host,
                "port": port,
            },
            ensure_ascii=False,
        )
    )
    httpd.serve_forever()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="GEO publish bridge")
    parser.add_argument("--host", default="127.0.0.1", help="bind host")
    parser.add_argument("--port", type=int, default=8797, help="bind port")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    serve(args.host, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
