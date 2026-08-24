from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter

from ... import local_api as legacy
from ..dependencies import DbPath, normalize_db_path

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/status", summary="读取系统与外部依赖状态")
def system_status(db_path: DbPath = None) -> Dict[str, Any]:
    return legacy.build_system_status_payload({"db_path": normalize_db_path(db_path)})


@router.get("/runtime-guide", summary="读取本地运行指南")
def runtime_guide() -> Dict[str, Any]:
    return legacy.build_runtime_guide_payload()
