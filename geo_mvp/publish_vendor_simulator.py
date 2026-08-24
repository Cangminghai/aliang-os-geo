from __future__ import annotations

import argparse
import json
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Tuple
from urllib.parse import urlparse


def _normalize_text(value: Any) -> str:
    return str(value or "").strip()


def build_health_payload() -> Dict[str, Any]:
    return {
        "ok": True,
        "service": "geo-publish-vendor-simulator",
        "supported_routes": [
            "/vendor/meijiebijia/publish",
            "/vendor/meijiehezi/publish",
        ],
    }


def _compare_response(payload: Dict[str, Any]) -> Dict[str, Any]:
    publish_task_id = _normalize_text(payload.get("publish_task_id"))
    return {
        "success": True,
        "vendor": "媒介比价",
        "orderId": f"cmp-{publish_task_id or uuid.uuid4().hex[:10]}",
        "url": f"sim://meijiebijia/{publish_task_id or uuid.uuid4().hex[:10]}",
        "accepted_title": _normalize_text(payload.get("title")),
    }


def _box_response(payload: Dict[str, Any]) -> Dict[str, Any]:
    order = payload.get("order", {}) if isinstance(payload.get("order"), dict) else {}
    publish_task_id = _normalize_text(order.get("publish_task_id"))
    return {
        "success": True,
        "vendor": "媒介盒子",
        "orderId": f"box-{publish_task_id or uuid.uuid4().hex[:10]}",
        "url": f"sim://meijiehezi/{publish_task_id or uuid.uuid4().hex[:10]}",
        "accepted_title": _normalize_text((payload.get("article", {}) if isinstance(payload.get("article"), dict) else {}).get("title")),
    }


class PublishVendorSimulatorHandler(BaseHTTPRequestHandler):
    server_version = "GeoPublishVendorSimulator/0.1"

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

    def do_GET(self) -> None:  # noqa: N802
        method, path = self._route()
        if method == "GET" and path == "/health":
            self._write_json(HTTPStatus.OK, build_health_payload())
            return
        self._write_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"unsupported route: {path}"})

    def do_POST(self) -> None:  # noqa: N802
        _method, path = self._route()
        payload = self._read_json_body()
        if path == "/vendor/meijiebijia/publish":
            self._write_json(HTTPStatus.OK, _compare_response(payload))
            return
        if path == "/vendor/meijiehezi/publish":
            self._write_json(HTTPStatus.OK, _box_response(payload))
            return
        self._write_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"unsupported route: {path}"})


def serve(host: str, port: int) -> None:
    httpd = ThreadingHTTPServer((host, port), PublishVendorSimulatorHandler)
    print(
        json.dumps(
            {
                "ok": True,
                "service": "geo-publish-vendor-simulator",
                "host": host,
                "port": port,
            },
            ensure_ascii=False,
        )
    )
    httpd.serve_forever()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="GEO publish vendor simulator")
    parser.add_argument("--host", default="127.0.0.1", help="bind host")
    parser.add_argument("--port", type=int, default=8807, help="bind port")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    serve(args.host, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
