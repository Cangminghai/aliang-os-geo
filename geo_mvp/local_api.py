from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import sqlite3
import threading
import uuid
from contextlib import closing
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Tuple
from urllib.error import URLError
from urllib.parse import parse_qs, unquote, urlparse
from urllib.request import Request, urlopen

from .bootstrap import bootstrap_from_intake
from .config import FeishuSettings, OllamaSettings
from .models import (
    BootstrapBundle,
    DEFAULT_CHECKPOINTS,
    ArticleTaskRecord,
    BrandFactRecord,
    DetectionTaskRecord,
    IntakePayload,
    KeywordRecord,
    ProjectRecord,
    now_text,
)
from .pipeline import build_local_campaign_package, write_local_campaign_package
from .knowledge_base import load_company_knowledge, save_company_knowledge
from .services.feishu import (
    FeishuBitableClient,
    intake_payload_from_feishu_record,
    sync_campaign_package_to_feishu,
)
from .services.article_templates import DEFAULT_TEMPLATE_NAME
from .services.ollama import OllamaClient

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
UI_DIR = Path(__file__).resolve().parent / "ui"


def _read_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def _write_json_file(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)
        file.write("\n")


def _require_text(value: Any, field_name: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise RuntimeError(f"缺少 {field_name}")
    return text


def _resolve_existing_file(value: Any, field_name: str) -> Path:
    path = Path(_require_text(value, field_name)).resolve()
    if not path.exists():
        raise RuntimeError(f"{field_name} 不存在: {path}")
    if not path.is_file():
        raise RuntimeError(f"{field_name} 不是文件: {path}")
    return path


def _resolve_output_dir(value: Any, field_name: str) -> Path:
    return Path(_require_text(value, field_name)).resolve()


def _short_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _stage_dir(output_dir: Path) -> Path:
    return output_dir / "n8n_stages"


def _write_stage_payload(output_dir: Path, file_name: str, payload: Dict[str, Any]) -> Path:
    stage_path = _stage_dir(output_dir) / file_name
    _write_json_file(stage_path, payload)
    return stage_path


def _output_dir_from_stage_file(file_path: Path) -> Path:
    if file_path.parent.name == "n8n_stages":
        return file_path.parent.parent.resolve()
    return file_path.parent.resolve()


def _resolve_runtime_output_dir(payload: Dict[str, Any]) -> Path:
    output_dir_text = str(payload.get("output_dir") or "").strip()
    if output_dir_text:
        return Path(output_dir_text).resolve()

    for field_name in ("bootstrap_path", "campaign_path"):
        path_text = str(payload.get(field_name) or "").strip()
        if not path_text:
            continue
        return _output_dir_from_stage_file(Path(path_text).resolve())

    project_id = str(payload.get("project_id") or "").strip()
    if project_id:
        return (WORKSPACE_ROOT / "output" / "desktop_runs" / project_id).resolve()

    raise RuntimeError("缺少 output_dir")


def _timestamp_token() -> str:
    token = re.sub(r"[^0-9]", "", now_text())
    return token[:14] or "00000000000000"


def _json_to_markdown(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def _count_regeneration_rounds(output_dir: Path) -> int:
    return len(list(_stage_dir(output_dir).glob("13_regeneration_bootstrap_round_*.json")))


def _json_load_list(value: Any) -> List[Any]:
    if isinstance(value, list):
        return list(value)
    text = str(value or "").strip()
    if not text:
        return []
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return []
    return list(parsed) if isinstance(parsed, list) else []


def _build_codex_flow_analysis(
    *,
    project_id: str,
    branch_key: str,
    branch_label: str,
    reason: str,
    rollup: Dict[str, Any],
    underperforming_keywords: List[Dict[str, Any]],
) -> Dict[str, Any]:
    from .services.codex_client import CodexClient, CodexSettings, extract_json_object, safe_json_dumps

    settings = CodexSettings.from_env()
    prompt_payload = {
        "project_id": project_id,
        "deterministic_branch_key": branch_key,
        "deterministic_branch_label": branch_label,
        "deterministic_reason": reason,
        "rollup": rollup,
        "underperforming_keywords": underperforming_keywords[:20],
        "instruction": (
            "Explain the current GEO workflow state in Chinese. Do not change the branch_key. "
            "Return next_steps, risk_flags, and client_summary for an operator."
        ),
    }
    if not settings.available:
        return {
            "ok": False,
            "model": "",
            "analysis": {},
            "request_json": safe_json_dumps(prompt_payload),
            "response_json": "",
            "error_message": "GEO_CODEX_API_KEY or GEO_CODEX_MODEL is not configured",
        }
    try:
        response = CodexClient(settings).chat(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a GEO workflow controller assistant. Return only valid JSON. "
                        "The deterministic branch key is fixed and must not be changed."
                    ),
                },
                {"role": "user", "content": safe_json_dumps(prompt_payload)},
            ],
            temperature=0.15,
            response_format={"type": "json_object"},
        )
    except RuntimeError as error:
        return {
            "ok": False,
            "model": settings.model,
            "analysis": {},
            "request_json": safe_json_dumps(prompt_payload),
            "response_json": "",
            "error_message": str(error),
        }
    parsed = extract_json_object(response.get("content")) or {}
    return {
        "ok": bool(parsed),
        "model": response.get("model") or settings.model,
        "analysis": parsed,
        "request_json": safe_json_dumps(response.get("request") or prompt_payload),
        "response_json": safe_json_dumps(response.get("response")),
        "error_message": "" if parsed else "Codex API did not return valid workflow analysis JSON",
    }


def _query_params(path: str) -> Dict[str, str]:
    parsed = urlparse(path)
    raw = parse_qs(parsed.query, keep_blank_values=True)
    return {key: values[-1] if values else "" for key, values in raw.items()}


def _resolve_optional_db_path(value: Any) -> str:
    text = str(value or "").strip()
    return text if text else ""


def _list_db_candidates(limit: int = 30) -> Dict[str, Any]:
    output_dir = WORKSPACE_ROOT / "output"
    rows: List[Dict[str, Any]] = []
    if output_dir.exists():
        # Only scan top-level .sqlite and .db files in output_dir (ignore deep subfolder test files)
        root_db_files = list(output_dir.glob("*.sqlite")) + list(output_dir.glob("*.db"))
        for path in root_db_files:
            try:
                stat = path.stat()
            except OSError:
                continue
            rows.append(
                {
                    "path": str(path),
                    "name": path.name,
                    "folder": str(path.parent),
                    "size": stat.st_size,
                    "updated_at": stat.st_mtime,
                }
            )
    rows.sort(key=lambda item: float(item["updated_at"]), reverse=True)
    for item in rows:
        item["updated_at"] = datetime_from_timestamp(float(item["updated_at"]))
    return {
        "workspace_root": str(WORKSPACE_ROOT),
        "default_db_path": str((WORKSPACE_ROOT / "output" / "geo_mvp.sqlite").resolve()),
        "candidates": rows[: max(int(limit or 30), 1)],
    }


def datetime_from_timestamp(value: float) -> str:
    return datetime.fromtimestamp(value).strftime("%Y-%m-%d %H:%M:%S")


def _build_snapshot_intake(snapshot: Dict[str, Any], *, focus_keywords: List[str] | None = None) -> IntakePayload:
    from .knowledge_base import load_company_knowledge

    project = dict(snapshot.get("project", {}))
    profiles = list(snapshot.get("company_profiles", []))
    primary_profile = dict(profiles[0]) if profiles else {}
    company = dict(snapshot.get("company", {}))
    strategy_snapshot = dict(snapshot.get("strategy_snapshot") or {})
    strategy = dict(strategy_snapshot.get("snapshot") or {})
    knowledge = load_company_knowledge(
        db_path=str(snapshot.get("db_path") or (WORKSPACE_ROOT / "output" / "geo_mvp.sqlite")),
        company_id=str(company.get("company_id") or project.get("company_id") or "").strip(),
        snapshot=snapshot,
    )
    brand_facts = [
        str(item.get("statement") or "").strip()
        for item in snapshot.get("brand_facts", [])
        if str(item.get("statement") or "").strip()
    ]
    keywords = focus_keywords or [
        str(item.get("keyword") or "").strip()
        for item in snapshot.get("keywords", [])
        if str(item.get("keyword") or "").strip()
    ]
    return IntakePayload(
        customer_name=str(project.get("customer_name") or "").strip(),
        project_name=str(project.get("project_name") or "").strip(),
        brand_name=str(project.get("brand_name") or "").strip(),
        product_or_service=str(project.get("product_or_service") or "").strip(),
        company_entity=str(project.get("company_entity") or "").strip(),
        intake_id=str(project.get("intake_id") or "").strip(),
        source_record_id=str(project.get("source_record_id") or "").strip(),
        website=str(primary_profile.get("website") or project.get("website") or "").strip(),
        contact_name=str(primary_profile.get("contact_name") or project.get("contact_name") or "").strip(),
        contact_phone=str(primary_profile.get("contact_phone") or project.get("contact_phone") or "").strip(),
        regions=_json_load_list(primary_profile.get("keyword_prefixes_json")) or _json_load_list(project.get("regions_json")),
        core_keywords=keywords,
        expand_keyword_variants=False,
        banned_terms=_json_load_list(primary_profile.get("banned_terms_json")),
        competitor_terms=_json_load_list(primary_profile.get("competitor_terms_json")),
        target_platforms=_json_load_list(project.get("target_platforms_json")),
        delivery_cycle_days=int(project.get("delivery_cycle_days") or 30),
        exposure_threshold=float(project.get("exposure_threshold") or 0.6),
        mention_threshold=float(project.get("mention_threshold") or 0.5),
        notes=str(project.get("notes") or primary_profile.get("notes") or "").strip(),
        brand_facts=brand_facts,
        optimization_directions=list(
            strategy.get("optimization_directions") or knowledge.get("optimization_directions") or []
        ),
        structured_brand_facts=list(
            strategy.get("structured_brand_facts") or strategy.get("brand_facts") or knowledge.get("brand_facts") or []
        ),
        competitor_profiles=list(strategy.get("competitor_profiles") or knowledge.get("competitors") or []),
        selected_media_platforms=list(
            strategy.get("selected_media_platforms")
            or (knowledge.get("company") or {}).get("selected_media_platforms")
            or _json_load_list(project.get("target_platforms_json"))
        ),
        strategy_snapshot_id=str(
            strategy_snapshot.get("strategy_snapshot_id") or project.get("strategy_snapshot_id") or ""
        ).strip(),
    )


def _build_snapshot_project(snapshot: Dict[str, Any]) -> ProjectRecord:
    project = dict(snapshot.get("project", {}))
    return ProjectRecord(
        project_id=_require_text(project.get("project_id"), "project.project_id"),
        project_name=_require_text(project.get("project_name"), "project.project_name"),
        customer_name=_require_text(project.get("customer_name"), "project.customer_name"),
        brand_name=_require_text(project.get("brand_name"), "project.brand_name"),
        product_or_service=_require_text(project.get("product_or_service"), "project.product_or_service"),
        company_entity=_require_text(project.get("company_entity"), "project.company_entity"),
        regions=_json_load_list(project.get("regions_json")),
        target_platforms=_json_load_list(project.get("target_platforms_json")),
        delivery_cycle_days=int(project.get("delivery_cycle_days") or 30),
        exposure_threshold=float(project.get("exposure_threshold") or 0.6),
        mention_threshold=float(project.get("mention_threshold") or 0.5),
        status=str(project.get("status") or "待补发").strip() or "待补发",
        created_at=str(project.get("created_at") or now_text()).strip() or now_text(),
    )


def _build_snapshot_brand_facts(snapshot: Dict[str, Any]) -> List[BrandFactRecord]:
    facts: List[BrandFactRecord] = []
    for item in snapshot.get("brand_facts", []):
        statement = str(item.get("statement") or "").strip()
        if not statement:
            continue
        facts.append(
            BrandFactRecord(
                fact_id=str(item.get("fact_id") or _short_id("fact")).strip(),
                project_id=str(item.get("project_id") or snapshot.get("project", {}).get("project_id") or "").strip(),
                fact_type=str(item.get("fact_type") or "品牌事实").strip() or "品牌事实",
                statement=statement,
                source=str(item.get("source") or "项目快照").strip() or "项目快照",
                priority=int(item.get("priority") or 1),
                status=str(item.get("status") or "启用").strip() or "启用",
                created_at=str(item.get("created_at") or now_text()).strip() or now_text(),
            )
        )
    return facts


def _collect_underperforming_keywords(snapshot: Dict[str, Any]) -> List[Dict[str, Any]]:
    project = dict(snapshot.get("project", {}))
    exposure_threshold = float(project.get("exposure_threshold") or 0.6)
    mention_threshold = float(project.get("mention_threshold") or 0.5)
    rows: List[Dict[str, Any]] = []
    for item in snapshot.get("keywords", []):
        keyword_text = str(item.get("keyword") or "").strip()
        if not keyword_text:
            continue
        exposure_rate = float(item.get("exposure_rate") or 0)
        mention_rate = float(item.get("mention_rate") or 0)
        target_met = bool(int(item.get("target_met") or 0))
        needs_retry = (
            not target_met
            or exposure_rate < exposure_threshold
            or mention_rate < mention_threshold
            or str(item.get("action") or "").strip() == "生成补发任务"
        )
        if not needs_retry:
            continue
        rows.append(
            {
                "keyword_id": str(item.get("keyword_id") or "").strip(),
                "keyword": keyword_text,
                "region": str(item.get("region") or "").strip(),
                "priority": int(item.get("priority") or 999),
                "exposure_rate": exposure_rate,
                "mention_rate": mention_rate,
                "target_met": target_met,
                "action": str(item.get("action") or "").strip(),
                "status": str(item.get("status") or "").strip(),
                "keyword_type": str(item.get("keyword_type") or "核心词").strip() or "核心词",
                "search_intent": str(item.get("search_intent") or "通用型").strip() or "通用型",
                "target_platforms": _json_load_list(item.get("target_platforms_json")),
                "gap_exposure": round(max(exposure_threshold - exposure_rate, 0), 2),
                "gap_mention": round(max(mention_threshold - mention_rate, 0), 2),
            }
        )
    return sorted(rows, key=lambda item: (item["priority"], -item["gap_exposure"], -item["gap_mention"], item["keyword"]))


def _build_regeneration_context(
    snapshot: Dict[str, Any],
    *,
    underperforming_keywords: Sequence[Dict[str, Any]],
    quality_checks: Sequence[Dict[str, Any]] = (),
) -> Dict[str, Any]:
    keyword_ids = {str(item.get("keyword_id") or "").strip() for item in underperforming_keywords}
    detection_rows = [
        dict(item)
        for item in snapshot.get("detection_results", [])
        if str(item.get("keyword_id") or "").strip() in keyword_ids
    ]
    detection_rows.sort(key=lambda item: (str(item.get("created_at") or ""), str(item.get("detection_result_id") or "")), reverse=True)
    latest_detection_by_keyword: Dict[str, List[Dict[str, Any]]] = {}
    latest_batch_by_keyword: Dict[str, str] = {}
    for row in detection_rows:
        keyword_id = str(row.get("keyword_id") or "").strip()
        batch = str(row.get("detection_batch") or "").strip()
        if keyword_id not in latest_batch_by_keyword:
            latest_batch_by_keyword[keyword_id] = batch
        if batch == latest_batch_by_keyword[keyword_id]:
            latest_detection_by_keyword.setdefault(keyword_id, []).append(
                {
                    "platform": row.get("platform"),
                    "judgement": row.get("judgement"),
                    "action": row.get("action"),
                    "exposure_score": row.get("exposure_score"),
                    "mention_score": row.get("mention_score"),
                    "evidence_mode": row.get("evidence_mode"),
                    "response_summary": row.get("response_summary"),
                    "source_quote": row.get("source_quote"),
                    "notes": row.get("notes"),
                }
            )
    failed_publishes = [
        {
            "publish_task_id": item.get("publish_task_id"),
            "keyword_id": item.get("keyword_id"),
            "channel_name": item.get("channel_name"),
            "platform_key": item.get("platform_key"),
            "failure_reason": item.get("failure_reason"),
        }
        for item in snapshot.get("publish_tasks", [])
        if str(item.get("status") or "").strip() == "发布失败"
        and str(item.get("keyword_id") or "").strip() in keyword_ids
    ]
    quality_issues = [
        {
            "article_task_id": item.get("article_task_id"),
            "article_version_id": item.get("article_version_id"),
            "check_status": item.get("check_status"),
            "issues": item.get("issues") or _json_load_list(item.get("issues_json")),
            "suggestions": item.get("suggestions") or _json_load_list(item.get("suggestions_json")),
        }
        for item in quality_checks
        if str(item.get("check_status") or "").strip() not in {"通过", "合格"}
    ]
    return {
        "detection_gaps": latest_detection_by_keyword,
        "detection_batches": latest_batch_by_keyword,
        "publish_failures": failed_publishes,
        "quality_issues": quality_issues,
        "underperforming_keywords": list(underperforming_keywords),
    }


def _latest_article_task_by_keyword(snapshot: Dict[str, Any], keyword_id: str) -> Dict[str, Any]:
    matches = [
        dict(item)
        for item in snapshot.get("article_tasks", [])
        if str(item.get("keyword_id") or "").strip() == keyword_id
    ]
    matches.sort(
        key=lambda item: (
            str(item.get("updated_at") or ""),
            str(item.get("created_at") or ""),
            str(item.get("article_task_id") or ""),
        ),
        reverse=True,
    )
    return matches[0] if matches else {}


def _planned_channels_for_keyword(
    snapshot: Dict[str, Any],
    *,
    keyword_id: str,
    fallback: int,
) -> int:
    latest_article = _latest_article_task_by_keyword(snapshot, keyword_id)
    if latest_article:
        for field_name in ("actual_channel_count", "planned_channel_count", "variant_total"):
            value = latest_article.get(field_name)
            if value not in (None, ""):
                return max(int(value), 1)

    publish_rows = [
        dict(item)
        for item in snapshot.get("publish_tasks", [])
        if str(item.get("keyword_id") or "").strip() == keyword_id
    ]
    if publish_rows:
        return max(len(publish_rows), 1)
    return max(fallback, 1)


def _require_feishu_credentials(settings: FeishuSettings) -> None:
    missing = [
        key
        for key, value in {
            "FEISHU_APP_ID": settings.app_id,
            "FEISHU_APP_SECRET": settings.app_secret,
            "FEISHU_BASE_TOKEN": settings.base_token,
        }.items()
        if not value
    ]
    if missing:
        raise RuntimeError(f"缺少飞书环境变量: {', '.join(missing)}")


def _fetch_intake_from_feishu_record(record_id: str):
    settings = FeishuSettings.from_env()
    _require_feishu_credentials(settings)
    client = FeishuBitableClient(settings)
    record = client.get_record(settings.table_ids["intake"], record_id)
    return intake_payload_from_feishu_record(record)


def _load_intake_payload(payload: Dict[str, Any]) -> IntakePayload:
    if isinstance(payload.get("intake_payload"), dict):
        return _hydrate_intake_strategy(IntakePayload.from_dict(dict(payload["intake_payload"])))

    input_mode = str(payload.get("input_mode", "local_json")).strip() or "local_json"
    if input_mode == "feishu_record":
        record_id = _require_text(payload.get("feishu_record_id"), "feishu_record_id")
        return _hydrate_intake_strategy(_fetch_intake_from_feishu_record(record_id))
    if input_mode != "local_json":
        raise RuntimeError(f"不支持的 input_mode: {input_mode}")

    intake_path = _resolve_existing_file(payload.get("intake_path"), "intake_path")
    return _hydrate_intake_strategy(bootstrap_from_intake(_read_json(intake_path)).intake)


def _hydrate_intake_strategy(intake: IntakePayload) -> IntakePayload:
    plan = intake.content_plan if isinstance(intake.content_plan, dict) else {}
    if not intake.selected_media_platforms:
        intake.selected_media_platforms = list(plan.get("media_platforms") or [])
    if not intake.strategy_snapshot_id:
        intake.strategy_snapshot_id = str(plan.get("strategy_snapshot_id") or "").strip()
    return intake


def _extract_bootstrap_payload(value: Dict[str, Any]) -> Dict[str, Any]:
    if "bootstrap" in value and isinstance(value.get("bootstrap"), dict):
        return dict(value["bootstrap"])
    return dict(value)


def _load_bootstrap_bundle(payload: Dict[str, Any]) -> BootstrapBundle:
    if isinstance(payload.get("bootstrap_payload"), dict):
        return BootstrapBundle.from_dict(_extract_bootstrap_payload(dict(payload["bootstrap_payload"])))

    bootstrap_path_text = str(payload.get("bootstrap_path") or "").strip()
    if bootstrap_path_text:
        bootstrap_path = _resolve_existing_file(bootstrap_path_text, "bootstrap_path")
        return BootstrapBundle.from_dict(_extract_bootstrap_payload(_read_json(bootstrap_path)))

    intake = _load_intake_payload(payload)
    if bool(payload.get("disable_keyword_expansion", False)):
        intake.expand_keyword_variants = False
    return bootstrap_from_intake(intake)


def _load_campaign_package(payload: Dict[str, Any]) -> Dict[str, Any]:
    if isinstance(payload.get("campaign_package"), dict):
        return dict(payload["campaign_package"])
    campaign_path = _resolve_existing_file(payload.get("campaign_path"), "campaign_path")
    return _read_json(campaign_path)


def _bootstrap_summary(bundle: BootstrapBundle) -> Dict[str, Any]:
    return {
        "project_id": bundle.project.project_id,
        "project_name": bundle.project.project_name,
        "brand_name": bundle.project.brand_name,
        "brand_fact_count": len(bundle.brand_facts),
        "keyword_count": len(bundle.keywords),
        "article_task_count": len(bundle.article_tasks),
        "detection_task_count": len(bundle.detection_tasks),
    }


def build_health_payload() -> Dict[str, Any]:
    from .storage import GeoMvpStore

    ollama_settings = OllamaSettings.from_env()
    ollama_health = OllamaClient(ollama_settings).health()
    settings = GeoMvpStore().build_settings()
    online_models = [
        item
        for item in settings.get("settings", {}).get("ai_providers", [])
        if item.get("enabled")
        and str(item.get("provider_type") or "").lower() not in {"template", "template-only", "ollama"}
        and item.get("api_key_configured")
        and str(item.get("base_url") or "").strip()
        and str(item.get("model_name") or "").strip()
    ]
    return {
        "ok": True,
        "service": "geo-local-api",
        "ollama": ollama_health,
        "online_models": online_models,
        "article_generation": {
            "configured": bool(online_models),
            "provider_count": len(online_models),
            "writer_model": online_models[0].get("model_name") if online_models else "",
            "review_model": next((item.get("model_name") for item in online_models if "文章审稿" in str(item.get("default_for") or "")), online_models[0].get("model_name") if online_models else ""),
        },
    }


def _probe_http_service(name: str, url: str, *, timeout_seconds: float = 1.2) -> Dict[str, Any]:
    started_at = datetime.now()
    try:
        request = Request(url, method="GET")
        with urlopen(request, timeout=timeout_seconds) as response:
            status_code = int(getattr(response, "status", 0) or 0)
        return {
            "name": name,
            "ok": 200 <= status_code < 500,
            "url": url,
            "status_code": status_code,
            "latency_ms": int((datetime.now() - started_at).total_seconds() * 1000),
        }
    except (OSError, URLError, TimeoutError) as error:
        return {
            "name": name,
            "ok": False,
            "url": url,
            "error": str(error),
            "latency_ms": int((datetime.now() - started_at).total_seconds() * 1000),
        }


def _count_enabled_tested(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    enabled_rows = [item for item in rows if item.get("enabled")]
    tested_rows = [
        item
        for item in enabled_rows
        if str(item.get("last_test_status") or "").strip().lower() in {"ok", "pass", "success", "通过", "正常"}
    ]
    return {
        "enabled_count": len(enabled_rows),
        "tested_ok_count": len(tested_rows),
        "total_count": len(rows),
    }


def _build_link_health_status(db_path: Path) -> Dict[str, Any]:
    import sqlite3

    if not db_path.exists():
        return {
            "ok": False,
            "status": "missing_db",
            "total": 0,
            "healthy": 0,
            "broken": 0,
            "pending": 0,
            "message": "默认数据库不存在，无法统计链接巡检。",
        }
    try:
        with closing(sqlite3.connect(db_path)) as connection:
            connection.row_factory = sqlite3.Row
            exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'publish_receipts' LIMIT 1"
            ).fetchone()
            if not exists:
                return {
                    "ok": False,
                    "status": "missing_table",
                    "total": 0,
                    "healthy": 0,
                    "broken": 0,
                    "pending": 0,
                    "message": "尚未建立发布回执表，存活率巡检没有证据来源。",
                }
            rows = connection.execute(
                "SELECT link_status FROM publish_receipts ORDER BY checked_at DESC, created_at DESC LIMIT 500"
            ).fetchall()
    except Exception as error:  # pragma: no cover - defensive status probe
        return {
            "ok": False,
            "status": "probe_failed",
            "total": 0,
            "healthy": 0,
            "broken": 0,
            "pending": 0,
            "message": str(error),
        }
    total = len(rows)
    broken = 0
    healthy = 0
    for row in rows:
        text = str(row["link_status"] or "").strip()
        lower = text.lower()
        if re.search(r"失败|异常|404|失效|断链|不可访问|failed|error", text, re.IGNORECASE) or lower in {"fail", "failed", "error"}:
            broken += 1
        elif re.search(r"已收录|收录成功|已发布|可访问|正常|发布成功|live|ok|success|published|indexed", text, re.IGNORECASE):
            healthy += 1
    pending = max(0, total - healthy - broken)
    return {
        "ok": bool(total and broken == 0 and pending == 0),
        "status": "ok" if total and broken == 0 and pending == 0 else "needs_review" if total else "no_evidence",
        "total": total,
        "healthy": healthy,
        "broken": broken,
        "pending": pending,
        "message": f"{healthy}/{total} 条链接有存活证据，{broken} 条异常，{pending} 条待确认。" if total else "尚无发布回执或链接巡检证据。",
    }


def _probe_publish_url(url: str, timeout_seconds: float = 5.0) -> Dict[str, Any]:
    parsed = urlparse(str(url or "").strip())
    if parsed.scheme not in {"http", "https"}:
        return {
            "ok": False,
            "status": 0,
            "link_status": "不可访问",
            "message": "仅支持 http/https 链接巡检。",
        }
    request = Request(
        parsed.geturl(),
        method="GET",
        headers={
            "User-Agent": "GEO-LinkHealth/1.0",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    try:
        with urlopen(request, timeout=timeout_seconds) as response:
            status = int(getattr(response, "status", 0) or response.getcode() or 0)
            ok = 200 <= status < 400
            return {
                "ok": ok,
                "status": status,
                "link_status": "可访问" if ok else f"状态码异常 {status}",
                "message": f"HTTP {status}",
            }
    except Exception as error:  # pragma: no cover - depends on live network
        return {
            "ok": False,
            "status": 0,
            "link_status": "不可访问",
            "message": str(error),
        }


def build_system_status_payload(payload: Dict[str, Any] | None = None) -> Dict[str, Any]:
    from .services.codex_client import CodexSettings
    from .services.publisher import PublisherSettings
    from .storage import GeoMvpStore

    health = build_health_payload()
    feishu = FeishuSettings.from_env()
    codex = CodexSettings.from_env()
    publisher = PublisherSettings.from_env()
    payload = payload or {}
    db_path_value = _resolve_optional_db_path(payload.get("db_path"))
    db_path_path = Path(db_path_value).resolve() if db_path_value else (WORKSPACE_ROOT / "output" / "geo_mvp.sqlite").resolve()
    settings_payload = GeoMvpStore(db_path_value).build_settings()
    settings_summary = settings_payload.get("summary", {})
    settings = settings_payload.get("settings", {})
    detection_probe = _count_enabled_tested(settings.get("detection_platforms", []))
    media_probe = _count_enabled_tested(settings.get("media_platforms", []))
    system_settings = settings.get("system_settings", {})
    online_providers = [
        item
        for item in settings.get("ai_providers", [])
        if item.get("enabled")
        and str(item.get("provider_type") or "").lower() not in {"template", "template-only", "ollama"}
        and item.get("api_key_configured")
        and str(item.get("base_url") or "").strip()
        and str(item.get("model_name") or "").strip()
    ]
    stealth_setting = (system_settings.get("stealth_collection") or {}).get("value") or {}
    stealth_require_verified = stealth_setting.get("require_verified") is not False
    stealth_checks = {
        "session_cleanup": bool(stealth_setting.get("session_cleanup_enabled")),
        "proxy_rotation": bool(stealth_setting.get("proxy_rotation_enabled")),
        "fingerprint_isolation": bool(stealth_setting.get("fingerprint_isolation_enabled")),
        "first_question_mode": bool(stealth_setting.get("first_question_mode")),
        "verification_record": bool(stealth_setting.get("verification_note") or stealth_setting.get("verified_at")),
    }
    stealth_missing = [key for key, ok in stealth_checks.items() if not ok]
    stealth_ok = bool((not stealth_require_verified) or not stealth_missing)
    stealth_environment = {
        "ok": stealth_ok,
        "require_verified": stealth_require_verified,
        "checks": stealth_checks,
        "missing": stealth_missing,
        "proxy_profile": stealth_setting.get("proxy_profile") or "",
        "fingerprint_profile": stealth_setting.get("fingerprint_profile") or "",
        "verified_at": stealth_setting.get("verified_at") or "",
        "message": (
            "无痕采集配置已验证：会话清理、通道切换、指纹隔离和首问模式齐备。"
            if stealth_ok and stealth_require_verified
            else "当前允许未验证无痕环境继续检测。"
            if not stealth_require_verified
            else "无痕采集未验证，缺少：" + "、".join(
                {
                    "session_cleanup": "Session 清理",
                    "proxy_rotation": "代理/通道切换",
                    "fingerprint_isolation": "指纹隔离",
                    "first_question_mode": "首问纯净模式",
                    "verification_record": "验证记录",
                }.get(item, item)
                for item in stealth_missing
            )
        ),
    }
    detection_environment = {
        **detection_probe,
        "ok": bool(
            detection_probe["enabled_count"]
            and detection_probe["tested_ok_count"] >= detection_probe["enabled_count"]
            and stealth_environment["ok"]
        ),
        "message": (
            f"{detection_probe['tested_ok_count']}/{detection_probe['enabled_count']} 个启用检测入口已通过测试，{stealth_environment['message']}"
            if detection_probe["enabled_count"] and stealth_environment["ok"]
            else stealth_environment["message"]
            if detection_probe["enabled_count"]
            else "未启用检测入口，不能证明无痕采集环境。"
        ),
    }
    media_environment = {
        **media_probe,
        "ok": bool(media_probe["enabled_count"]),
        "message": f"已启用 {media_probe['enabled_count']} 个媒介平台。" if media_probe["enabled_count"] else "未启用媒介平台。",
    }
    bridge_probe = _probe_http_service("publish_bridge", "http://127.0.0.1:8797/health")
    publish_runtime = {
        "mode": publisher.mode,
        "vendor": publisher.vendor,
        "bridge_url": publisher.bridge_url,
        "webhook_url": publisher.webhook_url,
        "requires_live_bridge": publisher.mode == "bridge",
        "requires_live_webhook": publisher.mode == "webhook",
        "ok": (
            bool(media_probe["enabled_count"])
            and (
                publisher.mode not in {"bridge", "webhook"}
                or (publisher.mode == "bridge" and bool(bridge_probe.get("ok")) and bool(publisher.bridge_url))
                or (publisher.mode == "webhook" and bool(publisher.webhook_url))
            )
        ),
        "message": (
            "当前为模拟发布模式，不触达真实平台。"
            if publisher.mode == "mock"
            else "当前为人工/本地记录模式，请补录回执。"
            if publisher.mode in {"manual", "local"}
            else "发布桥在线，可执行桥接发文。"
            if publisher.mode == "bridge" and bridge_probe.get("ok") and publisher.bridge_url
            else "发布桥未就绪，不能执行桥接发文。"
            if publisher.mode == "bridge"
            else "Webhook 已配置，执行前需确认第三方接口可用。"
            if publisher.mode == "webhook" and publisher.webhook_url
            else "Webhook 未配置，不能执行真实发文。"
            if publisher.mode == "webhook"
            else f"当前发布模式：{publisher.mode or '-'}。"
        ),
    }
    link_health = _build_link_health_status(db_path_path)
    scheduler_runs = list_job_runs({
        "db_path": db_path_value,
        "job_name": "serve-due-schedule-runner",
        "limit": 1,
    }).get("job_runs", [])
    latest_scheduler = scheduler_runs[0] if scheduler_runs else {}
    scheduler_output = latest_scheduler.get("output") or {}
    scheduler_input = latest_scheduler.get("input") or {}
    scheduler_status = {
        "ok": bool(latest_scheduler and not int(scheduler_output.get("failed_count") or 0)),
        "has_runs": bool(latest_scheduler),
        "last_finished_at": latest_scheduler.get("finished_at") or "",
        "last_status": latest_scheduler.get("status") or "未运行",
        "last_run_index": scheduler_input.get("run_index") or "",
        "last_due_count": int(scheduler_output.get("due_count") or 0),
        "last_executed_count": int(scheduler_output.get("executed_count") or 0),
        "last_completed_count": int(scheduler_output.get("completed_count") or 0),
        "last_failed_count": int(scheduler_output.get("failed_count") or 0),
        "message": (
            f"最近第 {scheduler_input.get('run_index')} 轮：到期 {scheduler_output.get('due_count', 0)}，执行 {scheduler_output.get('executed_count', 0)}，失败 {scheduler_output.get('failed_count', 0)}。"
            if latest_scheduler
            else "尚未发现到期计划 runner 执行记录。"
        ),
    }
    return {
        "ok": True,
        "checked_at": now_text(),
        "local_api": {
            "ok": True,
            "url": "http://127.0.0.1:8789/health",
        },
        "ollama": health["ollama"],
        "n8n": _probe_http_service("n8n", "http://127.0.0.1:5678/"),
        "publish_bridge": bridge_probe,
        "publish_runtime": publish_runtime,
        "default_db": {
            "ok": db_path_path.exists(),
            "path": str(db_path_path),
            "size": db_path_path.stat().st_size if db_path_path.exists() else 0,
        },
        "feishu": {
            "ok": bool(feishu.app_id and feishu.app_secret and feishu.base_token),
            "base_token_configured": bool(feishu.base_token),
            "app_configured": bool(feishu.app_id and feishu.app_secret),
            "field_key_mode": feishu.field_key_mode,
        },
        "model": {
            "writer_model": online_providers[0].get("model_name") if online_providers else "",
            "review_model": next((item.get("model_name") for item in online_providers if "文章审稿" in str(item.get("default_for") or "")), online_providers[0].get("model_name") if online_providers else ""),
            "online_configured": bool(online_providers),
            "online_provider_count": len(online_providers),
            "online_provider_names": [item.get("provider_name") for item in online_providers],
            "online_provider_ids": [item.get("provider_id") for item in online_providers],
            "codex_configured": codex.available,
            "codex_base_url": codex.base_url,
            "codex_model": codex.model,
            "codex_vendor": codex.vendor,
            "article_generation_priority": "online-api" if online_providers else "not-configured",
        },
        "settings": settings_summary,
        "detection_environment": detection_environment,
        "stealth_environment": stealth_environment,
        "media_environment": media_environment,
        "link_health": link_health,
        "scheduler": scheduler_status,
    }


def get_settings(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    result = store.build_settings()
    result["ok"] = True
    return result


def save_settings(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    result = store.save_settings(payload)
    result["ok"] = True
    return result


def verify_stealth_environment(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    mode = str(payload.get("mode") or os.getenv("GEO_DETECTION_MODE") or "manual").strip().lower()
    verification_note = str(payload.get("verification_note") or payload.get("note") or "").strip()
    if not verification_note:
        verification_note = (
            "本地 smoke 已验证无痕采集门禁配置。"
            if mode == "mock"
            else "已完成人工无痕采集环境验收。"
        )
    verified_at = now_text()
    next_value = {
        "require_verified": True,
        "session_cleanup_enabled": bool(payload.get("session_cleanup_enabled", True)),
        "proxy_rotation_enabled": bool(payload.get("proxy_rotation_enabled", True)),
        "fingerprint_isolation_enabled": bool(payload.get("fingerprint_isolation_enabled", True)),
        "first_question_mode": bool(payload.get("first_question_mode", True)),
        "proxy_profile": str(payload.get("proxy_profile") or ("mock-local" if mode == "mock" else "verified-profile")).strip(),
        "fingerprint_profile": str(payload.get("fingerprint_profile") or ("mock-isolated" if mode == "mock" else "isolated-profile")).strip(),
        "verification_mode": mode,
        "verification_note": verification_note,
        "verified_at": verified_at,
    }
    setting_result = store.update_system_setting_value(
        setting_key="stealth_collection",
        section="stealth",
        value=next_value,
        notes="检测前置无痕采集门禁：会话清理、通道切换、指纹隔离和首问模式。",
        action="verify",
        summary=f"无痕采集环境验证通过：{mode}",
    )
    status = build_system_status_payload({"db_path": str(store.db_path)})
    output = {
        "ok": True,
        "db_path": str(store.db_path),
        "verified_at": verified_at,
        "mode": mode,
        "setting": setting_result,
        "stealth_environment": status.get("stealth_environment", {}),
    }
    started_at = str(payload.get("started_at") or verified_at)
    output["job_run"] = store.log_job_run(
        job_name="verify-stealth-environment",
        project_id=str(payload.get("project_id") or ""),
        status="success",
        started_at=started_at,
        input_payload={
            "mode": mode,
            "project_id": str(payload.get("project_id") or ""),
            "db_path": str(store.db_path),
        },
        output_payload={
            "verified_at": verified_at,
            "stealth_ok": bool(output["stealth_environment"].get("ok")),
            "missing": output["stealth_environment"].get("missing", []),
        },
    )
    return output


def _mask_test_message(value: Any) -> str:
    text = str(value or "")
    text = re.sub(r"Bearer\s+[A-Za-z0-9_\-\.]+", "Bearer ***", text, flags=re.IGNORECASE)
    for pattern in (r"(api[_-]?key=)[^&\s]+", r"(token=)[^&\s]+"):
        text = re.sub(pattern, r"\1***", text, flags=re.IGNORECASE)
    return text[:500]


def test_ai_settings(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .config import OllamaSettings
    from .services.llm_client import LLMClient, LLMProvider
    from .services.ollama import OllamaClient
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    provider = dict(payload.get("provider") or payload)
    provider_id = str(provider.get("provider_id") or "").strip()
    saved_provider = store.get_setting_row("ai_providers", "provider_id", provider_id) if provider_id else {}
    provider_type = str(provider.get("provider_type") or "").strip().lower()
    if not provider_type:
        provider_type = str(saved_provider.get("provider_type") or "").strip().lower()
    base_url = str(provider.get("base_url") or saved_provider.get("base_url") or "").strip().rstrip("/")
    model_name = str(provider.get("model_name") or saved_provider.get("model_name") or "").strip()
    timeout_ms = max(int(provider.get("timeout_ms") or saved_provider.get("timeout_ms") or 60000), 1000)
    ok = False
    message = ""

    try:
        if provider_type == "template":
            ok = True
            message = "模板模式不需要外部连接。"
        elif provider_type == "ollama":
            settings = OllamaSettings(base_url=base_url or "http://127.0.0.1:11434", writer_model=model_name or "qwen2.5:7b", review_model=model_name or "qwen2.5:7b")
            health = OllamaClient(settings, timeout=max(int(timeout_ms / 1000), 1)).health()
            ok = bool(health.get("ok"))
            message = "Ollama 可用。" if ok else str(health.get("error") or "Ollama 未就绪。")
        else:
            provider_row = {
                **saved_provider,
                **provider,
                "base_url": base_url,
                "model_name": model_name,
                "api_key": str(provider.get("api_key") or saved_provider.get("api_key") or "").strip(),
                "timeout_ms": timeout_ms,
            }
            llm_provider = LLMProvider.from_row(provider_row)
            if not llm_provider.configured:
                raise RuntimeError("缺少 Base URL、模型名称或 API 密钥。")
            LLMClient(llm_provider).probe()
            ok = True
            message = f"{llm_provider.provider_name} 接口可用，模型：{llm_provider.model_name}。"
    except Exception as error:
        ok = False
        message = _mask_test_message(str(error))

    if provider_id:
        store.update_setting_test_status(
            table="ai_providers",
            primary_key="provider_id",
            item_id=provider_id,
            ok=ok,
            message=message,
        )
    return {"ok": True, "test_ok": ok, "provider_id": provider_id, "message": message}


def test_media_platform(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    platform = dict(payload.get("platform") or payload)
    platform_id = str(platform.get("platform_id") or "").strip()
    saved_platform = store.get_setting_row("media_platforms", "platform_id", platform_id) if platform_id else {}
    mode = str(platform.get("publish_mode") or saved_platform.get("publish_mode") or "").strip().lower()
    url = str(platform.get("api_base_url") or saved_platform.get("api_base_url") or "").strip()
    ok = False
    message = ""
    try:
        if mode in {"mock", "manual"}:
            ok = True
            message = "该平台当前为人工或 mock 模式，不需要外部连接。"
        elif not url:
            raise RuntimeError("缺少平台接口地址。")
        else:
            probe_url = url.rstrip("/")
            if not probe_url.endswith("/health"):
                probe_url = f"{probe_url}/health"
            request = Request(probe_url, method="GET")
            api_key = str(platform.get("api_key") or saved_platform.get("api_key") or "").strip()
            if api_key:
                request.add_header("Authorization", f"Bearer {api_key}")
            with urlopen(request, timeout=3.0) as response:
                status_code = int(getattr(response, "status", 0) or 0)
            ok = 200 <= status_code < 500
            message = f"媒介接口已响应，HTTP {status_code}。"
    except Exception as error:
        ok = False
        message = _mask_test_message(str(error))

    if platform_id:
        store.update_setting_test_status(
            table="media_platforms",
            primary_key="platform_id",
            item_id=platform_id,
            ok=ok,
            message=message,
        )
    return {"ok": True, "test_ok": ok, "platform_id": platform_id, "message": message}


def test_detection_platform(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    platform = dict(payload.get("platform") or payload)
    platform_id = str(platform.get("platform_id") or "").strip()
    entry_url = str(platform.get("entry_url") or "").strip()
    mode = str(platform.get("automation_mode") or "").strip().lower()
    ok = False
    message = ""
    try:
        if not entry_url or mode == "manual":
            ok = True
            message = "该检测平台为人工模式或未配置入口，不需要自动连接测试。"
        else:
            request = Request(entry_url, method="GET")
            with urlopen(request, timeout=3.0) as response:
                status_code = int(getattr(response, "status", 0) or 0)
            ok = 200 <= status_code < 500
            message = f"检测入口已响应，HTTP {status_code}。"
    except Exception as error:
        ok = False
        message = _mask_test_message(str(error))

    if platform_id:
        store.update_setting_test_status(
            table="detection_platforms",
            primary_key="platform_id",
            item_id=platform_id,
            ok=ok,
            message=message,
        )
    return {"ok": True, "test_ok": ok, "platform_id": platform_id, "message": message}


def test_feishu_settings(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .services.feishu import FeishuBitableClient
    from .storage import GeoMvpStore

    raw = dict(payload.get("feishu") or payload)
    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    saved = store.get_system_setting_value("feishu")
    settings = FeishuSettings.from_env()
    next_settings = FeishuSettings(
        app_id=str(raw.get("app_id") or saved.get("app_id") or settings.app_id or "").strip(),
        app_secret=str(raw.get("app_secret") or saved.get("app_secret") or settings.app_secret or "").strip(),
        base_token=str(raw.get("base_token") or saved.get("base_token") or settings.base_token or "").strip(),
        table_ids=settings.table_ids,
        field_key_mode=str(raw.get("field_key_mode") or saved.get("field_key_mode") or settings.field_key_mode or "id").strip(),
    )
    if not (next_settings.app_id and next_settings.app_secret and next_settings.base_token):
        return {"ok": True, "test_ok": False, "message": "飞书 App ID、App Secret 或 Base Token 未完整配置。"}
    try:
        FeishuBitableClient(next_settings, timeout=8)._get_tenant_access_token()
    except Exception as error:
        return {"ok": True, "test_ok": False, "message": _mask_test_message(str(error))}
    return {"ok": True, "test_ok": True, "message": "飞书 tenant_access_token 获取成功。"}


def test_database_path(payload: Dict[str, Any]) -> Dict[str, Any]:
    raw_path = str(payload.get("db_path") or payload.get("active_db_path") or "").strip()
    if not raw_path:
        return {"ok": True, "test_ok": False, "message": "缺少数据库路径。"}
    path = Path(raw_path).resolve()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path)
        connection.execute("PRAGMA schema_version").fetchone()
        connection.close()
    except Exception as error:
        return {"ok": True, "test_ok": False, "path": str(path), "message": str(error)}
    return {"ok": True, "test_ok": True, "path": str(path), "message": "SQLite 路径可读写。"}


def list_projects(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    limit = int(payload.get("limit", 50) or 50)
    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    result = store.list_project_summaries(limit=limit)
    result["ok"] = True
    return result


def list_company_index(payload: Dict[str, Any]) -> Dict[str, Any]:
    query = str(payload.get("q") or payload.get("query") or "").strip().lower()
    projects_result = list_projects(payload)
    exposure_result = list_exposure_sessions(payload)
    rows: List[Dict[str, Any]] = []

    for project in projects_result.get("projects", []):
        rollup = project.get("rollup") or {}
        company_name = str(project.get("company_name") or project.get("customer_name") or project.get("brand_name") or "").strip()
        brand_name = str(project.get("brand_name") or "").strip()
        product_name = str(project.get("product_or_service") or "").strip()
        updated_at = str(project.get("updated_at") or project.get("created_at") or "").strip()
        status = str(rollup.get("delivery_status") or project.get("status") or "").strip()
        search_text = " ".join([company_name, brand_name, product_name, str(project.get("project_name") or ""), updated_at, status]).lower()
        if query and query not in search_text:
            continue
        rows.append(
            {
                "kind": "project",
                "id": project.get("project_id"),
                "project_id": project.get("project_id"),
                "session_id": "",
                "company_name": company_name,
                "brand_name": brand_name,
                "product_name": product_name,
                "title": company_name or brand_name or project.get("project_name") or "未命名公司",
                "subtitle": f"{brand_name or product_name or '项目'} · {updated_at or '-'}",
                "status": status,
                "updated_at": updated_at,
                "metric": rollup.get("overall_visibility"),
                "delivery_status": status,
                "overall_visibility": rollup.get("overall_visibility"),
                "mention_rate": rollup.get("average_mention"),
                "published_count": rollup.get("published_count"),
                "indexed_count": rollup.get("indexed_count"),
                "publish_count": rollup.get("publish_count"),
                "publish_failed_count": rollup.get("publish_failed_count"),
                "due_schedule_count": rollup.get("due_schedule_count"),
                "latest_detection_at": rollup.get("latest_detection_at"),
                "next_action": rollup.get("next_action"),
                "risk_tags": rollup.get("risk_tags") or [],
                "target_platforms": project.get("target_platforms") or project.get("target_platforms_json") or [],
                "baseline_ready": bool(rollup.get("baseline_ready")),
            }
        )

    for session in exposure_result.get("sessions", []):
        company_name = str(session.get("company_name") or session.get("brand_name") or "").strip()
        brand_name = str(session.get("brand_name") or "").strip()
        product_name = str(session.get("product_name") or "").strip()
        updated_at = str(session.get("updated_at") or session.get("created_at") or "").strip()
        status = str(session.get("status") or "").strip()
        search_text = " ".join([company_name, brand_name, product_name, updated_at, status]).lower()
        if query and query not in search_text:
            continue
        rows.append(
            {
                "kind": "exposure",
                "id": session.get("session_id"),
                "project_id": session.get("source_project_id") or "",
                "session_id": session.get("session_id"),
                "company_name": company_name,
                "brand_name": brand_name,
                "product_name": product_name,
                "title": company_name or brand_name or "未命名检测批次",
                "subtitle": f"{product_name or brand_name or '曝光检测'} · {updated_at or '-'}",
                "status": status,
                "updated_at": updated_at,
                "metric": session.get("exposure_rate"),
            }
        )

    rows.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
    return {
        "ok": True,
        "db_path": projects_result.get("db_path") or exposure_result.get("db_path"),
        "query": query,
        "items": rows,
        "item_count": len(rows),
    }


def get_project_snapshot(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    project_id = _require_text(payload.get("project_id"), "project_id")
    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    snapshot = store.build_project_snapshot(project_id)
    return {
        "ok": True,
        "db_path": str(store.db_path),
        "snapshot": snapshot,
    }


def get_company_workspace(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    workspace = store.build_company_workspace(
        project_id=str(payload.get("project_id") or "").strip(),
        company_id=str(payload.get("company_id") or "").strip(),
    )
    return {"ok": True, "db_path": str(store.db_path), "workspace": workspace}


def get_company_knowledge_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    project_id = str(payload.get("project_id") or "").strip()
    company_id = str(payload.get("company_id") or "").strip()
    if not project_id and not company_id:
        raise RuntimeError("缺少 project_id 或 company_id")
    snapshot = store.build_project_snapshot(project_id) if project_id else store.build_company_workspace(company_id=company_id)
    resolved_project = snapshot.get("project") or {}
    resolved_company = snapshot.get("company") or {}
    resolved_company_id = company_id or str(resolved_company.get("company_id") or resolved_project.get("company_id") or "").strip()
    if not resolved_company_id:
        raise RuntimeError("未找到公司 ID")
    return {
        "ok": True,
        "db_path": str(store.db_path),
        "knowledge": load_company_knowledge(
            db_path=store.db_path,
            company_id=resolved_company_id,
            snapshot=snapshot,
        ),
    }


def save_company_knowledge_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    project_id = str(payload.get("project_id") or "").strip()
    company_id = str(payload.get("company_id") or "").strip()
    if not project_id and not company_id:
        raise RuntimeError("缺少 project_id 或 company_id")
    snapshot = store.build_project_snapshot(project_id) if project_id else store.build_company_workspace(company_id=company_id)
    project = snapshot.get("project") or {}
    company = snapshot.get("company") or {}
    resolved_project_id = project_id or str(project.get("project_id") or "").strip()
    resolved_company_id = company_id or str(company.get("company_id") or project.get("company_id") or "").strip()
    knowledge = dict(payload.get("knowledge") or {})
    company_doc = dict(knowledge.get("company") or {})
    facts = list(knowledge.get("brand_facts") or [])
    competitors = list(knowledge.get("competitors") or [])
    saved_files = save_company_knowledge(
        db_path=store.db_path,
        company_id=resolved_company_id,
        data=knowledge,
    )
    sync_payload = {
        "db_path": str(store.db_path),
        "company_id": resolved_company_id,
        "project_id": resolved_project_id,
        "company_name": company_doc.get("company_name") or company.get("company_name") or project.get("customer_name"),
        "brand_name": company_doc.get("brand_name") or project.get("brand_name") or company.get("brand_name"),
        "company_entity": company_doc.get("company_entity") or project.get("company_entity"),
        "product_or_service": company_doc.get("product_or_service") or project.get("product_or_service"),
        "website": company_doc.get("website") or project.get("website"),
        "contact_name": company_doc.get("contact_name") or project.get("contact_name"),
        "contact_phone": company_doc.get("contact_phone") or project.get("contact_phone"),
        "regions": company_doc.get("regions") or [],
        "core_keywords": company_doc.get("core_keywords") or [],
        "target_platforms": company_doc.get("target_platforms") or [],
        "banned_terms": company_doc.get("banned_terms") or [],
        "competitor_terms": [str(item.get("name") or item).strip() for item in competitors if str(item.get("name") or item).strip()],
        "brand_facts": [str(item.get("statement") or item).strip() for item in facts if str(item.get("statement") or item).strip()],
        "optimization_directions": knowledge.get("optimization_directions") or [],
        "structured_brand_facts": facts,
        "competitor_profiles": competitors,
        "selected_media_platforms": company_doc.get("selected_media_platforms") or company_doc.get("target_platforms") or [],
        "notes": company_doc.get("notes") or project.get("notes") or "",
    }
    profile_result = store.save_company_profile(sync_payload)
    strategy_result = store.save_strategy_snapshot(
        project_id=profile_result.get("project_id") or resolved_project_id,
        company_id=profile_result.get("company_id") or resolved_company_id,
        strategy={
            "company": company_doc,
            "optimization_directions": knowledge.get("optimization_directions") or [],
            "brand_facts": facts,
            "competitors": competitors,
            "selected_media_platforms": sync_payload.get("selected_media_platforms") or [],
        },
        source="company_knowledge",
    )
    saved_files["strategy_snapshot"] = strategy_result
    refreshed = store.build_project_snapshot(profile_result.get("project_id") or resolved_project_id)
    saved_files["knowledge"] = load_company_knowledge(
        db_path=store.db_path,
        company_id=profile_result.get("company_id") or resolved_company_id,
        snapshot=refreshed,
    )
    return {"ok": True, "db_path": str(store.db_path), **saved_files, "profile": profile_result}


def list_article_queues(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    project_id = _require_text(payload.get("project_id"), "project_id")
    return {"ok": True, "db_path": str(store.db_path), "queues": store.list_article_queues(project_id)}


def get_article_queue(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    queue_id = _require_text(payload.get("queue_id"), "queue_id")
    return {"ok": True, "db_path": str(store.db_path), "queue": store.get_article_queue(queue_id)}


def save_article_content(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    queue_id = _require_text(payload.get("queue_id"), "queue_id")
    article_task_id = _require_text(payload.get("article_task_id"), "article_task_id")
    body_markdown = _require_text(payload.get("body_markdown"), "body_markdown")
    queue = store.save_article_content(queue_id, article_task_id, body_markdown)
    return {"ok": True, "db_path": str(store.db_path), "queue": queue}


def create_article_queue(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    project_id = _require_text(payload.get("project_id"), "project_id")
    selections = dict(payload.get("selections") or {})
    queue = store.create_article_queue(project_id=project_id, selections=selections)
    return {"ok": True, "db_path": str(store.db_path), "queue": queue}


def delete_article_queue(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    queue_id = _require_text(payload.get("queue_id"), "queue_id")
    return {"ok": True, "db_path": str(store.db_path), **store.delete_article_queue(queue_id)}


def publish_article_queue(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    queue_id = _require_text(payload.get("queue_id"), "queue_id")
    result = store.publish_article_queue(queue_id)
    return {"ok": True, "db_path": str(store.db_path), **result}


def run_article_queue(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Materialize a saved Cartesian-product queue through the existing article pipeline."""
    from .storage import GeoMvpStore

    started_at = now_text()
    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    queue_id = _require_text(payload.get("queue_id"), "queue_id")
    queue = store.get_article_queue(queue_id)
    project_id = str(queue.get("project_id") or "").strip()
    snapshot = store.build_project_snapshot(project_id)
    settings = store.build_settings().get("settings", {})
    selection = dict(queue.get("selection") or {})
    keywords = {str(item.get("keyword_id")): dict(item) for item in snapshot.get("keywords", [])}
    templates = {
        str(item.get("template_id")): dict(item)
        for item in settings.get("article_templates", [])
        if item.get("enabled", True)
    }
    accounts = {
        str(item.get("account_id")): dict(item)
        for item in settings.get("media_accounts", [])
        if item.get("enabled", True)
    }
    project = dict(snapshot.get("project") or {})
    company = dict(snapshot.get("company") or {})
    strategy = dict((snapshot.get("strategy_snapshot") or {}).get("snapshot") or {})
    selected_competitor_ids = {str(item) for item in selection.get("competitor_ids", [])}
    competitors = [
        dict(item)
        for item in strategy.get("competitors", [])
        if not selected_competitor_ids or str(item.get("competitor_id") or item.get("id") or item.get("name")) in selected_competitor_ids
    ]
    if not competitors:
        competitors = [dict(item) for item in strategy.get("competitors", []) if isinstance(item, dict)]

    item_groups: Dict[str, List[Dict[str, Any]]] = {}
    article_tasks: List[Dict[str, Any]] = []
    unique_media: Dict[str, Dict[str, Any]] = {}
    links: Dict[str, Dict[str, str]] = {}
    for item in queue.get("items", []):
        keyword_id = str(item.get("keyword_id") or "")
        template_id = str(item.get("template_id") or "")
        if keyword_id not in keywords or template_id not in templates:
            raise RuntimeError("队列引用的关键词或模板已不存在，请删除队列后重新编排。")
        account_id = str(item.get("media_account_id") or "")
        account = accounts.get(account_id, {})
        channel = {
            "account_id": account_id,
            "channel_name": f"{item.get('media_name') or account.get('platform_name') or '媒介'} / {item.get('account_name') or account.get('account_name') or '默认账号'}",
            "platform_key": str(item.get("media_platform_id") or account.get("platform_id") or "media"),
            "channel_type": "媒体账号",
            "source": str(item.get("media_name") or account.get("platform_name") or "媒介平台"),
            "price": float(item.get("unit_price") or account.get("price") or 0),
            "price_known": bool(item.get("price_known") or account.get("price_known")),
        }
        unique_media[account_id] = channel
        group_key = f"{keyword_id}|{template_id}"
        item_groups.setdefault(group_key, []).append(item)

    for index, (group_key, items) in enumerate(item_groups.items(), start=1):
        first = items[0]
        keyword = keywords[str(first["keyword_id"])]
        template = templates[str(first["template_id"])]
        base_id = f"queue-{queue_id}-{index:03d}"
        article_tasks.append({
            "article_task_id": base_id,
            "project_id": project_id,
            "keyword_id": str(keyword["keyword_id"]),
            "keyword": str(keyword.get("keyword") or ""),
            "template_hint": str(template.get("template_id") or template.get("template_name") or ""),
            "planned_channel_count": len(items),
            "status": "待生成",
        })
        for variant_index, item in enumerate(items, start=1):
            article_id = f"{base_id}-{variant_index:02d}"
            links[str(item["queue_item_id"])] = {
                "article_task_id": article_id,
                "publish_task_id": f"publish-{article_id}-01",
            }

    if not article_tasks:
        raise RuntimeError("队列没有可运行的文章任务。")
    store.link_article_queue_items(queue_id, links)
    store.mark_article_queue_running(queue_id)
    target_platforms = _json_load_list(project.get("target_platforms_json"))
    regions = _json_load_list(project.get("regions_json"))
    selected_media = list(unique_media.values())
    intake = {
        "customer_name": project.get("customer_name") or company.get("company_name") or "",
        "project_name": project.get("project_name") or "GEO 项目",
        "brand_name": project.get("brand_name") or company.get("brand_name") or "",
        "product_or_service": project.get("product_or_service") or company.get("product_name") or "",
        "company_entity": project.get("company_entity") or company.get("company_name") or "",
        "intake_id": project.get("intake_id") or project_id,
        "website": project.get("website") or company.get("website") or "",
        "regions": regions,
        "core_keywords": [str(item.get("keyword") or "") for item in keywords.values()],
        "expand_keyword_variants": False,
        "banned_terms": [],
        "competitor_terms": [str(item.get("name") or "") for item in competitors if item.get("name")],
        "target_platforms": target_platforms,
        "delivery_cycle_days": int(project.get("delivery_cycle_days") or 30),
        "exposure_threshold": float(project.get("exposure_threshold") or 0.6),
        "mention_threshold": float(project.get("mention_threshold") or 0.5),
        "notes": project.get("notes") or "",
        "brand_facts": [str(item.get("statement") or "") for item in snapshot.get("brand_facts", []) if item.get("statement")],
        "optimization_directions": strategy.get("optimization_directions", []),
        "structured_brand_facts": snapshot.get("brand_facts", []),
        "competitor_profiles": competitors,
        "selected_media_platforms": selected_media,
        "template_overrides": settings.get("article_templates", []),
        "strategy_snapshot_id": str((snapshot.get("strategy_snapshot") or {}).get("strategy_snapshot_id") or ""),
        "regeneration_context": {},
    }
    bootstrap_payload = {
        "intake": intake,
        "project": {
            "project_id": project_id,
            "project_name": project.get("project_name") or "GEO 项目",
            "customer_name": intake["customer_name"],
            "brand_name": intake["brand_name"],
            "product_or_service": intake["product_or_service"],
            "company_entity": intake["company_entity"],
            "regions": regions,
            "target_platforms": target_platforms,
            "delivery_cycle_days": intake["delivery_cycle_days"],
            "exposure_threshold": intake["exposure_threshold"],
            "mention_threshold": intake["mention_threshold"],
            "status": "待发布",
        },
        "brand_facts": [
            {
                "fact_id": str(item.get("fact_id") or ""),
                "project_id": project_id,
                "fact_type": str(item.get("fact_type") or "品牌事实"),
                "statement": str(item.get("statement") or ""),
                "source": str(item.get("source") or "项目快照"),
                "priority": int(item.get("priority") or 1),
                "status": str(item.get("status") or "启用"),
                "created_at": str(item.get("created_at") or now_text()),
            }
            for item in snapshot.get("brand_facts", [])
            if item.get("statement")
        ],
        "keywords": [
            {
                "keyword_id": str(item.get("keyword_id") or ""),
                "project_id": project_id,
                "keyword": str(item.get("keyword") or ""),
                "region": str(item.get("region") or ""),
                "keyword_type": str(item.get("keyword_type") or "核心词"),
                "search_intent": str(item.get("search_intent") or "通用型"),
                "priority": int(item.get("priority") or 1),
                "target_platforms": item.get("target_platforms_json") if isinstance(item.get("target_platforms_json"), list) else _json_load_list(item.get("target_platforms_json")),
                "status": str(item.get("status") or "待生成"),
                "created_at": str(item.get("created_at") or now_text()),
            }
            for item in [keywords[str(item["keyword_id"])] for item in queue.get("items", []) if str(item.get("keyword_id")) in keywords]
        ],
        "article_tasks": article_tasks,
        "detection_tasks": [],
    }
    # Preserve keyword order while removing duplicates from the bootstrap bundle.
    bootstrap_payload["keywords"] = list({str(item["keyword_id"]): item for item in bootstrap_payload["keywords"]}.values())

    def report_progress(event: Dict[str, Any]) -> None:
        review = event.get("review") if isinstance(event.get("review"), dict) else {}
        try:
            quality_score = float(review.get("score") or review.get("local_score") or 0)
        except (TypeError, ValueError):
            quality_score = 0.0
        if 0 < quality_score <= 1:
            quality_score *= 100
        quality_status = ""
        if review:
            quality_status = "通过" if review.get("pass") and quality_score >= 60 else "需复查"
        store.update_article_queue_progress(
            queue_id,
            str(event.get("article_task_id") or ""),
            status=str(event.get("status") or "生成中"),
            title=str(event.get("title") or ""),
            quality_status=quality_status,
            quality_score=quality_score,
        )

    try:
        output = run_local_campaign({
            **payload,
            "db_path": str(store.db_path),
            "project_id": project_id,
            "input_mode": "queue",
            "generation_provider_id": str(payload.get("generation_provider_id") or queue.get("generation_provider_id") or selection.get("generation_provider_id") or "").strip(),
            "bootstrap_payload": bootstrap_payload,
            "template_only": bool(payload.get("template_only", True)),
            "draft_mode": str(payload.get("draft_mode") or "template"),
            "channels_per_keyword": None,
            "max_article_tasks": len(article_tasks),
            "output_dir": str(payload.get("output_dir") or (WORKSPACE_ROOT / "output" / "queue_runs" / queue_id)),
            "_progress_callback": report_progress,
        })
        queue = store.finalize_article_queue(queue_id)
        store.log_job_run(
            job_name="run-article-queue",
            project_id=project_id,
            status="success",
            started_at=started_at,
            input_payload={"queue_id": queue_id, "article_total": queue.get("article_total")},
            output_payload={"status": queue.get("status"), "completed_count": queue.get("completed_count")},
        )
        return {"ok": True, "db_path": str(store.db_path), "queue": queue, "run": output}
    except Exception as error:
        queue = store.finalize_article_queue(queue_id, error_message=str(error))
        store.record_task_error(
            job_name="run-article-queue",
            project_id=project_id,
            entity_type="article_queue",
            entity_id=queue_id,
            error=error,
            error_code="queue_generation_failed",
            retryable=True,
            next_action="检查模板、媒介账号价格与文章生成接口后重试。",
            context={"queue_id": queue_id},
        )
        raise


def start_article_queue(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Start generation without holding the HTTP request open on a remote model call."""
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    queue_id = _require_text(payload.get("queue_id"), "queue_id")
    queue = store.get_article_queue(queue_id)
    if str(queue.get("status") or "") == "运行中":
        raise RuntimeError("队列正在运行，请稍后刷新查看结果。")
    store.mark_article_queue_running(queue_id)
    worker_payload = dict(payload)
    threading.Thread(
        target=run_article_queue,
        args=(worker_payload,),
        name=f"geo-queue-{queue_id}",
        daemon=True,
    ).start()
    return {
        "ok": True,
        "db_path": str(store.db_path),
        "queue": store.get_article_queue(queue_id),
        "run": {"async": True, "message": "队列已启动，生成结果将在后台写回。"},
    }


def get_content_workspace(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    workspace = store.build_content_workspace(
        project_id=str(payload.get("project_id") or "").strip(),
        company_id=str(payload.get("company_id") or "").strip(),
    )
    project_id = str(workspace.get("project", {}).get("project_id") or payload.get("project_id") or "").strip()
    if project_id:
        workspace["publish_confirmation"] = store.get_publish_confirmation(project_id=project_id).get("confirmation", {})
        workspace["publish_gates"] = store.build_publish_gates(project_id=project_id)
    return {"ok": True, "db_path": str(store.db_path), "workspace": workspace}


def confirm_project_publish(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    project_id = _require_text(payload.get("project_id"), "project_id")
    article_task_ids = payload.get("article_task_ids")
    if not isinstance(article_task_ids, list):
        article_task_ids = None
    return {
        "ok": True,
        **store.confirm_project_publish(
            project_id=project_id,
            article_task_ids=article_task_ids,
            confirmed_by=str(payload.get("confirmed_by") or "").strip(),
            notes=str(payload.get("notes") or "").strip(),
        ),
    }


def get_delivery_workspace(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    workspace = store.build_delivery_workspace(
        project_id=str(payload.get("project_id") or "").strip(),
        company_id=str(payload.get("company_id") or "").strip(),
    )
    project_id = str(workspace.get("project", {}).get("project_id") or payload.get("project_id") or "").strip()
    if project_id:
        workspace["delivery_gate"] = build_delivery_gate(
            {
                "db_path": str(store.db_path),
                "project_id": project_id,
            }
        )["gate"]
    return {"ok": True, "db_path": str(store.db_path), "workspace": workspace}


def _delivery_gate_check(key: str, label: str, ok: bool, message: str, severity: str = "blocker") -> Dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "ok": bool(ok),
        "severity": severity,
        "message": message,
    }


def _link_status_counts(rows: List[Dict[str, Any]]) -> Dict[str, int]:
    healthy = 0
    broken = 0
    pending = 0
    for item in rows:
        text = str(item.get("link_status") or item.get("status") or "").strip()
        if re.search(r"失败|异常|404|失效|断链|不可访问|failed|error", text, re.IGNORECASE):
            broken += 1
        elif re.search(r"可访问|正常|已发布|已收录|收录成功|live|ok|success|published|indexed", text, re.IGNORECASE):
            healthy += 1
        else:
            pending += 1
    return {"healthy": healthy, "broken": broken, "pending": pending, "total": len(rows)}


def build_delivery_gate(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore
    from .workflow_policy import evaluate_delivery_gate

    db_path = _resolve_optional_db_path(payload.get("db_path"))
    store = GeoMvpStore(db_path)
    project_id = _require_text(payload.get("project_id"), "project_id")
    workspace = store.build_delivery_workspace(project_id=project_id)
    snapshot = store.build_project_snapshot(project_id)
    system_status = build_system_status_payload({"db_path": str(store.db_path)})
    exposure_sessions = workspace.get("exposure_sessions", []) or []
    link_checks = workspace.get("link_checks", []) or []
    detection_results = workspace.get("detection_results", []) or []
    scorecard = workspace.get("scorecard", {}) or {}
    rollup = snapshot.get("rollup", {}) or {}
    project = snapshot.get("project", {}) or {}
    publish_tasks = snapshot.get("publish_tasks", []) or []
    real_publication_modes = {"bridge", "webhook"}
    published_tasks = [item for item in publish_tasks if str(item.get("status") or "").strip() == "已发布"]
    real_publish_count = len(
        [item for item in published_tasks if str(item.get("publication_mode") or "").strip().lower() in real_publication_modes]
    )
    valid_detection_rows = [
        item
        for item in detection_results
        if str(item.get("judgement") or "").strip() != "检测异常"
        and bool(item.get("is_valid", True))
    ]
    real_valid_detection_count = len(
        [item for item in valid_detection_rows if str(item.get("evidence_mode") or "").strip().lower() == "real"]
    )
    open_errors = store.list_task_errors(project_id=project_id, status="open", limit=20)
    link_counts = _link_status_counts(link_checks)
    valid_detection_count = len(valid_detection_rows)
    baseline_ok = bool(exposure_sessions)
    link_ok = bool(link_counts["total"] > 0 and link_counts["broken"] == 0)
    stealth = system_status.get("stealth_environment", {}) or {}
    stealth_ok = bool(stealth.get("ok"))
    detection_ok = valid_detection_count > 0
    errors_ok = not open_errors
    checks = [
        _delivery_gate_check(
            "baseline",
            "投放前基线",
            baseline_ok,
            "已建立投放前基线。" if baseline_ok else "缺少投放前基线，不能证明 Before vs After。",
        ),
        _delivery_gate_check(
            "link_health",
            "链接存活率巡检",
            link_ok,
            f"链接巡检 {link_counts['healthy']}/{link_counts['total']} 存活，{link_counts['broken']} 异常，{link_counts['pending']} 待确认。"
            if link_counts["total"]
            else "缺少发布链接或独立链接巡检证据。",
        ),
        _delivery_gate_check(
            "stealth_environment",
            "无痕采集环境",
            stealth_ok,
            stealth.get("message") or ("无痕采集环境已验证。" if stealth_ok else "无痕采集环境未验证。"),
        ),
        _delivery_gate_check(
            "detection_results",
            "GEO 检测结果",
            detection_ok,
            f"已有 {valid_detection_count} 条有效检测结果。" if detection_ok else "缺少有效 GEO 检测结果。",
        ),
        _delivery_gate_check(
            "open_errors",
            "未处理生产错误",
            errors_ok,
            "没有未处理生产错误。" if errors_ok else f"仍有 {len(open_errors)} 条未处理生产错误。",
        ),
    ]
    warnings = []
    if float(scorecard.get("average_exposure") or 0) < 0.5:
        warnings.append("平均曝光低于 50%，建议复核是否应交付或继续复投。")
    if float(scorecard.get("average_mention") or 0) < 0.5:
        warnings.append("平均提及低于 50%，建议复核品牌命中和媒介质量。")
    blockers = [item for item in checks if not item["ok"] and item["severity"] == "blocker"]
    policy_gate = evaluate_delivery_gate(
        {
            "branch_key": project.get("last_branch_key"),
            "total_keywords": int(rollup.get("total_keywords") or 0),
            "met_keywords": int(rollup.get("met_keywords") or 0),
            "pending_publish_count": int(rollup.get("pending_publish_count") or 0),
            "publishing_count": len([item for item in publish_tasks if str(item.get("status") or "").strip() == "发布中"]),
            "publish_failed_count": int(rollup.get("publish_failed_count") or 0),
            "published_count": len(published_tasks),
            "real_publish_count": real_publish_count,
            "valid_detection_count": valid_detection_count,
            "real_valid_detection_count": real_valid_detection_count,
            "upstream_checks": checks,
        }
    )
    gate = {
        "project_id": project_id,
        "ready": bool(policy_gate["ready"]),
        "generated_at": now_text(),
        "checks": policy_gate["checks"],
        "blockers": policy_gate["blockers"],
        "warnings": warnings,
        "summary": "交付门禁通过。"
        if policy_gate["ready"]
        else "交付门禁未通过：" + "、".join(item["label"] for item in policy_gate["blockers"]),
        "metrics": {
            "baseline_sessions": len(exposure_sessions),
            "link_total": link_counts["total"],
            "link_healthy": link_counts["healthy"],
            "link_broken": link_counts["broken"],
            "valid_detection_results": valid_detection_count,
            "real_valid_detection_results": real_valid_detection_count,
            "published_count": len(published_tasks),
            "real_publish_count": real_publish_count,
            "open_errors": len(open_errors),
            "average_exposure": float(scorecard.get("average_exposure") or 0),
            "average_mention": float(scorecard.get("average_mention") or 0),
        },
    }
    return {"ok": True, "db_path": str(store.db_path), "gate": gate}


def save_company_profile(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    result = store.save_company_profile(payload)
    result["ok"] = True
    result["db_path"] = str(store.db_path)
    return result


def create_company_touchpoint(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    result = store.create_company_touchpoint(payload)
    result["ok"] = True
    result["db_path"] = str(store.db_path)
    return result


def create_company_schedule_item(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    result = store.create_company_schedule_item(payload)
    result["ok"] = True
    result["db_path"] = str(store.db_path)
    return result


def accept_suggested_schedule_items(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    result = store.accept_suggested_schedule_items(payload)
    result["ok"] = True
    result["db_path"] = str(store.db_path)
    return result


def update_company_schedule_item_status(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    result = store.update_company_schedule_item_status(payload)
    result["ok"] = True
    result["db_path"] = str(store.db_path)
    return result


def create_article_quality_check(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    result = store.create_article_quality_check(payload)
    result["ok"] = True
    result["db_path"] = str(store.db_path)
    return result


def create_publish_receipt(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    result = store.create_publish_receipt(payload)
    result["ok"] = True
    result["db_path"] = str(store.db_path)
    return result


def run_link_health_check(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    timeout_seconds = float(payload.get("timeout_seconds") or 5)

    def probe(url: str) -> Dict[str, Any]:
        return _probe_publish_url(url, timeout_seconds=timeout_seconds)

    result = store.run_link_health_check(payload, probe)
    result["ok"] = True
    result["db_path"] = str(store.db_path)
    return result


def _ensure_directory(value: Any, default_path: Path) -> Path:
    text = str(value or "").strip()
    if not text:
        return default_path.resolve()
    return Path(text).resolve()


def _schedule_action_key(item: Dict[str, Any]) -> str:
    item_type = str(item.get("item_type") or "").strip()
    title = str(item.get("title") or "").strip()
    text = f"{item_type} {title}"
    if re.search(r"周检|链接存活|存活率", text):
        return "link_check"
    if re.search(r"月检|客户反馈|交付报告|报告", text):
        return "report"
    if re.search(r"低曝光处理|复盘|复投|补发|失败处理", text):
        return "regen"
    if re.search(r"下次检测|检测", text):
        return "detect"
    return "open"


def _forced_schedule_failure(payload: Dict[str, Any], action_key: str) -> str:
    forced = payload.get("force_fail_action")
    if isinstance(forced, str):
        forced_actions = {item.strip() for item in forced.split(",") if item.strip()}
    elif isinstance(forced, list):
        forced_actions = {str(item).strip() for item in forced if str(item).strip()}
    else:
        forced_actions = set()
    if action_key in forced_actions or "*" in forced_actions:
        return f"模拟到期计划失败：{action_key}"
    return ""


def run_due_schedule_items(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    db_path = _resolve_optional_db_path(payload.get("db_path"))
    store = GeoMvpStore(db_path)
    limit = int(payload.get("limit") or 12)
    dry_run = bool(payload.get("dry_run", False))
    project_id = str(payload.get("project_id") or "").strip()
    due_payload = store.list_due_schedule_items(limit=limit, project_id=project_id)
    items = due_payload.get("schedule_items", [])
    results: List[Dict[str, Any]] = []
    executed_count = 0
    completed_count = 0
    skipped_count = 0

    for item in items:
        item_project_id = str(item.get("project_id") or project_id or "").strip()
        action_key = _schedule_action_key(item)
        row: Dict[str, Any] = {
            "schedule_id": item.get("schedule_id"),
            "project_id": item_project_id,
            "item_type": item.get("item_type"),
            "title": item.get("title"),
            "action_key": action_key,
            "status": "dry_run" if dry_run else "pending",
        }
        if dry_run:
            results.append(row)
            continue
        try:
            forced_failure = _forced_schedule_failure(payload, action_key)
            if forced_failure:
                raise RuntimeError(forced_failure)
            snapshot = store.build_project_snapshot(item_project_id)
            default_output_dir = _ensure_directory(
                snapshot.get("project", {}).get("output_dir"),
                Path(store.db_path).parent / "scheduler_runs",
            )
            action_payload = {
                "db_path": str(store.db_path),
                "project_id": item_project_id,
                "output_dir": str(_ensure_directory(payload.get("output_dir"), default_output_dir)),
            }
            if action_key == "detect":
                output = run_detection_cycle({
                    **action_payload,
                    "force": bool(payload.get("force", True)),
                    "limit": payload.get("detection_limit") or payload.get("per_project_limit") or 20,
                })
            elif action_key == "link_check":
                output = run_link_health_check({
                    **action_payload,
                    "timeout_seconds": payload.get("timeout_seconds") or 5,
                    "limit": payload.get("link_limit") or 80,
                })
            elif action_key == "report":
                output = build_delivery_report({
                    **action_payload,
                    "report_mode": payload.get("report_mode") or "delivery",
                })
            elif action_key == "regen":
                output = prepare_regeneration_bootstrap({
                    **action_payload,
                    "max_retry_rounds": payload.get("max_retry_rounds") or 2,
                    "channels_per_keyword": payload.get("channels_per_keyword") or 1,
                })
            else:
                skipped_count += 1
                row["status"] = "skipped"
                row["message"] = "计划类型未绑定自动动作。"
                results.append(row)
                continue
            executed_count += 1
            completion = store.update_company_schedule_item_status({
                "project_id": item_project_id,
                "schedule_id": item.get("schedule_id"),
                "status": "已完成",
                "notes": f"系统已执行到期计划：{action_key}",
            })
            completed_count += 1
            row["status"] = "success"
            row["output_summary"] = {
                key: output.get(key)
                for key in (
                    "detected_count",
                    "checked_count",
                    "healthy_count",
                    "broken_count",
                    "report_markdown_path",
                    "retry_round",
                    "stage",
                )
                if key in output
            }
            row["completion"] = completion.get("schedule_item", {})
        except Exception as error:  # noqa: BLE001
            failure_note = (
                "结构化错误回流："
                f"动作={action_key}；"
                f"类型={error.__class__.__name__}；"
                f"原因={str(error)}"
            )
            try:
                failure_update = store.update_company_schedule_item_status({
                    "project_id": item_project_id,
                    "schedule_id": item.get("schedule_id"),
                    "status": "执行失败",
                    "notes": failure_note,
                })
                row["failure_record"] = failure_update.get("schedule_item", {})
            except Exception as update_error:  # noqa: BLE001
                row["failure_record_error"] = str(update_error)
            row["status"] = "failed"
            row["message"] = str(error)
        results.append(row)

    return {
        "ok": True,
        "db_path": str(store.db_path),
        "dry_run": dry_run,
        "due_count": len(items),
        "executed_count": executed_count,
        "completed_count": completed_count,
        "skipped_count": skipped_count,
        "failed_count": len([item for item in results if item.get("status") == "failed"]),
        "results": results,
    }


def build_runtime_guide_payload() -> Dict[str, Any]:
    repo = str(WORKSPACE_ROOT)
    return {
        "ok": True,
        "workspace_root": repo,
        "recommended_flow": [
            {
                "name": "启动本地运行环境",
                "command": f"{repo}\\ops\\geo_local_runtime.cmd -Action start -ImportWorkflow -ListAfterImport",
            },
            {
                "name": "启动本地 API",
                "command": f"{repo}\\ops\\geo_local_api.cmd -Action start",
            },
            {
                "name": "打开本地工作台",
                "command": "http://127.0.0.1:8789/app",
            },
            {
                "name": "打开 n8n 推荐工作流",
                "command": f"{repo}\\n8n\\geo_local_step_orchestrator_v8.workflow.json",
            },
        ],
        "view_outputs": [
            "在本地工作台选择 SQLite 数据库，然后选择项目。",
            "文章内容在“文章”视图里查看，发布结果在“发文”视图里查看。",
            "飞书只作为同步镜像，真实数据仍以本地 SQLite 为准。",
        ],
        "important_paths": {
            "default_db": f"{repo}\\output\\geo_mvp.sqlite",
            "n8n_workflow": f"{repo}\\n8n\\geo_local_step_orchestrator_v8.workflow.json",
            "sample_runtime": f"{repo}\\n8n\\geo_local_step_orchestrator_v8.sample-runtime.json",
            "ui": "http://127.0.0.1:8789/app",
        },
    }


def bootstrap_project(payload: Dict[str, Any]) -> Dict[str, Any]:
    output_dir = _resolve_runtime_output_dir(payload)
    intake = _load_intake_payload(payload)
    if bool(payload.get("disable_keyword_expansion", False)):
        intake.expand_keyword_variants = False
    bundle = bootstrap_from_intake(intake)
    artifact_payload = {
        "generated_at": now_text(),
        "input": intake.to_dict(),
        "bootstrap": bundle.to_dict(),
    }
    artifact_path = _write_stage_payload(output_dir, "01_bootstrap_project.json", artifact_payload)
    return {
        "ok": True,
        "stage": "bootstrap-project",
        "output_dir": str(output_dir),
        "bootstrap_path": str(artifact_path),
        "project": bundle.project.to_dict(),
        "bootstrap": bundle.to_dict(),
        "summary": _bootstrap_summary(bundle),
    }


def build_brand_facts(payload: Dict[str, Any]) -> Dict[str, Any]:
    output_dir = _resolve_runtime_output_dir(payload)
    bundle = _load_bootstrap_bundle(payload)
    brand_facts = [item.to_dict() for item in bundle.brand_facts]
    artifact_payload = {
        "generated_at": now_text(),
        "project": bundle.project.to_dict(),
        "brand_facts": brand_facts,
    }
    artifact_path = _write_stage_payload(output_dir, "02_brand_facts.json", artifact_payload)
    return {
        "ok": True,
        "stage": "build-brand-facts",
        "output_dir": str(output_dir),
        "brand_facts_path": str(artifact_path),
        "project": bundle.project.to_dict(),
        "brand_facts": brand_facts,
        "summary": {
            "project_id": bundle.project.project_id,
            "brand_fact_count": len(brand_facts),
            "brand_name": bundle.project.brand_name,
        },
    }


def generate_keywords(payload: Dict[str, Any]) -> Dict[str, Any]:
    output_dir = _resolve_runtime_output_dir(payload)
    bundle = _load_bootstrap_bundle(payload)
    keywords = [item.to_dict() for item in bundle.keywords]
    artifact_payload = {
        "generated_at": now_text(),
        "project": bundle.project.to_dict(),
        "keywords": keywords,
    }
    artifact_path = _write_stage_payload(output_dir, "03_keywords.json", artifact_payload)
    return {
        "ok": True,
        "stage": "generate-keywords",
        "output_dir": str(output_dir),
        "keywords_path": str(artifact_path),
        "project": bundle.project.to_dict(),
        "keywords": keywords,
        "summary": {
            "project_id": bundle.project.project_id,
            "keyword_count": len(keywords),
            "top_keywords": [item["keyword"] for item in keywords[:5]],
        },
    }


def build_article_tasks(payload: Dict[str, Any]) -> Dict[str, Any]:
    output_dir = _resolve_runtime_output_dir(payload)
    bundle = _load_bootstrap_bundle(payload)
    article_tasks = [item.to_dict() for item in bundle.article_tasks]
    detection_tasks = [item.to_dict() for item in bundle.detection_tasks]
    artifact_payload = {
        "generated_at": now_text(),
        "project": bundle.project.to_dict(),
        "article_tasks": article_tasks,
        "detection_tasks": detection_tasks,
    }
    artifact_path = _write_stage_payload(output_dir, "04_article_tasks.json", artifact_payload)
    return {
        "ok": True,
        "stage": "build-article-tasks",
        "output_dir": str(output_dir),
        "article_tasks_path": str(artifact_path),
        "project": bundle.project.to_dict(),
        "article_tasks": article_tasks,
        "detection_tasks": detection_tasks,
        "summary": {
            "project_id": bundle.project.project_id,
            "article_task_count": len(article_tasks),
            "detection_task_count": len(detection_tasks),
        },
    }


def run_local_campaign(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    started_at = now_text()
    input_mode = str(payload.get("input_mode", "local_json")).strip() or "local_json"
    max_article_tasks = payload.get("max_article_tasks")
    channels_per_keyword_value = payload.get("channels_per_keyword")
    channels_per_keyword = None if channels_per_keyword_value in (None, "") else int(channels_per_keyword_value)
    max_rewrite_rounds = int(payload.get("max_rewrite_rounds", 1) or 1)
    skip_ollama = bool(payload.get("template_only", payload.get("skip_ollama", False)))
    disable_keyword_expansion = bool(payload.get("disable_keyword_expansion", False))
    fail_on_ollama_error = bool(payload.get("fail_on_ollama_error", False))
    skip_db = bool(payload.get("skip_db", False))
    draft_mode = str(payload.get("draft_mode") or "").strip().lower() or None
    output_dir = _resolve_runtime_output_dir(payload)
    store = GeoMvpStore(payload.get("db_path")) if (not skip_db or (not skip_ollama and draft_mode not in {"template", "template-only"})) else None
    writer_provider = None
    review_provider = None
    if not skip_ollama and draft_mode not in {"template", "template-only"}:
        requested_provider_id = str(
            payload.get("generation_provider_id") or payload.get("provider_id") or ""
        ).strip()
        writer_provider = store.resolve_ai_provider(requested_provider_id, "文章生成") if store else {}
        review_provider = store.resolve_ai_provider("", "文章审稿") if store else {}
        if not writer_provider:
            raise RuntimeError("未配置可用的线上文章生成 API，请先到系统面板启用并测试一个线上模型接口。")

    bundle = None
    if str(payload.get("bootstrap_path") or "").strip() or isinstance(payload.get("bootstrap_payload"), dict):
        bundle = _load_bootstrap_bundle(payload)
        intake = _hydrate_intake_strategy(bundle.intake)
        bundle.intake = intake
        input_mode = "bootstrap_bundle"
    else:
        intake = _load_intake_payload(payload)

    if disable_keyword_expansion:
        intake.expand_keyword_variants = False

    campaign = build_local_campaign_package(
        intake=intake,
        bundle=bundle,
        ollama_settings=OllamaSettings.from_env(),
        use_ollama=not skip_ollama,
        max_article_tasks=max_article_tasks,
        channels_per_keyword=channels_per_keyword,
        fail_on_ollama_error=fail_on_ollama_error,
        max_rewrite_rounds=max_rewrite_rounds,
        draft_mode=draft_mode,
        writer_provider=writer_provider,
        review_provider=review_provider or writer_provider,
        progress_callback=payload.get("_progress_callback") if callable(payload.get("_progress_callback")) else None,
    )
    written_files = write_local_campaign_package(output_dir, campaign)
    result = {
        "output_dir": str(output_dir),
        "written_files": written_files,
        "summary": campaign["delivery_packet"],
        "runtime": campaign["runtime"],
    }
    if not skip_db:
        storage_result = store.persist_campaign_package(campaign, output_dir=output_dir)
        result["storage"] = storage_result
        result["job_run"] = store.log_job_run(
            job_name="run-local-campaign",
            project_id=storage_result["project_id"],
            status="success",
            started_at=started_at,
            input_payload={
                "input_mode": input_mode,
                "intake_path": payload.get("intake_path"),
                "feishu_record_id": payload.get("feishu_record_id"),
                "bootstrap_path": payload.get("bootstrap_path"),
                "output_dir": str(output_dir),
                "skip_ollama": skip_ollama,
                "draft_mode": draft_mode,
                "generation_provider_id": str(payload.get("generation_provider_id") or payload.get("provider_id") or "").strip(),
                "max_article_tasks": max_article_tasks,
                "channels_per_keyword": channels_per_keyword,
                "max_rewrite_rounds": max_rewrite_rounds,
            },
            output_payload=storage_result,
        )
    return result


def run_project_campaign(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Run the local campaign against an existing project without creating a duplicate project.

    The desktop workbench already has a persisted company/project record after intake. The
    legacy campaign endpoint is intake-oriented, so this adapter reconstructs the minimal
    bootstrap bundle from the current snapshot and hands it to the same campaign engine.
    """
    from .models import DEFAULT_CHECKPOINTS
    from .storage import GeoMvpStore

    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    project_id = _require_text(payload.get("project_id"), "project_id")
    snapshot = store.build_project_snapshot(project_id)
    settings_snapshot = store.build_settings().get("settings", {})
    project = dict(snapshot.get("project") or {})
    company = dict(snapshot.get("company") or {})

    def json_list(value: Any) -> List[Any]:
        if isinstance(value, list):
            return value
        return _json_loads(value, []) if value else []

    intake = {
        "customer_name": project.get("customer_name") or company.get("company_name") or "",
        "project_name": project.get("project_name") or f"{project.get('brand_name') or company.get('brand_name') or 'GEO'} 项目",
        "brand_name": project.get("brand_name") or company.get("brand_name") or "",
        "product_or_service": project.get("product_or_service") or company.get("product_name") or "",
        "company_entity": project.get("company_entity") or company.get("company_name") or "",
        "intake_id": project.get("intake_id") or project_id,
        "source_record_id": project.get("source_record_id") or "",
        "website": project.get("website") or company.get("website") or "",
        "contact_name": project.get("contact_name") or company.get("contact_name") or "",
        "contact_phone": project.get("contact_phone") or company.get("contact_phone") or "",
        "regions": json_list(project.get("regions_json")),
        "core_keywords": [str(item.get("keyword") or "").strip() for item in snapshot.get("keywords", []) if item.get("keyword")],
        "expand_keyword_variants": False,
        "banned_terms": [],
        "competitor_terms": [],
        "target_platforms": json_list(project.get("target_platforms_json")),
        "delivery_cycle_days": int(project.get("delivery_cycle_days") or 30),
        "exposure_threshold": float(project.get("exposure_threshold") or 0.6),
        "mention_threshold": float(project.get("mention_threshold") or 0.5),
        "notes": project.get("notes") or "",
        "brand_facts": [str(item.get("statement") or "").strip() for item in snapshot.get("brand_facts", []) if item.get("statement")],
        "content_plan": {},
        "optimization_directions": [],
        "structured_brand_facts": [dict(item) for item in snapshot.get("brand_facts", [])],
        "competitor_profiles": [],
        "selected_media_platforms": json_list(project.get("target_platforms_json")),
        "template_overrides": settings_snapshot.get("article_templates", []),
        "strategy_snapshot_id": "",
        "regeneration_context": {},
    }
    keyword_rows = [dict(item) for item in snapshot.get("keywords", []) if item.get("keyword")]
    selected_template_hint = str(
        payload.get("template_id") or payload.get("template_name") or ""
    ).strip()
    article_rows = [dict(item) for item in snapshot.get("article_tasks", []) if item.get("keyword") or item.get("keyword_id")]
    if not article_rows:
        article_rows = [
            {
                "article_task_id": f"article_{project_id}_{index:03d}",
                "project_id": project_id,
                "keyword_id": item.get("keyword_id") or "",
                "keyword": item.get("keyword") or "",
                "template_hint": selected_template_hint,
                "planned_channel_count": 1,
                "status": "待生成",
            }
            for index, item in enumerate(keyword_rows, start=1)
        ]
    detection_rows = [dict(item) for item in snapshot.get("detection_tasks", []) if item.get("keyword") or item.get("keyword_id")]
    if not detection_rows:
        detection_rows = [
            {
                "detection_task_id": f"detect_{project_id}_{index:03d}_{checkpoint}",
                "project_id": project_id,
                "keyword_id": item.get("keyword_id") or "",
                "keyword": item.get("keyword") or "",
                "platform": platform,
                "checkpoint": checkpoint,
                "offset_days": offset,
                "status": "待检测",
            }
            for item in keyword_rows
            for platform in (json_list(item.get("target_platforms_json")) or intake["target_platforms"])
            for checkpoint, offset in DEFAULT_CHECKPOINTS
            for index in [keyword_rows.index(item) + 1]
        ]
    bootstrap = {
        "intake": intake,
        "project": {
            "project_id": project_id,
            "project_name": project.get("project_name") or f"{intake['brand_name']} GEO 项目",
            "customer_name": intake["customer_name"],
            "brand_name": intake["brand_name"],
            "product_or_service": intake["product_or_service"],
            "company_entity": intake["company_entity"],
            "regions": intake["regions"],
            "target_platforms": intake["target_platforms"],
            "delivery_cycle_days": intake["delivery_cycle_days"],
            "exposure_threshold": intake["exposure_threshold"],
            "mention_threshold": intake["mention_threshold"],
            "status": project.get("status") or "待发布",
        },
        "brand_facts": [
            {
                "fact_id": str(item.get("fact_id") or f"fact_{index}"),
                "project_id": project_id,
                "fact_type": item.get("fact_type") or "品牌事实",
                "statement": item.get("statement") or "",
                "source": item.get("source") or "公司档案",
                "priority": int(item.get("priority") or index),
                "status": item.get("status") or "启用",
            }
            for index, item in enumerate(snapshot.get("brand_facts", []), start=1)
            if item.get("statement")
        ],
        "keywords": [
            {
                "keyword_id": str(item.get("keyword_id") or f"kw_{index}"),
                "project_id": project_id,
                "keyword": item.get("keyword") or "",
                "region": item.get("region") or "",
                "keyword_type": item.get("keyword_type") or "核心词",
                "search_intent": item.get("search_intent") or "通用型",
                "priority": int(item.get("priority") or index),
                "target_platforms": json_list(item.get("target_platforms_json")) or intake["target_platforms"],
                "status": item.get("status") or "待生成",
            }
            for index, item in enumerate(snapshot.get("keywords", []), start=1)
            if item.get("keyword")
        ],
        "article_tasks": [
            {
                "article_task_id": str(item.get("article_task_id") or f"article_{index}"),
                "project_id": project_id,
                "keyword_id": item.get("keyword_id") or "",
                "keyword": item.get("keyword") or "",
                "template_hint": selected_template_hint or item.get("template_name") or "",
                "planned_channel_count": int(item.get("planned_channel_count") or 1),
                "status": item.get("status") or "待生成",
            }
            for index, item in enumerate(article_rows, start=1)
            if item.get("keyword") or item.get("keyword_id")
        ],
        "detection_tasks": [
            {
                "detection_task_id": str(item.get("detection_task_id") or f"detect_{index}"),
                "project_id": project_id,
                "keyword_id": item.get("keyword_id") or "",
                "keyword": item.get("keyword") or "",
                "platform": item.get("platform") or "",
                "checkpoint": item.get("checkpoint") or "T+1",
                "offset_days": int(item.get("offset_days") or dict(DEFAULT_CHECKPOINTS).get(item.get("checkpoint"), 1)),
                "status": item.get("status") or "待检测",
            }
            for index, item in enumerate(detection_rows, start=1)
            if item.get("keyword") or item.get("keyword_id")
        ],
    }
    run_payload = {
        **payload,
        "bootstrap_payload": bootstrap,
        "input_mode": "bootstrap_bundle",
        "template_only": bool(payload.get("template_only", True)),
        "output_dir": str(payload.get("output_dir") or (WORKSPACE_ROOT / "output" / "desktop_runs" / project_id)),
    }
    return run_local_campaign(run_payload)


def persist_campaign_package(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    started_at = now_text()
    output_dir = _resolve_runtime_output_dir(payload)
    campaign = _load_campaign_package(payload)
    campaign_path_text = str(payload.get("campaign_path") or "").strip()
    store = GeoMvpStore(payload.get("db_path"))
    storage_result = store.persist_campaign_package(campaign, output_dir=output_dir)
    result = {
        "ok": True,
        "stage": "persist-campaign-package",
        "output_dir": str(output_dir),
        "campaign_path": campaign_path_text,
        "storage": storage_result,
        "job_run": store.log_job_run(
            job_name="persist-campaign-package",
            project_id=storage_result["project_id"],
            status="success",
            started_at=started_at,
            input_payload={
                "campaign_path": campaign_path_text,
                "db_path": str(store.db_path),
                "output_dir": str(output_dir),
            },
            output_payload=storage_result,
        ),
    }
    artifact_path = _write_stage_payload(
        output_dir,
        "06_persist_campaign_package.json",
        {
            "generated_at": now_text(),
            "campaign_path": campaign_path_text,
            "storage": storage_result,
            "job_run": result["job_run"],
        },
    )
    result["persist_path"] = str(artifact_path)
    return result


def run_sync_campaign_package(payload: Dict[str, Any]) -> Dict[str, Any]:
    campaign_path = _resolve_existing_file(payload.get("campaign_path"), "campaign_path")

    dry_run = bool(payload.get("dry_run", False))
    page_size = int(payload.get("page_size", 500) or 500)
    settings = FeishuSettings.from_env()
    if not dry_run:
        _require_feishu_credentials(settings)

    client = FeishuBitableClient(settings)
    campaign_package = _read_json(campaign_path)
    output = sync_campaign_package_to_feishu(
        client=client,
        campaign_package=campaign_package,
        dry_run=dry_run,
        page_size=page_size,
    )
    output["campaign_path"] = str(campaign_path)
    return output


def run_publish_pending_tasks(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    started_at = now_text()
    output_dir = _resolve_runtime_output_dir(payload)
    store = GeoMvpStore(payload.get("db_path"))
    project_id = _require_text(payload.get("project_id"), "project_id")
    output = store.publish_pending_tasks(
        project_id=project_id,
        publish_task_id=str(payload.get("publish_task_id") or "").strip(),
        limit=None if payload.get("limit") in (None, "") else int(payload.get("limit")),
    )
    output["job_run"] = store.log_job_run(
        job_name="publish-pending-tasks",
        project_id=project_id,
        status="success",
        started_at=started_at,
        input_payload={
            "project_id": project_id,
            "publish_task_id": str(payload.get("publish_task_id") or "").strip(),
            "limit": payload.get("limit"),
            "db_path": str(store.db_path),
        },
        output_payload={
            "processed_count": output["processed_count"],
            "blocked_count": output.get("blocked_count", 0),
            "rollups": output["rollups"],
        },
    )
    artifact_path = _write_stage_payload(
        output_dir,
        "09_publish_pending_tasks.json",
        {
            "generated_at": now_text(),
            "project_id": project_id,
            "db_path": str(store.db_path),
            "processed_count": output["processed_count"],
            "processed": output["processed"],
            "blocked_count": output.get("blocked_count", 0),
            "blocked": output.get("blocked", []),
            "rollups": output["rollups"],
            "job_run": output["job_run"],
        },
    )
    output["output_dir"] = str(output_dir)
    output["publish_stage_path"] = str(artifact_path)
    return output


def run_detection_cycle(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    started_at = now_text()
    allow_manual_login = bool(payload.get("allow_manual_login", False))
    manual_login_timeout_seconds = payload.get("manual_login_timeout_seconds")
    if allow_manual_login:
        os.environ["GEO_DETECTION_ALLOW_MANUAL_LOGIN"] = "true"
        os.environ["GEO_EFFECT_PLAYWRIGHT_HEADLESS"] = "false"
    if manual_login_timeout_seconds not in (None, ""):
        os.environ["GEO_DETECTION_MANUAL_LOGIN_TIMEOUT_MS"] = str(int(manual_login_timeout_seconds) * 1000)
    store = GeoMvpStore(payload.get("db_path"))
    project_id = _require_text(payload.get("project_id"), "project_id")
    output = store.run_detection_cycle(
        project_id=project_id,
        detection_task_id=str(payload.get("detection_task_id") or "").strip(),
        checkpoint=str(payload.get("checkpoint", "")).strip(),
        force=bool(payload.get("force", False)),
        limit=None if payload.get("limit") in (None, "") else int(payload.get("limit")),
    )
    output["job_run"] = store.log_job_run(
        job_name="run-detection-cycle",
        project_id=project_id,
        status="success",
        started_at=started_at,
        input_payload={
            "project_id": project_id,
            "detection_task_id": str(payload.get("detection_task_id") or "").strip(),
            "checkpoint": payload.get("checkpoint"),
            "force": bool(payload.get("force", False)),
            "limit": payload.get("limit"),
            "allow_manual_login": allow_manual_login,
            "manual_login_timeout_seconds": manual_login_timeout_seconds,
            "db_path": str(store.db_path),
        },
        output_payload={
            "detected_count": output["detected_count"],
            "generated_republish_tasks": output["generated_republish_tasks"],
            "rollups": output["rollups"],
        },
    )
    return output


def run_sync_project_snapshot(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .services.feishu import sync_project_snapshot_to_feishu
    from .storage import GeoMvpStore

    started_at = now_text()
    settings = FeishuSettings.from_env()
    dry_run = bool(payload.get("dry_run", False))
    page_size = int(payload.get("page_size", 500) or 500)
    sync_scope = str(payload.get("sync_scope") or "full").strip() or "full"
    if not dry_run:
        _require_feishu_credentials(settings)

    store = GeoMvpStore(payload.get("db_path"))
    project_id = _require_text(payload.get("project_id"), "project_id")
    snapshot = store.build_project_snapshot(project_id)
    client = FeishuBitableClient(settings)
    output = sync_project_snapshot_to_feishu(
        client=client,
        snapshot=snapshot,
        dry_run=dry_run,
        page_size=page_size,
        sync_scope=sync_scope,
    )
    output["project_id"] = project_id
    output["db_path"] = str(store.db_path)
    output["job_run"] = store.log_job_run(
        job_name="sync-project-snapshot-to-feishu",
        project_id=project_id,
        status="success",
        started_at=started_at,
        input_payload={
            "project_id": project_id,
            "dry_run": dry_run,
            "page_size": page_size,
            "sync_scope": sync_scope,
            "db_path": str(store.db_path),
        },
        output_payload={
            "field_key_mode": output.get("field_key_mode"),
            "sync_scope": output.get("sync_scope"),
            "tables": list(output.get("results", {}).keys()),
        },
    )
    return output


def build_branch_decision(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    started_at = now_text()
    output_dir = _resolve_runtime_output_dir(payload)
    store = GeoMvpStore(payload.get("db_path"))
    project_id = _require_text(payload.get("project_id"), "project_id")
    max_retry_rounds = max(int(payload.get("max_retry_rounds", 2) or 2), 0)
    current_retry_round = _count_regeneration_rounds(output_dir)
    snapshot = store.build_project_snapshot(project_id)
    rollup = dict(snapshot.get("rollup", {}))
    underperforming_keywords = _collect_underperforming_keywords(snapshot)

    total_keywords = int(rollup.get("total_keywords") or 0)
    met_keywords = int(rollup.get("met_keywords") or 0)
    if total_keywords > 0 and met_keywords >= total_keywords:
        branch_key = "deliver"
        branch_index = 0
        branch_label = "达标交付"
        reason = "全部关键词已达标，进入报表与飞书同步。"
    elif underperforming_keywords and current_retry_round < max_retry_rounds:
        branch_key = "retry"
        branch_index = 1
        branch_label = "继续补发"
        reason = f"仍有 {len(underperforming_keywords)} 个关键词未达标，进入补词补文回环。"
    else:
        branch_key = "manual"
        branch_index = 2
        branch_label = "人工复核"
        if underperforming_keywords:
            reason = f"补发轮次已达上限 {max_retry_rounds}，仍有 {len(underperforming_keywords)} 个关键词未达标。"
        else:
            reason = "当前项目状态不足以自动进入交付或补发，转人工复核。"

    codex_flow_analysis = _build_codex_flow_analysis(
        project_id=project_id,
        branch_key=branch_key,
        branch_label=branch_label,
        reason=reason,
        rollup=rollup,
        underperforming_keywords=underperforming_keywords,
    )
    artifact_payload = {
        "generated_at": now_text(),
        "project_id": project_id,
        "branch_key": branch_key,
        "branch_index": branch_index,
        "branch_label": branch_label,
        "reason": reason,
        "current_retry_round": current_retry_round,
        "max_retry_rounds": max_retry_rounds,
        "rollup": rollup,
        "underperforming_keywords": underperforming_keywords,
        "codex_flow_analysis": codex_flow_analysis,
    }
    artifact_path = _write_stage_payload(
        output_dir,
        f"12_branch_decision_round_{current_retry_round:02d}.json",
        artifact_payload,
    )
    branch_record = store.record_branch_decision(
        project_id=project_id,
        branch_key=branch_key,
        decided_at=artifact_payload["generated_at"],
    )
    job_run = store.log_job_run(
        job_name="build-branch-decision",
        project_id=project_id,
        status="success",
        started_at=started_at,
        input_payload={
            "project_id": project_id,
            "db_path": str(store.db_path),
            "output_dir": str(output_dir),
            "max_retry_rounds": max_retry_rounds,
        },
        output_payload={
            "branch_key": branch_key,
            "branch_index": branch_index,
            "current_retry_round": current_retry_round,
            "underperforming_keyword_count": len(underperforming_keywords),
            "codex_flow_analysis_ok": bool(codex_flow_analysis.get("ok")),
            "codex_flow_analysis_model": codex_flow_analysis.get("model") or "",
        },
    )
    return {
        "ok": True,
        "stage": "build-branch-decision",
        "project_id": project_id,
        "db_path": str(store.db_path),
        "output_dir": str(output_dir),
        "decision_path": str(artifact_path),
        "branch_key": branch_key,
        "branch_index": branch_index,
        "branch_label": branch_label,
        "reason": reason,
        "current_retry_round": current_retry_round,
        "max_retry_rounds": max_retry_rounds,
        "remaining_retry_rounds": max(max_retry_rounds - current_retry_round, 0),
        "can_retry": branch_key == "retry",
        "branch_record": branch_record,
        "rollup": rollup,
        "underperforming_keywords": underperforming_keywords,
        "codex_flow_analysis": codex_flow_analysis,
        "job_run": job_run,
    }


def prepare_regeneration_bootstrap(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    started_at = now_text()
    output_dir = _resolve_runtime_output_dir(payload)
    store = GeoMvpStore(payload.get("db_path"))
    project_id = _require_text(payload.get("project_id"), "project_id")
    snapshot = store.build_project_snapshot(project_id)
    max_retry_rounds = max(int(payload.get("max_retry_rounds", 2) or 2), 0)
    current_retry_round = _count_regeneration_rounds(output_dir)
    next_retry_round = current_retry_round + 1
    if next_retry_round > max_retry_rounds:
        raise RuntimeError(f"补发轮次已超过上限: next={next_retry_round}, max={max_retry_rounds}")

    keyword_limit_value = payload.get("keyword_limit")
    keyword_limit = None if keyword_limit_value in (None, "") else max(int(keyword_limit_value), 1)
    fallback_channels = max(int(payload.get("channels_per_keyword", 1) or 1), 1)
    checkpoint_name = str(payload.get("checkpoint") or "").strip()
    if not checkpoint_name:
        checkpoint_name = str(snapshot.get("rollup", {}).get("latest_detection_batch") or "").strip() or "T+1"
    checkpoint_offsets = {name: offset for name, offset in DEFAULT_CHECKPOINTS}
    offset_days = int(checkpoint_offsets.get(checkpoint_name, 1))

    underperforming_keywords = _collect_underperforming_keywords(snapshot)
    if keyword_limit is not None:
        underperforming_keywords = underperforming_keywords[:keyword_limit]
    if not underperforming_keywords:
        raise RuntimeError("当前项目没有可用于补发的未达标关键词。")

    focus_keyword_texts = [item["keyword"] for item in underperforming_keywords]
    intake = _build_snapshot_intake(snapshot, focus_keywords=focus_keyword_texts)
    content_workspace = store.build_content_workspace(project_id=project_id)
    intake.regeneration_context = _build_regeneration_context(
        snapshot,
        underperforming_keywords=underperforming_keywords,
        quality_checks=content_workspace.get("quality_checks", []),
    )
    intake.notes = (
        f"{intake.notes} | regen_round={next_retry_round:02d} | "
        f"focus_keywords={','.join(focus_keyword_texts)} | "
        f"detection_batches={','.join(intake.regeneration_context.get('detection_batches', {}).values())}"
    ).strip(" |")
    project = _build_snapshot_project(snapshot)
    brand_facts = _build_snapshot_brand_facts(snapshot)

    keyword_records: List[KeywordRecord] = []
    article_tasks: List[ArticleTaskRecord] = []
    detection_tasks: List[DetectionTaskRecord] = []
    project_platforms = project.target_platforms or intake.target_platforms or ["豆包"]

    for index, keyword_row in enumerate(underperforming_keywords, start=1):
        keyword_records.append(
            KeywordRecord(
                keyword_id=keyword_row["keyword_id"],
                project_id=project.project_id,
                keyword=keyword_row["keyword"],
                region=keyword_row["region"],
                keyword_type=keyword_row["keyword_type"],
                search_intent=keyword_row["search_intent"],
                priority=int(keyword_row["priority"]),
                target_platforms=keyword_row["target_platforms"] or project_platforms,
                status="待补发",
                created_at=now_text(),
            )
        )

        latest_article = _latest_article_task_by_keyword(snapshot, keyword_row["keyword_id"])
        template_hint = str(latest_article.get("template_hint") or DEFAULT_TEMPLATE_NAME).strip() or DEFAULT_TEMPLATE_NAME
        planned_channel_count = _planned_channels_for_keyword(
            snapshot,
            keyword_id=keyword_row["keyword_id"],
            fallback=fallback_channels,
        )
        article_tasks.append(
            ArticleTaskRecord(
                article_task_id=f"regen-article-{project.project_id}-{keyword_row['keyword_id']}-{next_retry_round:02d}",
                project_id=project.project_id,
                keyword_id=keyword_row["keyword_id"],
                keyword=keyword_row["keyword"],
                template_hint=template_hint,
                planned_channel_count=planned_channel_count,
                status="待生成",
                created_at=now_text(),
            )
        )

        target_platforms = keyword_row["target_platforms"] or project_platforms
        for platform_index, platform_name in enumerate(target_platforms, start=1):
            detection_tasks.append(
                DetectionTaskRecord(
                    detection_task_id=(
                        f"regen-detection-{project.project_id}-{keyword_row['keyword_id']}-"
                        f"{platform_index:02d}-{checkpoint_name}-{next_retry_round:02d}"
                    ),
                    project_id=project.project_id,
                    keyword_id=keyword_row["keyword_id"],
                    keyword=keyword_row["keyword"],
                    platform=str(platform_name or "").strip(),
                    checkpoint=checkpoint_name,
                    offset_days=offset_days,
                    status="待检测",
                    created_at=now_text(),
                )
            )

    bundle = BootstrapBundle(
        intake=intake,
        project=project,
        brand_facts=brand_facts,
        keywords=keyword_records,
        article_tasks=article_tasks,
        detection_tasks=detection_tasks,
    )
    artifact_payload = {
        "generated_at": now_text(),
        "project_id": project.project_id,
        "retry_round": next_retry_round,
        "checkpoint": checkpoint_name,
        "underperforming_keywords": underperforming_keywords,
        "bootstrap": bundle.to_dict(),
    }
    artifact_path = _write_stage_payload(
        output_dir,
        f"13_regeneration_bootstrap_round_{next_retry_round:02d}.json",
        artifact_payload,
    )
    regeneration_run = store.record_regeneration_run(
        project_id=project_id,
        retry_round=next_retry_round,
        checkpoint=checkpoint_name,
        branch_key="retry",
        keyword_count=len(keyword_records),
        article_task_count=len(article_tasks),
        detection_task_count=len(detection_tasks),
        bootstrap_path=str(artifact_path),
        created_at=artifact_payload["generated_at"],
    )
    job_run = store.log_job_run(
        job_name="prepare-regeneration-bootstrap",
        project_id=project_id,
        status="success",
        started_at=started_at,
        input_payload={
            "project_id": project_id,
            "db_path": str(store.db_path),
            "output_dir": str(output_dir),
            "max_retry_rounds": max_retry_rounds,
            "keyword_limit": keyword_limit,
            "channels_per_keyword": fallback_channels,
            "checkpoint": checkpoint_name,
        },
        output_payload={
            "retry_round": next_retry_round,
            "bootstrap_path": str(artifact_path),
            "keyword_count": len(keyword_records),
            "article_task_count": len(article_tasks),
            "detection_task_count": len(detection_tasks),
        },
    )
    return {
        "ok": True,
        "stage": "prepare-regeneration-bootstrap",
        "project_id": project.project_id,
        "db_path": str(store.db_path),
        "output_dir": str(output_dir),
        "bootstrap_path": str(artifact_path),
        "bootstrap": bundle.to_dict(),
        "retry_round": next_retry_round,
        "checkpoint": checkpoint_name,
        "underperforming_keywords": underperforming_keywords,
        "summary": _bootstrap_summary(bundle),
        "regeneration_run": regeneration_run,
        "job_run": job_run,
    }


def build_delivery_report(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    started_at = now_text()
    output_dir = _resolve_runtime_output_dir(payload)
    store = GeoMvpStore(payload.get("db_path"))
    project_id = _require_text(payload.get("project_id"), "project_id")
    report_mode = str(payload.get("report_mode") or "delivery").strip() or "delivery"
    delivery_gate = build_delivery_gate({"db_path": str(store.db_path), "project_id": project_id})["gate"]
    if report_mode == "delivery" and not delivery_gate.get("ready"):
        raise RuntimeError("交付门禁未通过：" + "、".join(item.get("label", "") for item in delivery_gate.get("blockers", [])))
    report_claim = store.claim_delivery_report(
        project_id=project_id,
        report_mode=report_mode,
        claimed_at=started_at,
    )
    snapshot = store.build_project_snapshot(project_id)
    rollup = dict(snapshot.get("rollup", {}))
    underperforming_keywords = _collect_underperforming_keywords(snapshot)
    report_token = _timestamp_token()
    reports_dir = output_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    report_title = "GEO 交付报告" if report_mode == "delivery" else "GEO 人工复核报告"
    report_conclusion = (
        "项目关键词已全部达标，可进入正式交付。"
        if report_mode == "delivery"
        else "项目仍存在未达标关键词，建议人工复核后决定是否继续补发。"
    )
    keyword_lines = [
        {
            "keyword": item.get("keyword"),
            "exposure_rate": item.get("exposure_rate"),
            "mention_rate": item.get("mention_rate"),
            "target_met": bool(int(item.get("target_met") or 0)),
            "action": item.get("action"),
            "status": item.get("status"),
        }
        for item in snapshot.get("keywords", [])
    ]
    report_payload = {
        "generated_at": now_text(),
        "report_mode": report_mode,
        "report_title": report_title,
        "project": snapshot.get("project", {}),
        "company": snapshot.get("company", {}),
        "rollup": rollup,
        "publish_overview": snapshot.get("publish_overview", {}),
        "data_overview": snapshot.get("data_overview", {}),
        "delivery_record": snapshot.get("delivery_record", {}),
        "delivery_gate": delivery_gate,
        "keywords": keyword_lines,
        "underperforming_keywords": underperforming_keywords,
        "detection_results": snapshot.get("detection_results", []),
    }
    report_json_path = reports_dir / f"{report_mode}_report_{project_id}_{report_token}.json"
    _write_json_file(report_json_path, report_payload)

    project = dict(snapshot.get("project", {}))
    company = dict(snapshot.get("company", {}))
    markdown_lines = [
        f"# {report_title}",
        "",
        "## 项目概览",
        f"- 项目名称：{project.get('project_name', '')}",
        f"- 客户主体：{company.get('company_name', '')}",
        f"- 品牌名称：{project.get('brand_name', '')}",
        f"- 当前状态：{rollup.get('delivery_status', '')}",
        f"- 下一动作：{rollup.get('next_action', '')}",
        "",
        "## 发文与曝光汇总",
        f"- 关键词达标：{rollup.get('met_keywords', 0)} / {rollup.get('total_keywords', 0)}",
        f"- 已发布数：{rollup.get('published_count', 0)}",
        f"- 待发布数：{rollup.get('pending_publish_count', 0)}",
        f"- 发布失败数：{rollup.get('publish_failed_count', 0)}",
        f"- 整体曝光度：{rollup.get('overall_visibility', 0)}",
        f"- 平均曝光分：{rollup.get('average_exposure', 0)}",
        f"- 平均提及分：{rollup.get('average_mention', 0)}",
        f"- 最近检测批次：{rollup.get('latest_detection_batch', '')}",
        f"- 最近检测时间：{rollup.get('latest_detection_at', '')}",
        "",
        "## 结论",
        report_conclusion,
        "",
        "## 生产交付门禁",
        f"- 门禁状态：{'通过' if delivery_gate.get('ready') else '未通过'}",
        f"- 门禁摘要：{delivery_gate.get('summary', '')}",
        f"- 阻断项：{', '.join(item.get('label', '') for item in delivery_gate.get('blockers', [])) or '无'}",
        f"- 警告项：{'; '.join(delivery_gate.get('warnings', [])) or '无'}",
        "",
        "## 关键词表现",
    ]
    for item in keyword_lines:
        markdown_lines.append(
            "- "
            + f"{item['keyword']} | exposure={item['exposure_rate']} | "
            + f"mention={item['mention_rate']} | target_met={item['target_met']} | "
            + f"action={item['action']} | status={item['status']}"
        )
    if underperforming_keywords:
        markdown_lines.extend(
            [
                "",
                "## 未达标关键词",
            ]
        )
        for item in underperforming_keywords:
            markdown_lines.append(
                "- "
                + f"{item['keyword']} | gap_exposure={item['gap_exposure']} | "
                + f"gap_mention={item['gap_mention']} | action={item['action']}"
            )
    markdown_lines.extend(
        [
            "",
            "## 原始快照摘要",
            "```json",
            _json_to_markdown(
                {
                    "rollup": rollup,
                    "publish_overview": snapshot.get("publish_overview", {}),
                    "data_overview": snapshot.get("data_overview", {}),
                }
            ),
            "```",
            "",
        ]
    )
    report_markdown_path = reports_dir / f"{report_mode}_report_{project_id}_{report_token}.md"
    report_markdown_path.write_text("\n".join(markdown_lines), encoding="utf-8", newline="\n")

    report_record = store.record_delivery_report(
        project_id=project_id,
        report_mode=report_mode,
        report_json_path=str(report_json_path),
        report_markdown_path=str(report_markdown_path),
        generated_at=report_payload["generated_at"],
    )
    finalize_result = None
    if report_mode == "delivery":
        finalize_result = store.finalize_delivery(
            project_id=project_id,
            report_json_path=str(report_json_path),
            report_markdown_path=str(report_markdown_path),
            delivered_at=report_payload["generated_at"],
            delivery_result="已交付",
            delivery_gate=delivery_gate,
        )

    artifact_path = _write_stage_payload(
        output_dir,
        f"14_{report_mode}_report_{report_token}.json",
        {
            "generated_at": now_text(),
            "project_id": project_id,
            "report_mode": report_mode,
            "report_json_path": str(report_json_path),
            "report_markdown_path": str(report_markdown_path),
        },
    )
    job_run = store.log_job_run(
        job_name="build-delivery-report",
        project_id=project_id,
        status="success",
        started_at=started_at,
        input_payload={
            "project_id": project_id,
            "report_mode": report_mode,
            "db_path": str(store.db_path),
            "output_dir": str(output_dir),
        },
        output_payload={
            "report_json_path": str(report_json_path),
            "report_markdown_path": str(report_markdown_path),
            "delivery_status": rollup.get("delivery_status"),
        },
    )
    return {
        "ok": True,
        "stage": "build-delivery-report",
        "project_id": project_id,
        "db_path": str(store.db_path),
        "output_dir": str(output_dir),
        "report_mode": report_mode,
        "report_title": report_title,
        "report_json_path": str(report_json_path),
        "report_markdown_path": str(report_markdown_path),
        "report_manifest_path": str(artifact_path),
        "report_record": report_record,
        "report_claim": report_claim,
        "delivery_gate": delivery_gate,
        "finalize_result": finalize_result,
        "rollup": rollup,
        "underperforming_keywords": underperforming_keywords,
        "job_run": job_run,
    }


def _exposure_store(payload: Dict[str, Any]):
    from .services.exposure_checker import ExposureCheckerStore

    return ExposureCheckerStore(_resolve_optional_db_path(payload.get("db_path")))


def list_exposure_sessions(payload: Dict[str, Any]) -> Dict[str, Any]:
    store = _exposure_store(payload)
    result = store.list_sessions(limit=int(payload.get("limit", 50) or 50))
    result["ok"] = True
    return result


def get_exposure_session(payload: Dict[str, Any]) -> Dict[str, Any]:
    store = _exposure_store(payload)
    session_id = _require_text(payload.get("session_id"), "session_id")
    return {
        "ok": True,
        "db_path": str(store.db_path),
        "session": store.get_session(session_id),
    }


def create_exposure_session(payload: Dict[str, Any]) -> Dict[str, Any]:
    store = _exposure_store(payload)
    session = store.create_session(payload)
    return {
        "ok": True,
        "db_path": str(store.db_path),
        "session": session,
    }


def record_exposure_capture(payload: Dict[str, Any]) -> Dict[str, Any]:
    store = _exposure_store(payload)
    result = store.record_capture(payload)
    result["ok"] = True
    result["db_path"] = str(store.db_path)
    return result


def run_exposure_automation(payload: Dict[str, Any]) -> Dict[str, Any]:
    store = _exposure_store(payload)
    result = store.run_automated_collection(payload)
    result["ok"] = True
    result["db_path"] = str(store.db_path)
    return result


def prepare_exposure_platform_session(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .services.detector import DetectionSettings, prepare_browser_session
    from .storage import GeoMvpStore

    platform = str(payload.get("platform") or payload.get("platform_name") or "").strip()
    if not platform:
        raise RuntimeError("缺少平台名。")
    settings = DetectionSettings.from_env()
    result = prepare_browser_session(
        platform_name=platform,
        wait_timeout_ms=int(payload.get("manual_login_timeout_ms") or settings.manual_login_timeout_ms),
        settings=settings,
    )
    platform_id = {
        "豆包": "doubao",
        "千问": "tongyi",
        "通义千问": "tongyi",
        "百度": "wenxin",
        "文心一言": "wenxin",
        "腾讯元宝": "yuanbao",
    }.get(platform, platform.lower())
    store = GeoMvpStore(_resolve_optional_db_path(payload.get("db_path")))
    store.update_detection_login_status(
        platform_id,
        status="logged_in" if result.get("ok") else "failed",
        message=str(result.get("errorMessage") or result.get("responsePayload", {}).get("bodyTextPreview") or ""),
    )
    return {"ok": bool(result.get("ok")), "platform": platform, "session": result}


def generate_exposure_rules(payload: Dict[str, Any]) -> Dict[str, Any]:
    store = _exposure_store(payload)
    session_id = _require_text(payload.get("session_id"), "session_id")
    session = store.get_session(session_id)
    from .services.probe_analysis import build_rule_report

    result = build_rule_report(
        session,
        fetch_limit=max(1, min(int(payload.get("fetch_limit") or 60), 200)),
        output_dir=payload.get("output_dir") or None,
    )
    return {
        "ok": True,
        "db_path": str(store.db_path),
        "session_id": session_id,
        "rules_path": result.get("rules_path", ""),
        "report": result,
    }


def export_exposure_session(payload: Dict[str, Any]) -> Dict[str, Any]:
    store = _exposure_store(payload)
    session_id = _require_text(payload.get("session_id"), "session_id")
    result = store.export_xlsx(session_id, output_dir=payload.get("output_dir") or None)
    result["ok"] = True
    result["db_path"] = str(store.db_path)
    return result


def list_job_runs(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    db_path = _resolve_optional_db_path(payload.get("db_path"))
    store = GeoMvpStore(db_path)
    limit = max(int(payload.get("limit") or 12), 1)
    job_name = str(payload.get("job_name") or "").strip()
    project_id = str(payload.get("project_id") or "").strip()
    conditions: List[str] = []
    params: List[Any] = []
    if job_name:
        conditions.append("job_name = ?")
        params.append(job_name)
    if project_id:
        conditions.append("project_id = ?")
        params.append(project_id)
    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    with store._connect() as connection:  # read-only local API helper
        rows = connection.execute(
            f"""
            SELECT * FROM job_runs
            {where_sql}
            ORDER BY finished_at DESC, started_at DESC, job_run_id DESC
            LIMIT ?
            """,
            (*params, limit),
        ).fetchall()
    return {
        "ok": True,
        "db_path": str(store.db_path),
        "job_runs": [
            {
                **dict(row),
                "input": json.loads(row["input_json"] or "{}"),
                "output": json.loads(row["output_json"] or "{}"),
            }
            for row in rows
        ],
    }


def list_task_errors(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    db_path = _resolve_optional_db_path(payload.get("db_path"))
    store = GeoMvpStore(db_path)
    return {
        "ok": True,
        "db_path": str(store.db_path),
        "task_errors": store.list_task_errors(
            project_id=str(payload.get("project_id") or "").strip(),
            status=str(payload.get("status") or "open").strip(),
            limit=max(int(payload.get("limit") or 20), 1),
        ),
    }


def update_task_error_status(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    db_path = _resolve_optional_db_path(payload.get("db_path"))
    store = GeoMvpStore(db_path)
    result = store.update_task_error_status(
        error_id=str(payload.get("error_id") or "").strip(),
        status=str(payload.get("status") or "resolved").strip(),
        next_action=str(payload.get("next_action") or "").strip(),
    )
    return {"ok": True, "db_path": str(store.db_path), **result}


def retry_task_error(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    db_path = _resolve_optional_db_path(payload.get("db_path"))
    store = GeoMvpStore(db_path)
    result = store.retry_task_error(error_id=str(payload.get("error_id") or "").strip())
    return {"ok": True, "db_path": str(store.db_path), **result}


def retry_task_error_and_run(payload: Dict[str, Any]) -> Dict[str, Any]:
    retry_result = retry_task_error(payload)
    entity_type = retry_result.get("entity_type")
    project_id = retry_result.get("project_id")
    entity_id = retry_result.get("entity_id")
    output_dir = payload.get("output_dir") or str(WORKSPACE_ROOT / "output" / "retry_runs")
    if entity_type == "publish_task":
        run_result = run_publish_pending_tasks(
            {
                "db_path": payload.get("db_path"),
                "project_id": project_id,
                "publish_task_id": entity_id,
                "limit": 1,
                "output_dir": output_dir,
            }
        )
    elif entity_type == "detection_task":
        run_result = run_detection_cycle(
            {
                "db_path": payload.get("db_path"),
                "project_id": project_id,
                "detection_task_id": entity_id,
                "force": True,
                "limit": 1,
                "output_dir": output_dir,
            }
        )
    else:
        raise RuntimeError(f"当前错误类型不支持重试并运行：{entity_type or 'unknown'}。")
    return {
        "ok": True,
        "db_path": retry_result.get("db_path"),
        "retry": retry_result,
        "run": run_result,
    }


def list_task_state_events(payload: Dict[str, Any]) -> Dict[str, Any]:
    from .storage import GeoMvpStore

    db_path = _resolve_optional_db_path(payload.get("db_path"))
    store = GeoMvpStore(db_path)
    return {
        "ok": True,
        "db_path": str(store.db_path),
        "events": store.list_task_state_events(
            project_id=str(payload.get("project_id") or "").strip(),
            entity_type=str(payload.get("entity_type") or "").strip(),
            entity_id=str(payload.get("entity_id") or "").strip(),
            limit=max(int(payload.get("limit") or 50), 1),
        ),
    }


class GeoLocalApiHandler(BaseHTTPRequestHandler):
    server_version = "GeoLocalApi/0.1"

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

    _CORS_ALLOW_ORIGINS = (
        "http://localhost:1420",
        "http://127.0.0.1:1420",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "tauri://localhost",
        "https://tauri.localhost",
    )

    def _cors_headers(self) -> None:
        origin = self.headers.get("Origin", "")
        if (
            origin in self._CORS_ALLOW_ORIGINS
            or origin.startswith("http://localhost:")
            or origin.startswith("http://127.0.0.1:")
            or origin.startswith("tauri://")
            or origin.startswith("https://tauri.")
        ):
            self.send_header("Access-Control-Allow-Origin", origin)
        else:
            self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Max-Age", "86400")

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self._cors_headers()
        self.end_headers()

    def _write_json(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def _write_file(self, path: Path) -> None:
        content_type = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self._cors_headers()
        self.end_headers()
        self.wfile.write(data)

    def _route(self) -> Tuple[str, str]:
        parsed = urlparse(self.path)
        return self.command.upper(), parsed.path

    def do_GET(self) -> None:  # noqa: N802
        method, path = self._route()
        if method == "GET" and path == "/health":
            self._write_json(HTTPStatus.OK, build_health_payload())
            return
        if method == "GET" and path == "/api/db-candidates":
            params = _query_params(self.path)
            self._write_json(HTTPStatus.OK, {"ok": True, **_list_db_candidates(int(params.get("limit", 30) or 30))})
            return
        if method == "GET" and path == "/api/projects":
            params = _query_params(self.path)
            self._write_json(
                HTTPStatus.OK,
                list_projects(
                    {
                        "db_path": unquote(params.get("db_path", "")),
                        "limit": params.get("limit", 50),
                    }
                ),
            )
            return
        if method == "GET" and path in {"/api/company-index", "/api/company-search"}:
            params = _query_params(self.path)
            self._write_json(
                HTTPStatus.OK,
                list_company_index(
                    {
                        "db_path": unquote(params.get("db_path", "")),
                        "limit": params.get("limit", 80),
                        "q": params.get("q", ""),
                    }
                ),
            )
            return
        if method == "GET" and path == "/api/project-snapshot":
            params = _query_params(self.path)
            self._write_json(
                HTTPStatus.OK,
                get_project_snapshot(
                    {
                        "db_path": unquote(params.get("db_path", "")),
                        "project_id": params.get("project_id", ""),
                    }
                ),
            )
            return
        if method == "GET" and path == "/api/company-workspace":
            params = _query_params(self.path)
            self._write_json(
                HTTPStatus.OK,
                get_company_workspace(
                    {
                        "db_path": unquote(params.get("db_path", "")),
                        "project_id": params.get("project_id", ""),
                        "company_id": params.get("company_id", ""),
                    }
                ),
            )
            return
        if method == "GET" and path == "/api/company-knowledge":
            params = _query_params(self.path)
            self._write_json(
                HTTPStatus.OK,
                get_company_knowledge_payload(
                    {
                        "db_path": unquote(params.get("db_path", "")),
                        "project_id": params.get("project_id", ""),
                        "company_id": params.get("company_id", ""),
                    }
                ),
            )
            return
        if method == "GET" and path == "/api/content-workspace":
            params = _query_params(self.path)
            self._write_json(
                HTTPStatus.OK,
                get_content_workspace(
                    {
                        "db_path": unquote(params.get("db_path", "")),
                        "project_id": params.get("project_id", ""),
                        "company_id": params.get("company_id", ""),
                    }
                ),
            )
            return
        if method == "GET" and path == "/api/article-queues":
            params = _query_params(self.path)
            self._write_json(
                HTTPStatus.OK,
                list_article_queues({
                    "db_path": unquote(params.get("db_path", "")),
                    "project_id": params.get("project_id", ""),
                }),
            )
            return
        if method == "GET" and path == "/api/article-queue":
            params = _query_params(self.path)
            self._write_json(
                HTTPStatus.OK,
                get_article_queue({
                    "db_path": unquote(params.get("db_path", "")),
                    "queue_id": params.get("queue_id", ""),
                }),
            )
            return
        if method == "GET" and path == "/api/delivery-workspace":
            params = _query_params(self.path)
            self._write_json(
                HTTPStatus.OK,
                get_delivery_workspace(
                    {
                        "db_path": unquote(params.get("db_path", "")),
                        "project_id": params.get("project_id", ""),
                        "company_id": params.get("company_id", ""),
                    }
                ),
            )
            return
        if method == "GET" and path == "/api/delivery-gate":
            self._write_json(HTTPStatus.OK, build_delivery_gate(_query_params(self.path)))
            return
        if method == "GET" and path == "/api/exposure-sessions":
            params = _query_params(self.path)
            self._write_json(
                HTTPStatus.OK,
                list_exposure_sessions(
                    {
                        "db_path": unquote(params.get("db_path", "")),
                        "limit": params.get("limit", 50),
                    }
                ),
            )
            return
        if method == "GET" and path == "/api/exposure-session":
            params = _query_params(self.path)
            self._write_json(
                HTTPStatus.OK,
                get_exposure_session(
                    {
                        "db_path": unquote(params.get("db_path", "")),
                        "session_id": params.get("session_id", ""),
                    }
                ),
            )
            return
        if method == "GET" and path == "/api/runtime-guide":
            self._write_json(HTTPStatus.OK, build_runtime_guide_payload())
            return
        if method == "GET" and path == "/api/system-status":
            params = _query_params(self.path)
            self._write_json(
                HTTPStatus.OK,
                build_system_status_payload({"db_path": unquote(params.get("db_path", ""))}),
            )
            return
        if method == "GET" and path == "/api/job-runs":
            self._write_json(HTTPStatus.OK, list_job_runs(_query_params(self.path)))
            return
        if method == "GET" and path == "/api/task-errors":
            self._write_json(HTTPStatus.OK, list_task_errors(_query_params(self.path)))
            return
        if method == "GET" and path == "/api/task-state-events":
            self._write_json(HTTPStatus.OK, list_task_state_events(_query_params(self.path)))
            return
        if method == "GET" and path == "/api/settings":
            params = _query_params(self.path)
            self._write_json(
                HTTPStatus.OK,
                get_settings(
                    {
                        "db_path": unquote(params.get("db_path", "")),
                    }
                ),
            )
            return
        if method == "GET" and path in {"/", "/app"}:
            self._write_file(UI_DIR / "index.html")
            return
        if method == "GET" and path.startswith("/ui/"):
            requested = (UI_DIR / path.removeprefix("/ui/")).resolve()
            ui_root = UI_DIR.resolve()
            if ui_root == requested or ui_root not in requested.parents or not requested.is_file():
                self._write_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"asset not found: {path}"})
                return
            self._write_file(requested)
            return
        self._write_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"unsupported route: {path}"})

    def do_POST(self) -> None:  # noqa: N802
        _method, path = self._route()
        payload: Dict[str, Any] = {}
        try:
            payload = self._read_json_body()
            if path == "/bootstrap-project":
                self._write_json(HTTPStatus.OK, bootstrap_project(payload))
                return
            if path == "/build-brand-facts":
                self._write_json(HTTPStatus.OK, build_brand_facts(payload))
                return
            if path == "/generate-keywords":
                self._write_json(HTTPStatus.OK, generate_keywords(payload))
                return
            if path == "/build-article-tasks":
                self._write_json(HTTPStatus.OK, build_article_tasks(payload))
                return
            if path == "/run-local-campaign":
                self._write_json(HTTPStatus.OK, run_local_campaign(payload))
                return
            if path == "/api/projects/run-campaign":
                self._write_json(HTTPStatus.OK, run_project_campaign(payload))
                return
            if path == "/persist-campaign-package":
                self._write_json(HTTPStatus.OK, persist_campaign_package(payload))
                return
            if path == "/publish-pending-tasks":
                self._write_json(HTTPStatus.OK, run_publish_pending_tasks(payload))
                return
            if path == "/api/publish-confirmations":
                self._write_json(HTTPStatus.OK, confirm_project_publish(payload))
                return
            if path == "/run-detection-cycle":
                self._write_json(HTTPStatus.OK, run_detection_cycle(payload))
                return
            if path == "/build-branch-decision":
                self._write_json(HTTPStatus.OK, build_branch_decision(payload))
                return
            if path == "/prepare-regeneration-bootstrap":
                self._write_json(HTTPStatus.OK, prepare_regeneration_bootstrap(payload))
                return
            if path == "/build-delivery-report":
                self._write_json(HTTPStatus.OK, build_delivery_report(payload))
                return
            if path == "/sync-campaign-package-to-feishu":
                self._write_json(HTTPStatus.OK, run_sync_campaign_package(payload))
                return
            if path == "/sync-project-snapshot-to-feishu":
                self._write_json(HTTPStatus.OK, run_sync_project_snapshot(payload))
                return
            if path == "/list-projects":
                self._write_json(HTTPStatus.OK, list_projects(payload))
                return
            if path == "/get-project-snapshot":
                self._write_json(HTTPStatus.OK, get_project_snapshot(payload))
                return
            if path == "/api/companies":
                self._write_json(HTTPStatus.OK, save_company_profile(payload))
                return
            if path == "/api/company-knowledge":
                self._write_json(HTTPStatus.OK, save_company_knowledge_payload(payload))
                return
            if path == "/api/article-queues":
                self._write_json(HTTPStatus.OK, create_article_queue(payload))
                return
            if path == "/api/article-queues/run":
                self._write_json(HTTPStatus.OK, start_article_queue(payload))
                return
            if path == "/api/article-queues/publish":
                self._write_json(HTTPStatus.OK, publish_article_queue(payload))
                return
            if path == "/api/article-queues/delete":
                self._write_json(HTTPStatus.OK, delete_article_queue(payload))
                return
            if path == "/api/article-content":
                self._write_json(HTTPStatus.OK, save_article_content(payload))
                return
            if path == "/api/company-touchpoints":
                self._write_json(HTTPStatus.OK, create_company_touchpoint(payload))
                return
            if path == "/api/company-schedule-items":
                self._write_json(HTTPStatus.OK, create_company_schedule_item(payload))
                return
            if path == "/api/company-schedule-items/accept-suggestions":
                self._write_json(HTTPStatus.OK, accept_suggested_schedule_items(payload))
                return
            if path == "/api/company-schedule-items/status":
                self._write_json(HTTPStatus.OK, update_company_schedule_item_status(payload))
                return
            if path == "/api/article-quality-checks":
                self._write_json(HTTPStatus.OK, create_article_quality_check(payload))
                return
            if path == "/api/publish-receipts":
                self._write_json(HTTPStatus.OK, create_publish_receipt(payload))
                return
            if path == "/api/run-link-health-check":
                self._write_json(HTTPStatus.OK, run_link_health_check(payload))
                return
            if path == "/api/run-due-schedule-items":
                self._write_json(HTTPStatus.OK, run_due_schedule_items(payload))
                return
            if path == "/api/task-errors/status":
                self._write_json(HTTPStatus.OK, update_task_error_status(payload))
                return
            if path == "/api/task-errors/retry":
                self._write_json(HTTPStatus.OK, retry_task_error(payload))
                return
            if path == "/api/task-errors/retry-run":
                self._write_json(HTTPStatus.OK, retry_task_error_and_run(payload))
                return
            if path == "/api/exposure-sessions":
                self._write_json(HTTPStatus.OK, create_exposure_session(payload))
                return
            if path == "/api/exposure-captures":
                self._write_json(HTTPStatus.OK, record_exposure_capture(payload))
                return
            if path == "/api/exposure-run-automation":
                self._write_json(HTTPStatus.OK, run_exposure_automation(payload))
                return
            if path == "/api/exposure-prepare-session":
                self._write_json(HTTPStatus.OK, prepare_exposure_platform_session(payload))
                return
            if path == "/api/exposure-rules":
                self._write_json(HTTPStatus.OK, generate_exposure_rules(payload))
                return
            if path == "/api/exposure-export":
                self._write_json(HTTPStatus.OK, export_exposure_session(payload))
                return
            if path == "/api/settings":
                self._write_json(HTTPStatus.OK, save_settings(payload))
                return
            if path == "/api/settings/verify-stealth":
                self._write_json(HTTPStatus.OK, verify_stealth_environment(payload))
                return
            if path == "/api/settings/test-ai":
                self._write_json(HTTPStatus.OK, test_ai_settings(payload))
                return
            if path == "/api/settings/test-media-platform":
                self._write_json(HTTPStatus.OK, test_media_platform(payload))
                return
            if path == "/api/settings/test-detection-platform":
                self._write_json(HTTPStatus.OK, test_detection_platform(payload))
                return
            if path == "/api/settings/test-feishu":
                self._write_json(HTTPStatus.OK, test_feishu_settings(payload))
                return
            if path == "/api/settings/test-database":
                self._write_json(HTTPStatus.OK, test_database_path(payload))
                return
            self._write_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"unsupported route: {path}"})
        except Exception as error:  # pragma: no cover - runtime path
            try:
                from .storage import GeoMvpStore

                db_path = _resolve_optional_db_path(payload.get("db_path"))
                project_id = str(payload.get("project_id") or "").strip()
                store = GeoMvpStore(db_path)
                started_at = now_text()
                job_run = store.log_job_run(
                    job_name=f"api:{path}",
                    project_id=project_id,
                    status="failed",
                    started_at=started_at,
                    input_payload={
                        key: value
                        for key, value in payload.items()
                        if isinstance(value, (str, int, float, bool, type(None)))
                    },
                    output_payload={},
                    error_code="api_request_failed",
                    error_text=str(error),
                    error_payload={
                        "error_type": error.__class__.__name__,
                        "error_message": str(error),
                        "retryable": True,
                        "next_action": "检查请求参数、数据库状态或外部平台配置后重试。",
                    },
                )
                store.record_task_error(
                    job_name=f"api:{path}",
                    project_id=project_id,
                    job_run_id=job_run["job_run_id"],
                    entity_type="project" if project_id else "api",
                    entity_id=project_id or path,
                    severity="error",
                    error=error,
                    error_code="api_request_failed",
                    retryable=True,
                    next_action="检查请求参数、数据库状态或外部平台配置后重试。",
                    context={"path": path},
                )
            except Exception:
                pass
            self._write_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {
                    "ok": False,
                    "error": str(error),
                    "path": path,
                },
            )


def serve(host: str, port: int) -> None:
    httpd = ThreadingHTTPServer((host, port), GeoLocalApiHandler)
    print(
        json.dumps(
            {
                "ok": True,
                "service": "geo-local-api",
                "host": host,
                "port": port,
            },
            ensure_ascii=False,
        )
    )
    httpd.serve_forever()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="GEO local API server")
    parser.add_argument("--host", default="127.0.0.1", help="bind host")
    parser.add_argument("--port", type=int, default=8789, help="bind port")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    serve(args.host, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
