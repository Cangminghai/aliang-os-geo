from __future__ import annotations

from typing import Any, Dict, Iterable, Mapping


PASS_STATUSES = {"通过", "合格", "approved", "pass", "passed"}


def _text(value: Any) -> str:
    return str(value or "").strip()


def _check(key: str, label: str, ok: bool, message: str) -> Dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "ok": bool(ok),
        "severity": "blocker",
        "message": message,
    }


def _result(checks: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    check_rows = list(checks)
    blockers = [item for item in check_rows if not item["ok"]]
    return {"ready": not blockers, "checks": check_rows, "blockers": blockers}


def evaluate_publish_gate(context: Mapping[str, Any]) -> Dict[str, Any]:
    article_task_id = _text(context.get("article_task_id"))
    article_version_id = _text(context.get("article_version_id"))
    quality_checks = [
        item
        for item in context.get("quality_checks", []) or []
        if _text(item.get("article_task_id")) == article_task_id
    ]
    quality_checks.sort(
        key=lambda item: (_text(item.get("checked_at")), _text(item.get("quality_check_id"))),
        reverse=True,
    )
    latest_quality = quality_checks[0] if quality_checks else {}
    quality_status = _text(latest_quality.get("check_status")).lower()
    quality_version_id = _text(latest_quality.get("article_version_id"))
    quality_ok = bool(
        latest_quality
        and quality_status in {item.lower() for item in PASS_STATUSES}
        and (not article_version_id or quality_version_id == article_version_id)
    )

    require_confirmation = context.get("require_confirmation") is not False
    confirmation = context.get("confirmation") or {}
    confirmed_versions = confirmation.get("article_versions") or {}
    confirmation_ok = bool(
        not require_confirmation
        or (
            confirmation.get("confirmed")
            and article_task_id
            and article_version_id
            and _text(confirmed_versions.get(article_task_id)) == article_version_id
        )
    )
    checks = [
        _check(
            "quality_check",
            "文章质检",
            quality_ok,
            "最新文章版本已通过质检。" if quality_ok else "最新文章版本缺少通过状态的质检记录。",
        ),
        _check(
            "publish_confirmation",
            "人工发布确认",
            confirmation_ok,
            "人工确认与当前文章版本一致。"
            if confirmation_ok
            else "缺少人工发布确认，或确认对应的文章版本已经过期。",
        ),
    ]
    result = _result(checks)
    result.update(
        {
            "article_task_id": article_task_id,
            "article_version_id": article_version_id,
            "latest_quality_check": latest_quality,
        }
    )
    return result


def evaluate_delivery_gate(context: Mapping[str, Any]) -> Dict[str, Any]:
    branch_key = _text(context.get("branch_key"))
    total_keywords = int(context.get("total_keywords") or 0)
    met_keywords = int(context.get("met_keywords") or 0)
    pending_publish_count = int(context.get("pending_publish_count") or 0)
    publishing_count = int(context.get("publishing_count") or 0)
    publish_failed_count = int(context.get("publish_failed_count") or 0)
    published_count = int(context.get("published_count") or 0)
    real_publish_count = int(context.get("real_publish_count") or 0)
    valid_detection_count = int(context.get("valid_detection_count") or 0)
    real_valid_detection_count = int(context.get("real_valid_detection_count") or 0)

    checks = list(context.get("upstream_checks") or [])
    checks.extend(
        [
            _check(
                "branch_decision",
                "分支决策",
                branch_key == "deliver",
                "最后分支为达标交付。" if branch_key == "deliver" else "最后分支不是达标交付。",
            ),
            _check(
                "keyword_targets",
                "关键词达标",
                total_keywords > 0 and met_keywords == total_keywords,
                f"关键词已全部达标（{met_keywords}/{total_keywords}）。"
                if total_keywords > 0 and met_keywords == total_keywords
                else f"仍有关键词未达标（{met_keywords}/{total_keywords}）。",
            ),
            _check(
                "publish_queue",
                "发布队列清空",
                pending_publish_count == 0 and publishing_count == 0 and publish_failed_count == 0,
                "没有待发布、发布中或发布失败任务。"
                if pending_publish_count == 0 and publishing_count == 0 and publish_failed_count == 0
                else "仍有待发布、发布中或发布失败任务。",
            ),
            _check(
                "real_publication",
                "真实发布证据",
                published_count > 0 and real_publish_count == published_count,
                f"全部 {published_count} 条发布记录均来自真实发布。"
                if published_count > 0 and real_publish_count == published_count
                else f"真实发布证据不足（{real_publish_count}/{published_count}）。",
            ),
            _check(
                "real_detection",
                "真实检测证据",
                valid_detection_count > 0 and real_valid_detection_count == valid_detection_count,
                f"全部 {valid_detection_count} 条有效检测均为真实证据。"
                if valid_detection_count > 0 and real_valid_detection_count == valid_detection_count
                else f"真实检测证据不足（{real_valid_detection_count}/{valid_detection_count}）。",
            ),
        ]
    )
    result = _result(checks)
    result["metrics"] = {
        "total_keywords": total_keywords,
        "met_keywords": met_keywords,
        "published_count": published_count,
        "real_publish_count": real_publish_count,
        "valid_detection_count": valid_detection_count,
        "real_valid_detection_count": real_valid_detection_count,
    }
    return result
