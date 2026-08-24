from __future__ import annotations

from typing import Any, Dict


class ApiError(Exception):
    """A controlled API failure that can be rendered without leaking internals."""

    def __init__(
        self,
        *,
        status_code: int,
        code: str,
        message: str,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def error_payload(*, code: str, message: str, request_id: str, details: Any = None) -> Dict[str, Any]:
    error: Dict[str, Any] = {
        "code": code,
        "message": message,
        "request_id": request_id,
    }
    if details is not None:
        error["details"] = details
    return {"ok": False, "error": error, "request_id": request_id}
