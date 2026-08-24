from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import Query

from ..local_api import WORKSPACE_ROOT

DEFAULT_DB_PATH = (WORKSPACE_ROOT / "output" / "geo_mvp.sqlite").resolve()


def normalize_db_path(value: str | None) -> str:
    """Resolve a database path without changing the legacy service contract."""

    text = str(value or "").strip()
    return str(Path(text).resolve()) if text else ""


DbPath = Annotated[str | None, Query(description="SQLite 路径；省略时使用 output/geo_mvp.sqlite")]
Limit = Annotated[int, Query(ge=1, le=500, description="最多返回条数")]
