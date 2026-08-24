from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Path, Query

from ... import local_api as legacy
from ..dependencies import DbPath, Limit, normalize_db_path
from ..errors import ApiError

router = APIRouter(prefix="/projects", tags=["projects"])


def _raise_project_not_found(error: RuntimeError, project_id: str) -> None:
    if str(error).startswith(("未找到 project_id=", "未找到可用项目")):
        raise ApiError(
            status_code=404,
            code="project_not_found",
            message="未找到指定项目。",
            details={"project_id": project_id},
        ) from error


@router.get("", summary="列出项目")
def list_projects(
    db_path: DbPath = None,
    limit: Limit = 50,
) -> Dict[str, Any]:
    return legacy.list_projects({"db_path": normalize_db_path(db_path), "limit": limit})


@router.get("/{project_id}", summary="读取项目工作快照")
def project_snapshot(
    project_id: str = Path(min_length=1, max_length=160),
    db_path: DbPath = None,
) -> Dict[str, Any]:
    normalized_project_id = project_id.strip()
    try:
        return legacy.get_project_snapshot(
            {"db_path": normalize_db_path(db_path), "project_id": normalized_project_id}
        )
    except RuntimeError as error:
        _raise_project_not_found(error, normalized_project_id)
        raise


@router.get("/{project_id}/delivery-gate", summary="读取项目交付门禁")
def delivery_gate(
    project_id: str = Path(min_length=1, max_length=160),
    db_path: DbPath = None,
) -> Dict[str, Any]:
    normalized_project_id = project_id.strip()
    try:
        return legacy.build_delivery_gate(
            {"db_path": normalize_db_path(db_path), "project_id": normalized_project_id}
        )
    except RuntimeError as error:
        _raise_project_not_found(error, normalized_project_id)
        raise


@router.get("/search/index", summary="搜索公司与检测批次")
def company_index(
    db_path: DbPath = None,
    q: str = Query(default="", max_length=200),
    limit: Limit = 80,
) -> Dict[str, Any]:
    return legacy.list_company_index(
        {"db_path": normalize_db_path(db_path), "q": q, "limit": limit}
    )
