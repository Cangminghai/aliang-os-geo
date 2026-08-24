from __future__ import annotations

import os
import time
import uuid
import logging
from typing import Any, Dict

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .. import local_api as legacy
from .errors import ApiError, error_payload
from .routers import projects, system

API_VERSION = "v1"
LOGGER = logging.getLogger(__name__)


def _allowed_origins() -> list[str]:
    raw = os.getenv(
        "GEO_API_ALLOWED_ORIGINS",
        ",".join(
            [
                "http://127.0.0.1:3000",
                "http://localhost:3000",
                "http://127.0.0.1:4173",
                "http://localhost:4173",
                "http://127.0.0.1:5173",
                "http://localhost:5173",
                "http://127.0.0.1:8787",
                "http://localhost:8787",
                "http://127.0.0.1:8788",
                "http://localhost:8788",
            ]
        ),
    )
    return [item.strip() for item in raw.split(",") if item.strip()]


def create_app() -> FastAPI:
    app = FastAPI(
        title="GEO API",
        version=API_VERSION,
        description=(
            "GEO 模块化单体 API。业务逻辑继续由 geo_mvp 核心负责，"
            "React 工作台只通过 HTTP API 访问数据。"
        ),
        docs_url="/api/v1/docs",
        redoc_url="/api/v1/redoc",
        openapi_url="/api/v1/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_allowed_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID", "").strip() or uuid.uuid4().hex
        request.state.request_id = request_id
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = str(int((time.perf_counter() - started) * 1000))
        if response.media_type == "application/json":
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        request_id = getattr(request.state, "request_id", uuid.uuid4().hex)
        return JSONResponse(
            status_code=422,
            content=error_payload(
                code="validation_error",
                message="请求参数不符合接口契约。",
                request_id=request_id,
                details=exc.errors(),
            ),
        )

    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        request_id = getattr(request.state, "request_id", uuid.uuid4().hex)
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(
                code=exc.code,
                message=exc.message,
                request_id=request_id,
                details=exc.details,
            ),
        )

    @app.exception_handler(Exception)
    async def unhandled_error(request: Request, exc: Exception):
        request_id = getattr(request.state, "request_id", uuid.uuid4().hex)
        LOGGER.exception("Unhandled API error request_id=%s", request_id)
        return JSONResponse(
            status_code=500,
            content=error_payload(
                code="internal_error",
                message="服务处理失败，请根据 request_id 查询运行日志。",
                request_id=request_id,
            ),
        )

    @app.get("/health", tags=["system"], summary="API 健康检查")
    def health() -> Dict[str, Any]:
        payload = legacy.build_health_payload()
        payload["api_version"] = API_VERSION
        return payload

    @app.get("/api/v1/health", tags=["system"], summary="版本化健康检查")
    def versioned_health() -> Dict[str, Any]:
        payload = legacy.build_health_payload()
        payload["api_version"] = API_VERSION
        return payload

    app.include_router(system.router, prefix="/api/v1")
    app.include_router(projects.router, prefix="/api/v1")

    return app


app = create_app()

__all__ = ["API_VERSION", "app", "create_app"]
