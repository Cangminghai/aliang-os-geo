from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence

from .config import _load_dotenv
from .models import now_text
from .services.article_templates import DEFAULT_TEMPLATE_NAME, list_templates


WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = WORKSPACE_ROOT / "output" / "geo_mvp.sqlite"


PLATFORM_VISIBILITY_FIELDS = {
    "豆包": "doubao_visibility",
    "千问": "qianwen_visibility",
    "DeepSeek": "deepseek_visibility",
    "腾讯元宝": "yuanbao_visibility",
    "元宝": "yuanbao_visibility",
    "百度": "baidu_visibility",
}


SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS companies (
        company_id TEXT PRIMARY KEY,
        company_name TEXT NOT NULL,
        brand_name TEXT NOT NULL,
        package_type TEXT NOT NULL,
        status TEXT NOT NULL,
        expire_at TEXT,
        overall_visibility REAL NOT NULL DEFAULT 0,
        doubao_visibility REAL NOT NULL DEFAULT 0,
        qianwen_visibility REAL NOT NULL DEFAULT 0,
        deepseek_visibility REAL NOT NULL DEFAULT 0,
        yuanbao_visibility REAL NOT NULL DEFAULT 0,
        baidu_visibility REAL NOT NULL DEFAULT 0,
        latest_task_name TEXT,
        latest_task_at TEXT,
        latest_detection_at TEXT,
        latest_detection_batch TEXT,
        latest_article_publish_at TEXT,
        active_project_id TEXT,
        source_intake_id TEXT,
        notes TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS projects (
        project_id TEXT PRIMARY KEY,
        company_id TEXT NOT NULL,
        run_id TEXT NOT NULL,
        intake_id TEXT,
        source_record_id TEXT,
        project_name TEXT NOT NULL,
        customer_name TEXT NOT NULL,
        brand_name TEXT NOT NULL,
        product_or_service TEXT NOT NULL,
        company_entity TEXT NOT NULL,
        website TEXT,
        contact_name TEXT,
        contact_phone TEXT,
        package_type TEXT NOT NULL,
        delivery_cycle_days INTEGER NOT NULL,
        exposure_threshold REAL NOT NULL,
        mention_threshold REAL NOT NULL,
        status TEXT NOT NULL,
        current_stage TEXT NOT NULL,
        start_date TEXT NOT NULL,
        end_date TEXT,
        regions_json TEXT NOT NULL,
        target_platforms_json TEXT NOT NULL,
        notes TEXT,
        output_dir TEXT,
        retry_round INTEGER NOT NULL DEFAULT 0,
        last_branch_key TEXT,
        active_delivery_id TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(company_id) REFERENCES companies(company_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS strategy_snapshots (
        strategy_snapshot_id TEXT PRIMARY KEY,
        company_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        snapshot_json TEXT NOT NULL,
        source TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(company_id) REFERENCES companies(company_id),
        FOREIGN KEY(project_id) REFERENCES projects(project_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS company_profiles (
        profile_id TEXT PRIMARY KEY,
        profile_name TEXT NOT NULL,
        company_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        website TEXT,
        contact_name TEXT,
        contact_phone TEXT,
        profile_body TEXT,
        keyword_prefixes_json TEXT NOT NULL,
        keyword_suffixes_json TEXT NOT NULL,
        banned_terms_json TEXT NOT NULL,
        competitor_terms_json TEXT NOT NULL,
        notes TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(company_id) REFERENCES companies(company_id),
        FOREIGN KEY(project_id) REFERENCES projects(project_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS company_accounts (
        account_key TEXT PRIMARY KEY,
        company_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        platform_name TEXT NOT NULL,
        account_name TEXT NOT NULL,
        account_type TEXT NOT NULL,
        status TEXT NOT NULL,
        notes TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(company_id) REFERENCES companies(company_id),
        FOREIGN KEY(project_id) REFERENCES projects(project_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS brand_facts (
        fact_id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        fact_type TEXT NOT NULL,
        statement TEXT NOT NULL,
        source TEXT NOT NULL,
        priority INTEGER NOT NULL,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(project_id) REFERENCES projects(project_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS keywords (
        keyword_id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        keyword TEXT NOT NULL,
        region TEXT,
        keyword_type TEXT NOT NULL,
        search_intent TEXT NOT NULL,
        priority INTEGER NOT NULL,
        target_platforms_json TEXT NOT NULL,
        status TEXT NOT NULL,
        exposure_rate REAL NOT NULL DEFAULT 0,
        mention_rate REAL NOT NULL DEFAULT 0,
        target_met INTEGER NOT NULL DEFAULT 0,
        action TEXT,
        notes TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(project_id) REFERENCES projects(project_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS channel_plans (
        plan_id TEXT PRIMARY KEY,
        plan_name TEXT NOT NULL,
        project_id TEXT NOT NULL,
        keyword_id TEXT NOT NULL,
        article_task_id TEXT,
        channel_name TEXT NOT NULL,
        platform TEXT NOT NULL,
        vendor_name TEXT NOT NULL,
        account_name TEXT,
        price REAL NOT NULL DEFAULT 0,
        selected INTEGER NOT NULL DEFAULT 1,
        status TEXT NOT NULL,
        notes TEXT,
        source_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(project_id) REFERENCES projects(project_id),
        FOREIGN KEY(keyword_id) REFERENCES keywords(keyword_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS article_tasks (
        article_task_id TEXT PRIMARY KEY,
        seed_article_task_id TEXT,
        project_id TEXT NOT NULL,
        keyword_id TEXT NOT NULL,
        keyword TEXT NOT NULL,
        template_hint TEXT NOT NULL,
        planned_channel_count INTEGER NOT NULL,
        actual_channel_count INTEGER NOT NULL,
        generation_model TEXT,
        review_model TEXT,
        generation_round INTEGER NOT NULL DEFAULT 1,
        status TEXT NOT NULL,
        assigned_channel_name TEXT,
        assigned_platform_key TEXT,
        title TEXT,
        summary TEXT,
        body_markdown TEXT,
        writer_prompt TEXT,
        review_prompt TEXT,
        review_json TEXT NOT NULL,
        local_review_json TEXT,
        llm_review_json TEXT,
        review_notes TEXT,
        variant_index INTEGER NOT NULL DEFAULT 1,
        variant_total INTEGER NOT NULL DEFAULT 1,
        used_fallback INTEGER NOT NULL DEFAULT 0,
        notes TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(project_id) REFERENCES projects(project_id),
        FOREIGN KEY(keyword_id) REFERENCES keywords(keyword_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS article_versions (
        version_id TEXT PRIMARY KEY,
        article_task_id TEXT NOT NULL,
        version_no INTEGER NOT NULL,
        version_type TEXT NOT NULL,
        title TEXT,
        summary TEXT,
        body_markdown TEXT,
        writer_prompt TEXT,
        review_prompt TEXT,
        rewrite_prompt TEXT,
        review_json TEXT,
        local_review_json TEXT,
        llm_review_json TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(article_task_id) REFERENCES article_tasks(article_task_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS publish_tasks (
        publish_task_id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        article_task_id TEXT NOT NULL,
        keyword_id TEXT NOT NULL,
        keyword TEXT NOT NULL,
        channel_name TEXT NOT NULL,
        platform_key TEXT NOT NULL,
        channel_type TEXT NOT NULL,
        vendor_name TEXT NOT NULL,
        estimated_cost REAL NOT NULL DEFAULT 0,
        price_known INTEGER NOT NULL DEFAULT 0,
        title TEXT,
        summary TEXT,
        body_markdown TEXT,
        status TEXT NOT NULL,
        is_republish INTEGER NOT NULL DEFAULT 0,
        publish_url TEXT,
        external_order_id TEXT,
        indexed INTEGER NOT NULL DEFAULT 0,
        indexed_at TEXT,
        failure_reason TEXT,
        published_at TEXT,
        notes TEXT,
        payload_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(project_id) REFERENCES projects(project_id),
        FOREIGN KEY(article_task_id) REFERENCES article_tasks(article_task_id),
        FOREIGN KEY(keyword_id) REFERENCES keywords(keyword_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS detection_tasks (
        detection_task_id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        keyword_id TEXT NOT NULL,
        keyword TEXT NOT NULL,
        platform TEXT NOT NULL,
        checkpoint TEXT NOT NULL,
        offset_days INTEGER NOT NULL,
        batch TEXT NOT NULL,
        status TEXT NOT NULL,
        detection_count INTEGER NOT NULL DEFAULT 0,
        scheduled_at TEXT NOT NULL,
        last_detected_at TEXT,
        latest_result_id TEXT,
        notes TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(project_id) REFERENCES projects(project_id),
        FOREIGN KEY(keyword_id) REFERENCES keywords(keyword_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS detection_results (
        detection_result_id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        detection_task_id TEXT NOT NULL,
        keyword_id TEXT NOT NULL,
        platform TEXT NOT NULL,
        query TEXT NOT NULL,
        response_summary TEXT,
        source_quote TEXT,
        source_url TEXT,
        is_valid INTEGER NOT NULL DEFAULT 0,
        is_brand_mentioned INTEGER NOT NULL DEFAULT 0,
        is_brand_recommended INTEGER NOT NULL DEFAULT 0,
        ranking_position INTEGER,
        exposure_score REAL NOT NULL DEFAULT 0,
        mention_score REAL NOT NULL DEFAULT 0,
        overall_score REAL NOT NULL DEFAULT 0,
        judgement TEXT NOT NULL,
        action TEXT NOT NULL,
        notes TEXT,
        raw_response_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(project_id) REFERENCES projects(project_id),
        FOREIGN KEY(detection_task_id) REFERENCES detection_tasks(detection_task_id),
        FOREIGN KEY(keyword_id) REFERENCES keywords(keyword_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS delivery_records (
        delivery_id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        cycle TEXT NOT NULL,
        total_keywords INTEGER NOT NULL,
        met_keywords INTEGER NOT NULL DEFAULT 0,
        publish_count INTEGER NOT NULL DEFAULT 0,
        indexed_count INTEGER NOT NULL DEFAULT 0,
        average_exposure REAL NOT NULL DEFAULT 0,
        average_mention REAL NOT NULL DEFAULT 0,
        target_met INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL,
        next_action TEXT NOT NULL,
        delivered_at TEXT,
        report_json_path TEXT,
        report_markdown_path TEXT,
        delivery_result TEXT,
        notes TEXT,
        snapshot_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(project_id) REFERENCES projects(project_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS intake_payloads (
        intake_payload_id TEXT PRIMARY KEY,
        company_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        intake_id TEXT,
        source_record_id TEXT,
        payload_json TEXT NOT NULL,
        source_type TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(company_id) REFERENCES companies(company_id),
        FOREIGN KEY(project_id) REFERENCES projects(project_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS regeneration_runs (
        regeneration_run_id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        retry_round INTEGER NOT NULL,
        checkpoint TEXT NOT NULL,
        branch_key TEXT,
        keyword_count INTEGER NOT NULL DEFAULT 0,
        article_task_count INTEGER NOT NULL DEFAULT 0,
        detection_task_count INTEGER NOT NULL DEFAULT 0,
        bootstrap_path TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(project_id) REFERENCES projects(project_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS company_touchpoints (
        touchpoint_id TEXT PRIMARY KEY,
        company_id TEXT NOT NULL,
        project_id TEXT,
        touchpoint_type TEXT NOT NULL,
        summary TEXT NOT NULL,
        owner TEXT,
        contact_at TEXT NOT NULL,
        next_follow_at TEXT,
        notes TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(company_id) REFERENCES companies(company_id),
        FOREIGN KEY(project_id) REFERENCES projects(project_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS company_schedule_items (
        schedule_id TEXT PRIMARY KEY,
        company_id TEXT NOT NULL,
        project_id TEXT,
        item_type TEXT NOT NULL,
        title TEXT NOT NULL,
        due_at TEXT NOT NULL,
        status TEXT NOT NULL,
        owner TEXT,
        notes TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(company_id) REFERENCES companies(company_id),
        FOREIGN KEY(project_id) REFERENCES projects(project_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS article_quality_checks (
        quality_check_id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        article_task_id TEXT NOT NULL,
        article_version_id TEXT,
        check_status TEXT NOT NULL,
        score REAL NOT NULL DEFAULT 0,
        issues_json TEXT NOT NULL,
        suggestions_json TEXT NOT NULL,
        checked_at TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(project_id) REFERENCES projects(project_id),
        FOREIGN KEY(article_task_id) REFERENCES article_tasks(article_task_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS publish_confirmations (
        confirmation_id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        article_versions_json TEXT NOT NULL,
        confirmed_by TEXT,
        confirmed_at TEXT NOT NULL,
        status TEXT NOT NULL,
        notes TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(project_id) REFERENCES projects(project_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS publish_receipts (
        receipt_id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        publish_task_id TEXT,
        article_task_id TEXT,
        publish_url TEXT,
        external_order_id TEXT,
        vendor_name TEXT,
        link_status TEXT NOT NULL,
        checked_at TEXT NOT NULL,
        notes TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(project_id) REFERENCES projects(project_id),
        FOREIGN KEY(publish_task_id) REFERENCES publish_tasks(publish_task_id),
        FOREIGN KEY(article_task_id) REFERENCES article_tasks(article_task_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS ai_providers (
        provider_id TEXT PRIMARY KEY,
        provider_name TEXT NOT NULL,
        provider_type TEXT NOT NULL,
        base_url TEXT,
        api_key TEXT,
        model_name TEXT,
        default_for TEXT NOT NULL,
        enabled INTEGER NOT NULL DEFAULT 1,
        timeout_ms INTEGER NOT NULL DEFAULT 60000,
        notes TEXT,
        last_test_status TEXT,
        last_test_message TEXT,
        last_test_at TEXT,
        source_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS article_templates (
        template_id TEXT PRIMARY KEY,
        template_name TEXT NOT NULL,
        keyword_type TEXT NOT NULL,
        tone TEXT,
        title_pattern TEXT,
        summary_pattern TEXT,
        body_template TEXT,
        ending_template TEXT,
        enabled INTEGER NOT NULL DEFAULT 1,
        default_weight INTEGER NOT NULL DEFAULT 50,
        notes TEXT,
        source_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS media_platforms (
        platform_id TEXT PRIMARY KEY,
        platform_name TEXT NOT NULL,
        api_base_url TEXT,
        api_key TEXT,
        publish_mode TEXT NOT NULL,
        vendor_name TEXT,
        price_rule TEXT,
        priority INTEGER NOT NULL DEFAULT 50,
        enabled INTEGER NOT NULL DEFAULT 1,
        requires_confirm INTEGER NOT NULL DEFAULT 1,
        notes TEXT,
        last_test_status TEXT,
        last_test_message TEXT,
        last_test_at TEXT,
        source_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS detection_platforms (
        platform_id TEXT PRIMARY KEY,
        platform_name TEXT NOT NULL,
        enabled INTEGER NOT NULL DEFAULT 1,
        automation_mode TEXT NOT NULL,
        entry_url TEXT,
        query_count INTEGER NOT NULL DEFAULT 10,
        requires_login INTEGER NOT NULL DEFAULT 0,
        notes TEXT,
        last_test_status TEXT,
        last_test_message TEXT,
        last_test_at TEXT,
        source_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS media_accounts (
        account_id TEXT PRIMARY KEY,
        platform_id TEXT NOT NULL,
        account_name TEXT NOT NULL,
        price REAL NOT NULL DEFAULT 0,
        price_known INTEGER NOT NULL DEFAULT 0,
        enabled INTEGER NOT NULL DEFAULT 1,
        notes TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(platform_id) REFERENCES media_platforms(platform_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS article_queues (
        queue_id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        queue_name TEXT NOT NULL,
        sequence_no INTEGER NOT NULL,
        status TEXT NOT NULL,
        selection_json TEXT NOT NULL,
        article_total INTEGER NOT NULL DEFAULT 0,
        total_price REAL NOT NULL DEFAULT 0,
        completed_count INTEGER NOT NULL DEFAULT 0,
        failed_count INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(project_id) REFERENCES projects(project_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS article_queue_items (
        queue_item_id TEXT PRIMARY KEY,
        queue_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        sort_order INTEGER NOT NULL,
        keyword_id TEXT NOT NULL,
        keyword TEXT NOT NULL,
        template_id TEXT NOT NULL,
        template_name TEXT NOT NULL,
        media_account_id TEXT NOT NULL,
        media_platform_id TEXT NOT NULL,
        media_name TEXT NOT NULL,
        account_name TEXT NOT NULL,
        unit_price REAL NOT NULL DEFAULT 0,
        price_known INTEGER NOT NULL DEFAULT 0,
        competitor_ids_json TEXT NOT NULL,
        status TEXT NOT NULL,
        article_task_id TEXT,
        publish_task_id TEXT,
        title TEXT,
        publish_url TEXT,
        quality_status TEXT,
        error_message TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(queue_id) REFERENCES article_queues(queue_id),
        FOREIGN KEY(project_id) REFERENCES projects(project_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS system_settings (
        setting_key TEXT PRIMARY KEY,
        section TEXT NOT NULL,
        setting_value TEXT NOT NULL,
        value_type TEXT NOT NULL DEFAULT 'json',
        is_secret INTEGER NOT NULL DEFAULT 0,
        notes TEXT,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS setting_audit_logs (
        log_id TEXT PRIMARY KEY,
        section TEXT NOT NULL,
        action TEXT NOT NULL,
        summary TEXT,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS job_runs (
        job_run_id TEXT PRIMARY KEY,
        job_name TEXT NOT NULL,
        project_id TEXT,
        idempotency_key TEXT,
        attempt INTEGER NOT NULL DEFAULT 1,
        status TEXT NOT NULL,
        started_at TEXT NOT NULL,
        finished_at TEXT NOT NULL,
        duration_ms INTEGER NOT NULL DEFAULT 0,
        input_json TEXT NOT NULL,
        output_json TEXT NOT NULL,
        error_code TEXT,
        error_text TEXT,
        error_json TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS task_errors (
        error_id TEXT PRIMARY KEY,
        job_run_id TEXT,
        job_name TEXT NOT NULL,
        project_id TEXT,
        entity_type TEXT,
        entity_id TEXT,
        severity TEXT NOT NULL,
        error_code TEXT NOT NULL,
        error_message TEXT NOT NULL,
        error_json TEXT NOT NULL,
        status TEXT NOT NULL,
        retryable INTEGER NOT NULL DEFAULT 0,
        next_action TEXT,
        created_at TEXT NOT NULL,
        resolved_at TEXT,
        FOREIGN KEY(job_run_id) REFERENCES job_runs(job_run_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS task_state_events (
        event_id TEXT PRIMARY KEY,
        project_id TEXT,
        entity_type TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        from_status TEXT,
        to_status TEXT NOT NULL,
        reason TEXT NOT NULL,
        actor TEXT NOT NULL,
        job_run_id TEXT,
        metadata_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(job_run_id) REFERENCES job_runs(job_run_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_projects_company_id ON projects(company_id)",
    "CREATE INDEX IF NOT EXISTS idx_keywords_project_id ON keywords(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_article_tasks_project_id ON article_tasks(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_publish_tasks_project_id ON publish_tasks(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_publish_tasks_keyword_id ON publish_tasks(keyword_id)",
    "CREATE INDEX IF NOT EXISTS idx_detection_tasks_project_id ON detection_tasks(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_detection_results_project_id ON detection_results(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_intake_payloads_project_id ON intake_payloads(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_regeneration_runs_project_id ON regeneration_runs(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_company_touchpoints_company_id ON company_touchpoints(company_id)",
    "CREATE INDEX IF NOT EXISTS idx_company_touchpoints_project_id ON company_touchpoints(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_company_schedule_company_id ON company_schedule_items(company_id)",
    "CREATE INDEX IF NOT EXISTS idx_company_schedule_project_id ON company_schedule_items(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_article_quality_project_id ON article_quality_checks(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_article_quality_article_task_id ON article_quality_checks(article_task_id)",
    "CREATE INDEX IF NOT EXISTS idx_publish_confirmations_project_id ON publish_confirmations(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_publish_receipts_project_id ON publish_receipts(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_publish_receipts_publish_task_id ON publish_receipts(publish_task_id)",
    "CREATE INDEX IF NOT EXISTS idx_ai_providers_enabled ON ai_providers(enabled)",
    "CREATE INDEX IF NOT EXISTS idx_article_templates_enabled ON article_templates(enabled)",
    "CREATE INDEX IF NOT EXISTS idx_media_platforms_enabled ON media_platforms(enabled)",
    "CREATE INDEX IF NOT EXISTS idx_detection_platforms_enabled ON detection_platforms(enabled)",
    "CREATE INDEX IF NOT EXISTS idx_media_accounts_platform_id ON media_accounts(platform_id)",
    "CREATE INDEX IF NOT EXISTS idx_media_accounts_enabled ON media_accounts(enabled)",
    "CREATE INDEX IF NOT EXISTS idx_article_queues_project_id ON article_queues(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_article_queue_items_queue_id ON article_queue_items(queue_id)",
    "CREATE INDEX IF NOT EXISTS idx_article_queue_items_project_id ON article_queue_items(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_system_settings_section ON system_settings(section)",
    "CREATE INDEX IF NOT EXISTS idx_setting_audit_section ON setting_audit_logs(section)",
    "CREATE INDEX IF NOT EXISTS idx_job_runs_project_id ON job_runs(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_job_runs_idempotency_key ON job_runs(idempotency_key)",
    "CREATE INDEX IF NOT EXISTS idx_task_errors_project_id ON task_errors(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_task_errors_status ON task_errors(status)",
    "CREATE INDEX IF NOT EXISTS idx_task_errors_entity ON task_errors(entity_type, entity_id)",
    "CREATE INDEX IF NOT EXISTS idx_task_state_project_id ON task_state_events(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_task_state_entity ON task_state_events(entity_type, entity_id)",
]


SCHEMA_MIGRATIONS = {
    "article_queues": {
        "generation_provider_id": "TEXT",
        "generation_model_name": "TEXT",
    },
    "article_queue_items": {
        "quality_score": "REAL",
    },
    "companies": {
        "active_project_id": "TEXT",
    },
    "projects": {
        "retry_round": "INTEGER NOT NULL DEFAULT 0",
        "last_branch_key": "TEXT",
        "active_delivery_id": "TEXT",
        "strategy_snapshot_id": "TEXT",
    },
    "publish_tasks": {
        "indexed_at": "TEXT",
        "publication_mode": "TEXT",
    },
    "delivery_records": {
        "delivered_at": "TEXT",
        "report_json_path": "TEXT",
        "report_markdown_path": "TEXT",
        "delivery_result": "TEXT",
    },
    "detection_results": {
        "question_text": "TEXT",
        "reply_text": "TEXT",
        "reply_html": "TEXT",
        "thought_text": "TEXT",
        "share_url": "TEXT",
        "thread_url": "TEXT",
        "screenshot_path": "TEXT",
        "duration_ms": "INTEGER",
        "execution_mode": "TEXT",
        "capture_vendor": "TEXT",
        "references_json": "TEXT",
        "file_clues_json": "TEXT",
        "matched_published_json": "TEXT",
        "artifacts_json": "TEXT",
        "evidence_mode": "TEXT",
        "detection_batch": "TEXT",
    },
    "article_quality_checks": {
        "article_version_id": "TEXT",
    },
    "article_tasks": {
        "strategy_snapshot_id": "TEXT",
        "strategy_snapshot_json": "TEXT",
    },
    "job_runs": {
        "idempotency_key": "TEXT",
        "attempt": "INTEGER NOT NULL DEFAULT 1",
        "duration_ms": "INTEGER NOT NULL DEFAULT 0",
        "error_code": "TEXT",
        "error_json": "TEXT",
    },
    "detection_platforms": {
        "login_status": "TEXT NOT NULL DEFAULT 'unknown'",
        "login_at": "TEXT",
        "login_message": "TEXT",
    }
}


def resolve_db_path(value: Optional[str | Path] = None) -> Path:
    if value in (None, ""):
        return DEFAULT_DB_PATH.resolve()
    return Path(value).resolve()


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _parse_time(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")


def _plus_days(value: str, days: int) -> str:
    return (_parse_time(value) + timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _json_loads(value: Any, fallback: Any) -> Any:
    if value in (None, ""):
        return fallback
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return fallback


def _normalize_text(value: Any) -> str:
    return str(value or "").strip()


def _extract_markdown_title(value: str) -> str:
    match = re.match(r"^\s*#(?!#)[ \t]+([^\r\n]+)", str(value or ""))
    return _normalize_text(match.group(1)) if match else ""


def _strip_risk_prompt_sections(value: Any) -> str:
    body = str(value or "")
    cleaned = re.sub(
        r"(?ms)^[ \t]*##[ \t]+风险提示[ \t]*(?:\r?\n|$).*?(?=^[ \t]*##[ \t]+|\Z)",
        "",
        body,
    )
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def _normalize_text_list(value: Any) -> List[str]:
    if isinstance(value, list):
        rows = value
    elif isinstance(value, tuple):
        rows = list(value)
    else:
        text = _normalize_text(value)
        if not text:
            rows = []
        else:
            for separator in ("\r\n", "\r", "\n", "，", ",", "、", ";", "；"):
                text = text.replace(separator, "\n")
            rows = text.split("\n")
    normalized: List[str] = []
    seen = set()
    for item in rows:
        if isinstance(item, dict):
            text = _normalize_text(item.get("statement") or item.get("keyword") or item.get("name") or item.get("value"))
        else:
            text = _normalize_text(item)
        if not text or text in seen:
            continue
        normalized.append(text)
        seen.add(text)
    return normalized


def _stable_token(*parts: Any, prefix: str) -> str:
    joined = "|".join(_normalize_text(part) for part in parts if _normalize_text(part))
    digest = hashlib.sha1(joined.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{digest}"


def _duration_ms(started_at: str, finished_at: str) -> int:
    try:
        return max(0, int((_parse_time(finished_at) - _parse_time(started_at)).total_seconds() * 1000))
    except (TypeError, ValueError):
        return 0


def _normalize_error_payload(
    error: Any,
    *,
    error_code: str = "",
    retryable: bool = False,
    next_action: str = "",
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if isinstance(error, dict):
        message = _normalize_text(error.get("error_message") or error.get("message") or error.get("detail"))
        code = _normalize_text(error.get("error_code") or error.get("code") or error_code)
        retryable_value = _coerce_bool(error.get("retryable"), retryable)
        next_action_value = _normalize_text(error.get("next_action")) or next_action
        error_type = _normalize_text(error.get("error_type") or error.get("type")) or "application_error"
        payload = dict(error)
    else:
        message = _normalize_text(error)
        code = error_code
        retryable_value = retryable
        next_action_value = next_action
        error_type = error.__class__.__name__ if isinstance(error, BaseException) else "application_error"
        payload = {}
    if not message and isinstance(error, BaseException):
        message = _normalize_text(str(error))
    if not code:
        code = "runtime_error"
    if not message:
        message = code
    payload.update(
        {
            "error_code": code,
            "error_type": error_type,
            "error_message": message,
            "retryable": bool(retryable_value),
            "next_action": next_action_value,
        }
    )
    if context:
        payload["context"] = context
    return payload


def _coerce_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = _normalize_text(value).lower()
    if not text:
        return default
    return text in {"1", "true", "yes", "on", "enabled", "启用", "是"}


def _coerce_int(value: Any, default: int = 0) -> int:
    if isinstance(value, bool):
        return int(value)
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _coerce_float(value: Any, default: float = 0.0) -> float:
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _mask_secret(value: Any) -> str:
    text = _normalize_text(value)
    if not text:
        return ""
    if len(text) <= 8:
        return "********"
    return f"{text[:3]}****{text[-4:]}"


def _secret_configured(value: Any) -> bool:
    return bool(_normalize_text(value))


def _is_mask_placeholder(value: Any) -> bool:
    text = _normalize_text(value)
    if not text:
        return True
    return "*" in text and len(text.replace("*", "")) <= 8


def _incoming_secret(value: Any, previous: Any = "") -> str:
    text = _normalize_text(value)
    if _is_mask_placeholder(text):
        return _normalize_text(previous)
    return text


def _read_ops_json(file_name: str, fallback: Any) -> Any:
    path = WORKSPACE_ROOT / "ops" / file_name
    if not path.exists():
        return fallback
    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)
    except (OSError, json.JSONDecodeError):
        return fallback


def _company_name_from_input(payload: Dict[str, Any]) -> str:
    for key in ("company_entity", "customer_name", "brand_name", "project_name"):
        text = _normalize_text(payload.get(key))
        if text:
            return text
    return "未命名企业"


def _derive_package_type(payload: Dict[str, Any]) -> str:
    explicit = _normalize_text(payload.get("package_type"))
    if explicit:
        return explicit
    cycle_days = int(payload.get("delivery_cycle_days") or 30)
    return f"{cycle_days}天套餐"


def _join_lines(values: Iterable[str]) -> str:
    rows = [_normalize_text(value) for value in values if _normalize_text(value)]
    return "\n".join(rows)


def _review_notes(review: Dict[str, Any]) -> str:
    issues = "、".join(str(item).strip() for item in review.get("issues", []) if str(item).strip())
    advice = "、".join(str(item).strip() for item in review.get("rewrite_advice", []) if str(item).strip())
    parts = [
        f"pass={bool(review.get('pass', False))}",
        f"score={review.get('score')}",
        f"local_score={review.get('local_score')}",
        f"llm_score={review.get('llm_score')}",
        f"issues={issues}" if issues else "",
        f"rewrite_advice={advice}" if advice else "",
    ]
    return " | ".join(part for part in parts if part)


def _row_to_dict(row: sqlite3.Row | None) -> Optional[Dict[str, Any]]:
    if row is None:
        return None
    data = dict(row)
    for key, value in list(data.items()):
        if key.endswith("_json"):
            data[key] = _json_loads(value, {})
    return data


class GeoMvpStore:
    def __init__(self, db_path: Optional[str | Path] = None) -> None:
        self.db_path = resolve_db_path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def init_schema(self) -> None:
        with self._connect() as connection:
            table_statements = [
                statement
                for statement in SCHEMA_STATEMENTS
                if not statement.lstrip().upper().startswith("CREATE INDEX")
            ]
            index_statements = [
                statement
                for statement in SCHEMA_STATEMENTS
                if statement.lstrip().upper().startswith("CREATE INDEX")
            ]
            for statement in table_statements:
                connection.execute(statement)
            for table_name, columns in SCHEMA_MIGRATIONS.items():
                existing_columns = {
                    str(row["name"])
                    for row in connection.execute(f"PRAGMA table_info({table_name})").fetchall()
                }
                for column_name, column_type in columns.items():
                    if column_name in existing_columns:
                        continue
                    connection.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}")
            for statement in index_statements:
                connection.execute(statement)
            self._seed_settings_defaults(connection)
            self._remove_risk_prompt_sections(connection)
            connection.commit()

    def _remove_risk_prompt_sections(self, connection: sqlite3.Connection) -> None:
        template_rows = connection.execute("SELECT template_id, body_template FROM article_templates").fetchall()
        for row in template_rows:
            body = str(row["body_template"] or "")
            cleaned = _strip_risk_prompt_sections(body)
            if cleaned != body.strip():
                connection.execute(
                    "UPDATE article_templates SET body_template = ?, updated_at = ? WHERE template_id = ?",
                    (cleaned, _now_iso(), str(row["template_id"])),
                )

        article_rows = connection.execute("SELECT article_task_id, body_markdown FROM article_tasks").fetchall()
        for row in article_rows:
            body = str(row["body_markdown"] or "")
            cleaned = _strip_risk_prompt_sections(body)
            if cleaned == body.strip():
                continue
            updated_at = _now_iso()
            connection.execute(
                """
                UPDATE article_tasks
                SET body_markdown = ?, status = '待发布', review_json = '{}',
                    local_review_json = '{}', llm_review_json = '{}', updated_at = ?
                WHERE article_task_id = ?
                """,
                (cleaned, updated_at, str(row["article_task_id"])),
            )
            connection.execute(
                """
                UPDATE publish_tasks
                SET body_markdown = ?, updated_at = ?
                WHERE article_task_id = ? AND status NOT IN ('发布完成', '已发布')
                """,
                (cleaned, updated_at, str(row["article_task_id"])),
            )
            connection.execute(
                """
                UPDATE article_queue_items
                SET quality_status = '待复检', quality_score = 0, updated_at = ?
                WHERE article_task_id = ?
                """,
                (updated_at, str(row["article_task_id"])),
            )

    def _upsert(self, connection: sqlite3.Connection, table: str, row: Dict[str, Any], primary_key: str) -> None:
        columns = list(row.keys())
        placeholders = ", ".join("?" for _ in columns)
        update_columns = [column for column in columns if column != primary_key]
        updates = ", ".join(f"{column}=excluded.{column}" for column in update_columns)
        sql = (
            f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders}) "
            f"ON CONFLICT({primary_key}) DO UPDATE SET {updates}"
        )
        values = [row[column] for column in columns]
        connection.execute(sql, values)

    def _insert_if_absent(self, connection: sqlite3.Connection, table: str, row: Dict[str, Any], primary_key: str) -> None:
        columns = list(row.keys())
        placeholders = ", ".join("?" for _ in columns)
        sql = f"INSERT OR IGNORE INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"
        connection.execute(sql, [row[column] for column in columns])

    def _seed_settings_defaults(self, connection: sqlite3.Connection) -> None:
        _load_dotenv()
        created_at = _now_iso()

        ai_defaults = [
            {
                "provider_id": "codex-api",
                "provider_name": "Codex / GPT",
                "provider_type": "openai-compatible",
                "base_url": os.getenv("GEO_CODEX_BASE_URL", "").strip()
                or os.getenv("GEO_DRAFT_LLM_BASE_URL", "https://api.openai.com/v1").strip(),
                "api_key": os.getenv("GEO_CODEX_API_KEY", "").strip(),
                "model_name": os.getenv("GEO_CODEX_MODEL", "").strip(),
                "default_for": "文章生成,曝光分析,流程判断",
                "enabled": 1 if os.getenv("GEO_CODEX_MODEL", "").strip() else 0,
                "timeout_ms": _coerce_int(os.getenv("GEO_CODEX_TIMEOUT_MS") or os.getenv("GEO_DRAFT_TIMEOUT_MS"), 240000),
                "notes": "优先用于文章生成、曝光分析和流程分支判断。",
                "source_json": _json_dumps({"source": "env", "env_prefix": "GEO_CODEX"}),
            },
            {
                "provider_id": "draft-openai-compatible",
                "provider_name": os.getenv("GEO_DRAFT_VENDOR", "OpenAI Compatible").strip() or "OpenAI Compatible",
                "provider_type": "openai-compatible",
                "base_url": os.getenv("GEO_DRAFT_LLM_BASE_URL", "https://api.openai.com/v1").strip(),
                "api_key": os.getenv("GEO_DRAFT_LLM_API_KEY", "").strip(),
                "model_name": os.getenv("GEO_DRAFT_LLM_MODEL", "").strip(),
                "default_for": "文章生成",
                "enabled": 1 if os.getenv("GEO_DRAFT_LLM_MODEL", "").strip() else 0,
                "timeout_ms": _coerce_int(os.getenv("GEO_DRAFT_TIMEOUT_MS"), 240000),
                "notes": "兼容 OpenAI Chat Completions 的云端草稿生成入口。",
                "source_json": _json_dumps({"source": "env", "env_prefix": "GEO_DRAFT"}),
            },
            {
                "provider_id": "ollama-local",
                "provider_name": "本地 Ollama",
                "provider_type": "ollama",
                "base_url": os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip(),
                "api_key": "",
                "model_name": os.getenv("OLLAMA_WRITER_MODEL", "qwen2.5:7b").strip(),
                "default_for": "本地生成,本地审稿",
                "enabled": 0,
                "timeout_ms": 180000,
                "notes": f"兼容保留，不作为线上文章生成默认路径。审稿模型：{os.getenv('OLLAMA_REVIEW_MODEL', 'qwen2.5:3b').strip()}",
                "source_json": _json_dumps({"source": "env", "env_prefix": "OLLAMA"}),
            },
            {
                "provider_id": "anthropic-cloud",
                "provider_name": "Anthropic Claude",
                "provider_type": "anthropic",
                "base_url": "https://api.anthropic.com/v1",
                "api_key": "",
                "model_name": "claude-sonnet-4-20250514",
                "default_for": "文章生成,文章审稿",
                "enabled": 0,
                "timeout_ms": 240000,
                "notes": "线上 Claude Messages API。",
                "source_json": _json_dumps({"source": "built-in"}),
            },
            {
                "provider_id": "gemini-cloud",
                "provider_name": "Google Gemini",
                "provider_type": "gemini",
                "base_url": "https://generativelanguage.googleapis.com/v1beta",
                "api_key": "",
                "model_name": "gemini-2.5-flash",
                "default_for": "文章生成,文章审稿",
                "enabled": 0,
                "timeout_ms": 240000,
                "notes": "线上 Gemini generateContent API。",
                "source_json": _json_dumps({"source": "built-in"}),
            },
            {
                "provider_id": "template-fallback",
                "provider_name": "模板兜底",
                "provider_type": "template",
                "base_url": "",
                "api_key": "",
                "model_name": "template-only",
                "default_for": "离线验证,兜底生成",
                "enabled": 1,
                "timeout_ms": 1000,
                "notes": "不调用外部模型，用预设模板保证流程可跑通。",
                "source_json": _json_dumps({"source": "built-in"}),
            },
        ]
        for row in ai_defaults:
            row.update({"last_test_status": "", "last_test_message": "", "last_test_at": "", "created_at": created_at, "updated_at": created_at})
            self._insert_if_absent(connection, "ai_providers", row, "provider_id")

        for item in list_templates():
            row = {
                "template_id": item.template_id,
                "template_name": item.template_name,
                "keyword_type": item.keyword_type,
                "tone": item.tone,
                "title_pattern": item.title_pattern,
                "summary_pattern": item.summary_pattern,
                "body_template": "\n".join(f"## {section}" for section in item.required_sections),
                "ending_template": item.ending_template,
                "enabled": 1,
                "default_weight": 80 if item.template_name == DEFAULT_TEMPLATE_NAME else 60,
                "notes": item.notes or item.description,
                "source_json": _json_dumps(item.to_dict()),
                "created_at": created_at,
                "updated_at": created_at,
            }
            self._insert_if_absent(connection, "article_templates", row, "template_id")

        channel_catalog = _read_ops_json("channel_catalog.json", {})
        media_defaults: List[Dict[str, Any]] = [
            {
                "platform_id": "mock",
                "platform_name": "Mock 发文",
                "api_base_url": "",
                "api_key": "",
                "publish_mode": "mock",
                "vendor_name": "mock",
                "price_rule": "仅模拟发布，不触达真实平台。",
                "priority": 90,
                "enabled": 1,
                "requires_confirm": 1,
                "notes": "无凭据时默认使用，保证本地流程可验证。",
                "source_json": _json_dumps({"source": "built-in"}),
            },
            {
                "platform_id": "publish-bridge",
                "platform_name": "本地发布桥",
                "api_base_url": os.getenv("GEO_PUBLISH_BRIDGE_URL", "").strip() or "http://127.0.0.1:8797/publish",
                "api_key": os.getenv("GEO_PUBLISH_BRIDGE_TOKEN", "").strip(),
                "publish_mode": "bridge",
                "vendor_name": os.getenv("GEO_PUBLISH_VENDOR", "bridge").strip() or "bridge",
                "price_rule": "由桥接服务或外部媒介平台返回价格与订单。",
                "priority": 80,
                "enabled": 1 if os.getenv("GEO_PUBLISH_BRIDGE_URL", "").strip() else 0,
                "requires_confirm": 1,
                "notes": "用于对接媒介比价网、媒介盒子等第三方发文平台。",
                "source_json": _json_dumps({"source": "env", "env_prefix": "GEO_PUBLISH_BRIDGE"}),
            },
            {
                "platform_id": "publish-webhook",
                "platform_name": "发文 Webhook",
                "api_base_url": os.getenv("GEO_PUBLISH_WEBHOOK_URL", "").strip(),
                "api_key": os.getenv("GEO_PUBLISH_WEBHOOK_TOKEN", "").strip(),
                "publish_mode": "webhook",
                "vendor_name": os.getenv("GEO_PUBLISH_VENDOR", "webhook").strip() or "webhook",
                "price_rule": "按第三方 Webhook 返回结果记录。",
                "priority": 70,
                "enabled": 1 if os.getenv("GEO_PUBLISH_WEBHOOK_URL", "").strip() else 0,
                "requires_confirm": 1,
                "notes": "适合临时接入第三方发文平台。",
                "source_json": _json_dumps({"source": "env", "env_prefix": "GEO_PUBLISH_WEBHOOK"}),
            },
        ]
        platform_rules = channel_catalog.get("platform_rules") if isinstance(channel_catalog, dict) else {}
        if isinstance(platform_rules, dict):
            for index, (platform_id, item) in enumerate(platform_rules.items()):
                if not isinstance(item, dict):
                    continue
                media_defaults.append(
                    {
                        "platform_id": f"catalog-{platform_id}",
                        "platform_name": str(platform_id),
                        "api_base_url": "",
                        "api_key": "",
                        "publish_mode": "manual",
                        "vendor_name": "媒介目录",
                        "price_rule": _normalize_text(item.get("selection_rule")),
                        "priority": max(10, 60 - index),
                        "enabled": 1,
                        "requires_confirm": 1,
                        "notes": "来自 ops/channel_catalog.json 的媒介选择规则。",
                        "source_json": _json_dumps(item),
                    }
                )
        for row in media_defaults:
            row.update({"last_test_status": "", "last_test_message": "", "last_test_at": "", "created_at": created_at, "updated_at": created_at})
            self._insert_if_absent(connection, "media_platforms", row, "platform_id")

        media_rows = connection.execute("SELECT platform_id FROM media_platforms ORDER BY priority DESC, platform_name ASC").fetchall()
        for media_row in media_rows:
            platform_id = _normalize_text(media_row["platform_id"])
            if not platform_id:
                continue
            self._insert_if_absent(
                connection,
                "media_accounts",
                {
                    "account_id": f"{platform_id}-default",
                    "platform_id": platform_id,
                    "account_name": "默认账号",
                    "price": 0,
                    "price_known": 0,
                    "enabled": 1,
                    "notes": "请在媒介平台设置中补充账号与单价。",
                    "created_at": created_at,
                    "updated_at": created_at,
                },
                "account_id",
            )

        platform_examples = _read_ops_json("effect_playwright.platforms.example.json", {})
        platforms = platform_examples.get("platforms") if isinstance(platform_examples, dict) else {}
        default_detection_names = {
            "doubao": "豆包",
            "tongyi": "通义千问",
            "wenxin": "文心一言",
            "deepseek": "DeepSeek",
            "yuanbao": "腾讯元宝",
            "chatgpt": "ChatGPT",
            "gemini": "Gemini",
        }
        for platform_id, platform_name in default_detection_names.items():
            config = platforms.get(platform_id, {}) if isinstance(platforms, dict) else {}
            row = {
                "platform_id": platform_id,
                "platform_name": platform_name,
                "enabled": 1 if platform_id in {"doubao", "tongyi", "wenxin", "deepseek"} else 0,
                "automation_mode": "playwright-session" if config else "manual",
                "entry_url": _normalize_text(config.get("entryUrl")) if isinstance(config, dict) else "",
                "query_count": 10,
                "requires_login": 1 if platform_id in {"doubao", "tongyi", "wenxin", "chatgpt", "gemini"} else 0,
                "notes": "每个平台、核心词、查询方式默认检测 10 次。",
                "last_test_status": "",
                "last_test_message": "",
                "last_test_at": "",
                "source_json": _json_dumps(config or {"source": "built-in"}),
                "created_at": created_at,
                "updated_at": created_at,
            }
            self._insert_if_absent(connection, "detection_platforms", row, "platform_id")

        system_defaults = {
            "thresholds": {
                "section": "thresholds",
                "value": {
                    "exposure_threshold": 0.6,
                    "mention_threshold": 0.5,
                    "delivery_pass_threshold": 0.5,
                    "republish_trigger_threshold": 0.5,
                    "default_query_count": 10,
                    "max_retry_rounds": 2,
                },
                "notes": "检测达标线与复投触发条件。",
            },
            "feishu": {
                "section": "feishu",
                "value": {
                    "app_id": os.getenv("FEISHU_APP_ID", "").strip(),
                    "app_secret": os.getenv("FEISHU_APP_SECRET", "").strip(),
                    "base_token": os.getenv("FEISHU_BASE_TOKEN", "").strip(),
                    "field_key_mode": os.getenv("FEISHU_FIELD_KEY_MODE", "id").strip() or "id",
                    "dry_run_default": True,
                },
                "notes": "飞书同步凭据与默认 dry-run 设置。",
            },
            "database": {
                "section": "database",
                "value": {
                    "default_db_path": str(DEFAULT_DB_PATH.resolve()),
                    "active_db_path": str(self.db_path),
                    "backup_dir": str((WORKSPACE_ROOT / "output" / "backups").resolve()),
                },
                "notes": "SQLite 数据库路径与备份目录。",
            },
            "publishing": {
                "section": "publishing",
                "value": {
                    "default_publish_mode": os.getenv("GEO_PUBLISH_MODE", "mock").strip() or "mock",
                    "require_confirm_publish": True,
                    "allow_real_publish_without_confirm": False,
                },
                "notes": "真实发文安全开关。",
            },
        }
        for key, item in system_defaults.items():
            self._insert_if_absent(
                connection,
                "system_settings",
                {
                    "setting_key": key,
                    "section": item["section"],
                    "setting_value": _json_dumps(item["value"]),
                    "value_type": "json",
                    "is_secret": 1 if key == "feishu" else 0,
                    "notes": item["notes"],
                    "updated_at": created_at,
                },
                "setting_key",
            )

    def _setting_rows(self, connection: sqlite3.Connection, table: str, order_by: str) -> List[Dict[str, Any]]:
        rows = connection.execute(f"SELECT * FROM {table} ORDER BY {order_by}").fetchall()
        return [_row_to_dict(row) or {} for row in rows]

    def _mask_ai_provider(self, row: Dict[str, Any]) -> Dict[str, Any]:
        item = dict(row)
        api_key = item.pop("api_key", "")
        item["enabled"] = bool(item.get("enabled"))
        item["api_key_configured"] = _secret_configured(api_key)
        item["api_key_mask"] = _mask_secret(api_key)
        item["timeout_ms"] = _coerce_int(item.get("timeout_ms"), 60000)
        item["source"] = item.pop("source_json", {}) or {}
        return item

    def _mask_media_platform(self, row: Dict[str, Any]) -> Dict[str, Any]:
        item = dict(row)
        api_key = item.pop("api_key", "")
        item["enabled"] = bool(item.get("enabled"))
        item["requires_confirm"] = bool(item.get("requires_confirm"))
        item["api_key_configured"] = _secret_configured(api_key)
        item["api_key_mask"] = _mask_secret(api_key)
        item["priority"] = _coerce_int(item.get("priority"), 50)
        item["source"] = item.pop("source_json", {}) or {}
        return item

    def _mask_media_account(self, row: Dict[str, Any]) -> Dict[str, Any]:
        item = dict(row)
        item["price"] = float(item.get("price") or 0)
        item["price_known"] = bool(item.get("price_known"))
        item["enabled"] = bool(item.get("enabled"))
        return item

    def _mask_template(self, row: Dict[str, Any]) -> Dict[str, Any]:
        item = dict(row)
        item["enabled"] = bool(item.get("enabled"))
        item["default_weight"] = _coerce_int(item.get("default_weight"), 50)
        item["source"] = item.pop("source_json", {}) or {}
        return item

    def _mask_detection_platform(self, row: Dict[str, Any]) -> Dict[str, Any]:
        item = dict(row)
        item["enabled"] = bool(item.get("enabled"))
        item["requires_login"] = bool(item.get("requires_login"))
        item["query_count"] = _coerce_int(item.get("query_count"), 10)
        item["login_status"] = _normalize_text(item.get("login_status")) or "unknown"
        item["source"] = item.pop("source_json", {}) or {}
        return item

    def _mask_system_setting(self, row: Dict[str, Any]) -> Dict[str, Any]:
        key = _normalize_text(row.get("setting_key"))
        value = _json_loads(row.get("setting_value"), {})
        if key == "feishu" and isinstance(value, dict):
            masked = dict(value)
            for secret_key in ("app_secret", "base_token"):
                secret_value = masked.pop(secret_key, "")
                masked[f"{secret_key}_configured"] = _secret_configured(secret_value)
                masked[f"{secret_key}_mask"] = _mask_secret(secret_value)
            value = masked
        return {
            "setting_key": key,
            "section": _normalize_text(row.get("section")),
            "value": value,
            "value_type": _normalize_text(row.get("value_type")) or "json",
            "is_secret": bool(row.get("is_secret")),
            "notes": _normalize_text(row.get("notes")),
            "updated_at": _normalize_text(row.get("updated_at")),
        }

    def build_settings(self) -> Dict[str, Any]:
        with self._connect() as connection:
            ai_rows = self._setting_rows(connection, "ai_providers", "enabled DESC, provider_name ASC")
            template_rows = self._setting_rows(connection, "article_templates", "enabled DESC, default_weight DESC, template_name ASC")
            media_rows = self._setting_rows(connection, "media_platforms", "enabled DESC, priority DESC, platform_name ASC")
            account_rows = self._setting_rows(connection, "media_accounts", "enabled DESC, platform_id ASC, account_name ASC")
            detection_rows = self._setting_rows(connection, "detection_platforms", "enabled DESC, platform_name ASC")
            system_rows = self._setting_rows(connection, "system_settings", "section ASC, setting_key ASC")
            audit_rows = self._setting_rows(connection, "setting_audit_logs", "created_at DESC, log_id DESC")[:20]
        accounts = [self._mask_media_account(row) for row in account_rows]
        accounts_by_platform: Dict[str, List[Dict[str, Any]]] = {}
        for account in accounts:
            accounts_by_platform.setdefault(_normalize_text(account.get("platform_id")), []).append(account)
        masked_media = []
        for row in media_rows:
            item = self._mask_media_platform(row)
            item["accounts"] = accounts_by_platform.get(_normalize_text(item.get("platform_id")), [])
            masked_media.append(item)
        settings = {
            "ai_providers": [self._mask_ai_provider(row) for row in ai_rows],
            "article_templates": [self._mask_template(row) for row in template_rows],
            "media_platforms": masked_media,
            "media_accounts": accounts,
            "detection_platforms": [self._mask_detection_platform(row) for row in detection_rows],
            "system_settings": {item["setting_key"]: item for item in (self._mask_system_setting(row) for row in system_rows)},
            "audit_logs": audit_rows,
        }
        return {
            "db_path": str(self.db_path),
            "settings": settings,
            "summary": {
                "ai_enabled": len([item for item in settings["ai_providers"] if item.get("enabled")]),
                "ai_online_enabled": len([
                    item
                    for item in settings["ai_providers"]
                    if item.get("enabled")
                    and _normalize_text(item.get("provider_type")).lower() not in {"template", "template-only", "ollama"}
                ]),
                "template_enabled": len([item for item in settings["article_templates"] if item.get("enabled")]),
                "media_enabled": len([item for item in settings["media_platforms"] if item.get("enabled")]),
                "detection_enabled": len([item for item in settings["detection_platforms"] if item.get("enabled")]),
            },
        }

    def _existing_row(self, connection: sqlite3.Connection, table: str, primary_key: str, value: str) -> Dict[str, Any]:
        row = connection.execute(f"SELECT * FROM {table} WHERE {primary_key} = ?", (value,)).fetchone()
        return _row_to_dict(row) or {}

    def get_setting_row(self, table: str, primary_key: str, item_id: str) -> Dict[str, Any]:
        if table not in {"ai_providers", "media_platforms", "detection_platforms"}:
            raise RuntimeError(f"不支持读取的设置表：{table}")
        if primary_key not in {"provider_id", "platform_id"}:
            raise RuntimeError(f"不支持读取的设置主键：{primary_key}")
        with self._connect() as connection:
            return self._existing_row(connection, table, primary_key, item_id)

    def resolve_ai_provider(self, provider_id: str = "", purpose: str = "文章生成") -> Dict[str, Any]:
        requested_id = _normalize_text(provider_id)
        purpose_text = _normalize_text(purpose)
        with self._connect() as connection:
            rows = self._setting_rows(connection, "ai_providers", "enabled DESC, updated_at DESC, provider_name ASC")

        if requested_id:
            selected = next((item for item in rows if _normalize_text(item.get("provider_id")) == requested_id), None)
            if not selected:
                raise RuntimeError(f"未找到模型接口：{requested_id}")
            if not _coerce_bool(selected.get("enabled"), False):
                raise RuntimeError(f"模型接口未启用：{requested_id}")
            return selected

        remote_rows = [
            item
            for item in rows
            if _coerce_bool(item.get("enabled"), False)
            and _normalize_text(item.get("provider_type")).lower() not in {"template", "template-only", "ollama"}
        ]
        matching = [
            item
            for item in remote_rows
            if purpose_text and purpose_text in _normalize_text(item.get("default_for"))
        ]
        return (matching or remote_rows or [{}])[0]

    def get_system_setting_value(self, setting_key: str) -> Dict[str, Any]:
        with self._connect() as connection:
            row = self._existing_row(connection, "system_settings", "setting_key", setting_key)
        value = _json_loads(row.get("setting_value"), {})
        return value if isinstance(value, dict) else {}

    def update_system_setting_value(
        self,
        *,
        setting_key: str,
        section: str,
        value: Dict[str, Any],
        notes: str = "",
        action: str = "update",
        summary: str = "",
    ) -> Dict[str, Any]:
        if not setting_key:
            raise RuntimeError("缺少系统设置 key")
        if not isinstance(value, dict):
            raise RuntimeError("系统设置 value 必须是对象")
        updated_at = _now_iso()
        with self._connect() as connection:
            previous = self._existing_row(connection, "system_settings", "setting_key", setting_key)
            previous_value = _json_loads(previous.get("setting_value"), {})
            next_value = dict(previous_value if isinstance(previous_value, dict) else {})
            next_value.update(value)
            row = {
                "setting_key": setting_key,
                "section": _normalize_text(section) or _normalize_text(previous.get("section")) or setting_key,
                "setting_value": _json_dumps(next_value),
                "value_type": "json",
                "is_secret": int(previous.get("is_secret") or 0),
                "notes": _normalize_text(notes) or _normalize_text(previous.get("notes")),
                "updated_at": updated_at,
            }
            self._upsert(connection, "system_settings", row, "setting_key")
            self._log_setting_action(
                connection,
                section=row["section"],
                action=action,
                summary=summary or f"{setting_key}: {action}",
                created_at=updated_at,
            )
            connection.commit()
        return {
            "setting_key": setting_key,
            "section": section,
            "value": next_value,
            "updated_at": updated_at,
        }

    def _log_setting_action(
        self,
        connection: sqlite3.Connection,
        *,
        section: str,
        action: str,
        summary: str,
        created_at: str,
    ) -> None:
        row = {
            "log_id": _stable_token(section, action, summary, created_at, prefix="settings"),
            "section": section,
            "action": action,
            "summary": summary,
            "created_at": created_at,
        }
        self._upsert(connection, "setting_audit_logs", row, "log_id")

    def save_settings(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        updated_at = _now_iso()
        changed_sections: List[str] = []
        settings_payload = payload.get("settings") if isinstance(payload.get("settings"), dict) else payload
        with self._connect() as connection:
            for item in settings_payload.get("ai_providers", []) or []:
                if not isinstance(item, dict):
                    continue
                provider_id = _normalize_text(item.get("provider_id")) or _stable_token(item.get("provider_name"), prefix="ai")
                previous = self._existing_row(connection, "ai_providers", "provider_id", provider_id)
                row = {
                    "provider_id": provider_id,
                    "provider_name": _normalize_text(item.get("provider_name")) or _normalize_text(previous.get("provider_name")) or provider_id,
                    "provider_type": _normalize_text(item.get("provider_type")) or _normalize_text(previous.get("provider_type")) or "openai-compatible",
                    "base_url": _normalize_text(item.get("base_url")),
                    "api_key": _incoming_secret(item.get("api_key"), previous.get("api_key")),
                    "model_name": _normalize_text(item.get("model_name")),
                    "default_for": _normalize_text(item.get("default_for")) or "文章生成",
                    "enabled": 1 if _coerce_bool(item.get("enabled"), bool(previous.get("enabled", 1))) else 0,
                    "timeout_ms": max(_coerce_int(item.get("timeout_ms"), _coerce_int(previous.get("timeout_ms"), 60000)), 1000),
                    "notes": _normalize_text(item.get("notes")),
                    "last_test_status": _normalize_text(previous.get("last_test_status")),
                    "last_test_message": _normalize_text(previous.get("last_test_message")),
                    "last_test_at": _normalize_text(previous.get("last_test_at")),
                    "source_json": _json_dumps(previous.get("source_json") or previous.get("source") or {"source": "ui"}),
                    "created_at": _normalize_text(previous.get("created_at")) or updated_at,
                    "updated_at": updated_at,
                }
                self._upsert(connection, "ai_providers", row, "provider_id")
                changed_sections.append("ai")

            for item in settings_payload.get("article_templates", []) or []:
                if not isinstance(item, dict):
                    continue
                template_id = _normalize_text(item.get("template_id")) or _stable_token(item.get("template_name"), prefix="tpl")
                previous = self._existing_row(connection, "article_templates", "template_id", template_id)
                row = {
                    "template_id": template_id,
                    "template_name": _normalize_text(item.get("template_name")) or _normalize_text(previous.get("template_name")) or template_id,
                    "keyword_type": _normalize_text(item.get("keyword_type")) or "核心词",
                    "tone": _normalize_text(item.get("tone")),
                    "title_pattern": _normalize_text(item.get("title_pattern")),
                    "summary_pattern": _normalize_text(item.get("summary_pattern")),
                    "body_template": _normalize_text(item.get("body_template")),
                    "ending_template": _normalize_text(item.get("ending_template")),
                    "enabled": 1 if _coerce_bool(item.get("enabled"), bool(previous.get("enabled", 1))) else 0,
                    "default_weight": _coerce_int(item.get("default_weight"), _coerce_int(previous.get("default_weight"), 50)),
                    "notes": _normalize_text(item.get("notes")),
                    "source_json": _json_dumps(previous.get("source_json") or previous.get("source") or {"source": "ui"}),
                    "created_at": _normalize_text(previous.get("created_at")) or updated_at,
                    "updated_at": updated_at,
                }
                self._upsert(connection, "article_templates", row, "template_id")
                changed_sections.append("templates")

            for item in settings_payload.get("media_platforms", []) or []:
                if not isinstance(item, dict):
                    continue
                platform_id = _normalize_text(item.get("platform_id")) or _stable_token(item.get("platform_name"), prefix="media")
                previous = self._existing_row(connection, "media_platforms", "platform_id", platform_id)
                row = {
                    "platform_id": platform_id,
                    "platform_name": _normalize_text(item.get("platform_name")) or _normalize_text(previous.get("platform_name")) or platform_id,
                    "api_base_url": _normalize_text(item.get("api_base_url")),
                    "api_key": _incoming_secret(item.get("api_key"), previous.get("api_key")),
                    "publish_mode": _normalize_text(item.get("publish_mode")) or "mock",
                    "vendor_name": _normalize_text(item.get("vendor_name")),
                    "price_rule": _normalize_text(item.get("price_rule")),
                    "priority": _coerce_int(item.get("priority"), _coerce_int(previous.get("priority"), 50)),
                    "enabled": 1 if _coerce_bool(item.get("enabled"), bool(previous.get("enabled", 1))) else 0,
                    "requires_confirm": 1 if _coerce_bool(item.get("requires_confirm"), bool(previous.get("requires_confirm", 1))) else 0,
                    "notes": _normalize_text(item.get("notes")),
                    "last_test_status": _normalize_text(previous.get("last_test_status")),
                    "last_test_message": _normalize_text(previous.get("last_test_message")),
                    "last_test_at": _normalize_text(previous.get("last_test_at")),
                    "source_json": _json_dumps(previous.get("source_json") or previous.get("source") or {"source": "ui"}),
                    "created_at": _normalize_text(previous.get("created_at")) or updated_at,
                    "updated_at": updated_at,
                }
                self._upsert(connection, "media_platforms", row, "platform_id")
                changed_sections.append("media")

            media_accounts_payload = settings_payload.get("media_accounts", []) or []
            for platform_item in settings_payload.get("media_platforms", []) or []:
                if not isinstance(platform_item, dict):
                    continue
                nested_accounts = platform_item.get("accounts")
                if isinstance(nested_accounts, list):
                    media_accounts_payload = list(media_accounts_payload) + [
                        {**item, "platform_id": platform_item.get("platform_id")}
                        for item in nested_accounts
                        if isinstance(item, dict)
                    ]
            seen_account_ids = set()
            for item in media_accounts_payload:
                if not isinstance(item, dict):
                    continue
                account_id = _normalize_text(item.get("account_id")) or _stable_token(
                    item.get("platform_id"), item.get("account_name"), prefix="account"
                )
                if account_id in seen_account_ids:
                    continue
                seen_account_ids.add(account_id)
                platform_id = _normalize_text(item.get("platform_id"))
                if not platform_id:
                    continue
                previous = self._existing_row(connection, "media_accounts", "account_id", account_id)
                row = {
                    "account_id": account_id,
                    "platform_id": platform_id,
                    "account_name": _normalize_text(item.get("account_name")) or _normalize_text(previous.get("account_name")) or "默认账号",
                    "price": max(_coerce_float(item.get("price"), _coerce_float(previous.get("price"), 0)), 0),
                    "price_known": 1 if _coerce_bool(item.get("price_known"), bool(previous.get("price_known", 0))) else 0,
                    "enabled": 1 if _coerce_bool(item.get("enabled"), bool(previous.get("enabled", 1))) else 0,
                    "notes": _normalize_text(item.get("notes")) or _normalize_text(previous.get("notes")),
                    "created_at": _normalize_text(previous.get("created_at")) or updated_at,
                    "updated_at": updated_at,
                }
                self._upsert(connection, "media_accounts", row, "account_id")
                changed_sections.append("media")

            for item in settings_payload.get("detection_platforms", []) or []:
                if not isinstance(item, dict):
                    continue
                platform_id = _normalize_text(item.get("platform_id")) or _stable_token(item.get("platform_name"), prefix="detect")
                previous = self._existing_row(connection, "detection_platforms", "platform_id", platform_id)
                row = {
                    "platform_id": platform_id,
                    "platform_name": _normalize_text(item.get("platform_name")) or _normalize_text(previous.get("platform_name")) or platform_id,
                    "enabled": 1 if _coerce_bool(item.get("enabled"), bool(previous.get("enabled", 1))) else 0,
                    "automation_mode": _normalize_text(item.get("automation_mode")) or "manual",
                    "entry_url": _normalize_text(item.get("entry_url")),
                    "query_count": max(_coerce_int(item.get("query_count"), _coerce_int(previous.get("query_count"), 10)), 1),
                    "requires_login": 1 if _coerce_bool(item.get("requires_login"), bool(previous.get("requires_login", 0))) else 0,
                    "notes": _normalize_text(item.get("notes")),
                    "last_test_status": _normalize_text(previous.get("last_test_status")),
                    "last_test_message": _normalize_text(previous.get("last_test_message")),
                    "last_test_at": _normalize_text(previous.get("last_test_at")),
                    "source_json": _json_dumps(previous.get("source_json") or previous.get("source") or {"source": "ui"}),
                    "created_at": _normalize_text(previous.get("created_at")) or updated_at,
                    "updated_at": updated_at,
                }
                self._upsert(connection, "detection_platforms", row, "platform_id")
                changed_sections.append("detection")

            system_settings = settings_payload.get("system_settings") or {}
            if isinstance(system_settings, dict):
                for key, raw_item in system_settings.items():
                    item = raw_item.get("value") if isinstance(raw_item, dict) and "value" in raw_item else raw_item
                    if not isinstance(item, dict):
                        continue
                    previous = self._existing_row(connection, "system_settings", "setting_key", key)
                    previous_value = _json_loads(previous.get("setting_value"), {})
                    next_value = dict(previous_value if isinstance(previous_value, dict) else {})
                    next_value.update(item)
                    if key == "feishu":
                        for secret_key in ("app_secret", "base_token"):
                            next_value[secret_key] = _incoming_secret(item.get(secret_key), previous_value.get(secret_key) if isinstance(previous_value, dict) else "")
                    row = {
                        "setting_key": key,
                        "section": _normalize_text(raw_item.get("section") if isinstance(raw_item, dict) else "") or _normalize_text(previous.get("section")) or key,
                        "setting_value": _json_dumps(next_value),
                        "value_type": "json",
                        "is_secret": 1 if key == "feishu" else 0,
                        "notes": _normalize_text(raw_item.get("notes") if isinstance(raw_item, dict) else "") or _normalize_text(previous.get("notes")),
                        "updated_at": updated_at,
                    }
                    self._upsert(connection, "system_settings", row, "setting_key")
                    changed_sections.append(key)

            unique_sections = sorted(set(changed_sections))
            if unique_sections:
                self._log_setting_action(
                    connection,
                    section=",".join(unique_sections),
                    action="save",
                    summary=f"保存设置：{', '.join(unique_sections)}",
                    created_at=updated_at,
                )
            connection.commit()
        result = self.build_settings()
        result["saved_at"] = updated_at
        result["changed_sections"] = unique_sections
        return result

    def update_setting_test_status(
        self,
        *,
        table: str,
        primary_key: str,
        item_id: str,
        ok: bool,
        message: str,
    ) -> None:
        if table not in {"ai_providers", "media_platforms", "detection_platforms"}:
            raise RuntimeError(f"不支持的设置测试表：{table}")
        tested_at = _now_iso()
        with self._connect() as connection:
            connection.execute(
                f"""
                UPDATE {table}
                SET last_test_status = ?,
                    last_test_message = ?,
                    last_test_at = ?,
                    updated_at = ?
                WHERE {primary_key} = ?
                """,
                ("ok" if ok else "failed", message, tested_at, tested_at, item_id),
            )
            self._log_setting_action(
                connection,
                section=table,
                action="test",
                summary=f"{item_id}: {'ok' if ok else 'failed'}",
                created_at=tested_at,
            )
            connection.commit()

    def update_detection_login_status(self, platform_id: str, *, status: str, message: str = "") -> None:
        platform_id = _normalize_text(platform_id)
        if not platform_id:
            return
        updated_at = _now_iso()
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE detection_platforms
                SET login_status = ?, login_at = ?, login_message = ?, updated_at = ?
                WHERE platform_id = ?
                """,
                (_normalize_text(status) or "unknown", updated_at, _normalize_text(message), updated_at, platform_id),
            )
            connection.commit()

    def _queue_row(self, row: sqlite3.Row | Dict[str, Any]) -> Dict[str, Any]:
        item = _row_to_dict(row) if isinstance(row, sqlite3.Row) else dict(row)
        item = item or {}
        item["selection"] = _json_loads(item.get("selection_json"), {})
        item["article_total"] = int(item.get("article_total") or 0)
        item["total_price"] = float(item.get("total_price") or 0)
        item["completed_count"] = int(item.get("completed_count") or 0)
        item["failed_count"] = int(item.get("failed_count") or 0)
        item.pop("selection_json", None)
        return item

    def _queue_item_row(self, row: sqlite3.Row | Dict[str, Any]) -> Dict[str, Any]:
        item = _row_to_dict(row) if isinstance(row, sqlite3.Row) else dict(row)
        item = item or {}
        item["price_known"] = bool(item.get("price_known"))
        item["unit_price"] = float(item.get("unit_price") or 0)
        item["quality_score"] = float(item.get("quality_score") or 0)
        item["competitor_ids"] = _json_loads(item.get("competitor_ids_json"), [])
        item.pop("competitor_ids_json", None)
        return item

    def _apply_queue_publish_summary(self, connection: sqlite3.Connection, queue: Dict[str, Any]) -> None:
        rows = connection.execute(
            """
            SELECT pt.status, COUNT(*) AS count
            FROM article_queue_items qi
            JOIN publish_tasks pt ON pt.publish_task_id = qi.publish_task_id
            WHERE qi.queue_id = ?
            GROUP BY pt.status
            """,
            (_normalize_text(queue.get("queue_id")),),
        ).fetchall()
        counts = {_normalize_text(row["status"]): int(row["count"] or 0) for row in rows}
        total = sum(counts.values())
        published = sum(counts.get(status, 0) for status in ("已发布", "发布完成"))
        publishing = counts.get("发布中", 0)
        failed = counts.get("发布失败", 0)
        pending = sum(counts.get(status, 0) for status in ("待发布", "待补发", "已阻断"))
        if not total:
            status = "未生成"
        elif published == total:
            status = "已发布"
        elif publishing:
            status = "发布中"
        elif failed and published:
            status = "部分失败"
        elif failed:
            status = "发布失败"
        else:
            status = "待发布"
        queue.update(
            {
                "publish_total": total,
                "published_count": published,
                "publishing_count": publishing,
                "publish_pending_count": pending,
                "publish_failed_count": failed,
                "publish_status": status,
            }
        )

    def list_article_queues(self, project_id: str) -> List[Dict[str, Any]]:
        project_id = _normalize_text(project_id)
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM article_queues WHERE project_id = ? ORDER BY sequence_no DESC, created_at DESC",
                (project_id,),
            ).fetchall()
            result = [self._queue_row(row) for row in rows]
            for item in result:
                self._apply_queue_publish_summary(connection, item)
                media_rows = connection.execute(
                    "SELECT DISTINCT media_name FROM article_queue_items WHERE queue_id = ? ORDER BY media_name ASC",
                    (item["queue_id"],),
                ).fetchall()
                item["media_names"] = [str(row["media_name"]) for row in media_rows if row["media_name"]]
                item["item_count"] = int(connection.execute(
                    "SELECT COUNT(*) FROM article_queue_items WHERE queue_id = ?", (item["queue_id"],)
                ).fetchone()[0])
        return result

    def get_article_queue(self, queue_id: str) -> Dict[str, Any]:
        queue_id = _normalize_text(queue_id)
        with self._connect() as connection:
            queue = connection.execute("SELECT * FROM article_queues WHERE queue_id = ?", (queue_id,)).fetchone()
            if queue is None:
                raise RuntimeError(f"未找到 queue_id={queue_id} 对应的队列。")
            items = connection.execute(
                """
                SELECT qi.*, at.summary AS article_summary, at.body_markdown AS article_body,
                       at.generation_model AS article_generation_model,
                       pt.status AS publish_status, pt.publish_url AS publish_task_url,
                       pt.failure_reason AS publish_failure_reason, pt.published_at,
                       pt.channel_name AS publish_channel_name, pt.platform_key AS publish_platform_key,
                       pt.publication_mode
                FROM article_queue_items qi
                LEFT JOIN article_tasks at ON at.article_task_id = qi.article_task_id
                LEFT JOIN publish_tasks pt ON pt.publish_task_id = qi.publish_task_id
                WHERE qi.queue_id = ?
                ORDER BY qi.sort_order ASC, qi.queue_item_id ASC
                """,
                (queue_id,),
            ).fetchall()
        result = self._queue_row(queue)
        result["items"] = [self._queue_item_row(item) for item in items]
        result["media_names"] = sorted({item["media_name"] for item in result["items"] if item.get("media_name")})
        with self._connect() as connection:
            self._apply_queue_publish_summary(connection, result)
        return result

    def save_article_content(self, queue_id: str, article_task_id: str, body_markdown: str) -> Dict[str, Any]:
        queue_id = _normalize_text(queue_id)
        article_task_id = _normalize_text(article_task_id)
        body_markdown = str(body_markdown or "").strip()
        if not body_markdown:
            raise RuntimeError("文章正文不能为空。")
        updated_at = _now_iso()
        with self._connect() as connection:
            queue_item = connection.execute(
                "SELECT queue_item_id FROM article_queue_items WHERE queue_id = ? AND article_task_id = ?",
                (queue_id, article_task_id),
            ).fetchone()
            article = connection.execute(
                "SELECT title, summary FROM article_tasks WHERE article_task_id = ?",
                (article_task_id,),
            ).fetchone()
            if queue_item is None or article is None:
                raise RuntimeError("没有找到该队列中的文章，无法保存。")
            next_version = int(connection.execute(
                "SELECT COALESCE(MAX(version_no), 0) + 1 FROM article_versions WHERE article_task_id = ?",
                (article_task_id,),
            ).fetchone()[0])
            connection.execute(
                """
                INSERT INTO article_versions (
                    version_id, article_task_id, version_no, version_type,
                    title, summary, body_markdown, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"{article_task_id}-v{next_version:02d}",
                    article_task_id,
                    next_version,
                    "manual_edit",
                    _extract_markdown_title(body_markdown) or _normalize_text(article["title"]),
                    _normalize_text(article["summary"]),
                    body_markdown,
                    updated_at,
                ),
            )
            connection.execute(
                """
                UPDATE article_tasks
                SET title = ?, body_markdown = ?, status = '待发布', review_json = '{}',
                    local_review_json = '{}', llm_review_json = '{}', updated_at = ?
                WHERE article_task_id = ?
                """,
                (_extract_markdown_title(body_markdown) or _normalize_text(article["title"]), body_markdown, updated_at, article_task_id),
            )
            connection.execute(
                """
                UPDATE publish_tasks SET title = ?, body_markdown = ?, updated_at = ?
                WHERE article_task_id = ? AND status NOT IN ('发布完成', '已发布')
                """,
                (_extract_markdown_title(body_markdown) or _normalize_text(article["title"]), body_markdown, updated_at, article_task_id),
            )
            connection.execute(
                """
                UPDATE article_queue_items
                SET title = ?, quality_status = '待复检', quality_score = 0, updated_at = ?
                WHERE queue_id = ? AND article_task_id = ?
                """,
                (_extract_markdown_title(body_markdown) or _normalize_text(article["title"]), updated_at, queue_id, article_task_id),
            )
            connection.commit()
        return self.get_article_queue(queue_id)

    def create_article_queue(self, *, project_id: str, selections: Dict[str, Any]) -> Dict[str, Any]:
        project_id = _normalize_text(project_id)
        keyword_ids = _normalize_text_list(selections.get("keyword_ids"))
        template_ids = _normalize_text_list(selections.get("template_ids"))
        account_ids = _normalize_text_list(selections.get("media_account_ids"))
        competitor_ids = _normalize_text_list(selections.get("competitor_ids"))
        generation_provider_id = _normalize_text(selections.get("generation_provider_id"))
        generation_model_name = _normalize_text(selections.get("generation_model_name"))
        if not keyword_ids or not template_ids or not account_ids:
            raise RuntimeError("至少选择一个关键词、模板和媒介账号。")
        created_at = _now_iso()
        with self._connect() as connection:
            project = connection.execute("SELECT * FROM projects WHERE project_id = ?", (project_id,)).fetchone()
            if project is None:
                raise RuntimeError(f"未找到 project_id={project_id} 对应的项目。")
            keywords = {
                str(row["keyword_id"]): _row_to_dict(row) or {}
                for row in connection.execute(
                    f"SELECT * FROM keywords WHERE project_id = ? AND keyword_id IN ({','.join('?' for _ in keyword_ids)}) ORDER BY priority ASC, keyword_id ASC",
                    [project_id, *keyword_ids],
                ).fetchall()
            }
            templates = {
                str(row["template_id"]): _row_to_dict(row) or {}
                for row in connection.execute(
                    f"SELECT * FROM article_templates WHERE template_id IN ({','.join('?' for _ in template_ids)})",
                    template_ids,
                ).fetchall()
            }
            accounts = {
                str(row["account_id"]): _row_to_dict(row) or {}
                for row in connection.execute(
                    f"""
                    SELECT ma.*, mp.platform_name
                    FROM media_accounts ma
                    JOIN media_platforms mp ON mp.platform_id = ma.platform_id
                    WHERE ma.account_id IN ({','.join('?' for _ in account_ids)})
                    """,
                    account_ids,
                ).fetchall()
            }
            if len(keywords) != len(keyword_ids) or len(templates) != len(template_ids) or len(accounts) != len(account_ids):
                raise RuntimeError("队列选择中存在已删除或未启用的选项，请刷新后重试。")
            sequence_no = int(connection.execute(
                "SELECT COALESCE(MAX(sequence_no), 0) + 1 FROM article_queues WHERE project_id = ?", (project_id,)
            ).fetchone()[0])
            item_count = len(keyword_ids) * len(template_ids) * len(account_ids)
            total_price = sum(float(accounts[account_id].get("price") or 0) for account_id in account_ids) * len(keyword_ids) * len(template_ids)
            queue_id = _stable_token(project_id, created_at, sequence_no, _json_dumps(selections), prefix="queue")
            queue_name = f"队列 {sequence_no} · {item_count}篇 · ¥{total_price:.2f} · {created_at[:16]}"
            selection = {
                "keyword_ids": keyword_ids,
                "template_ids": template_ids,
                "media_account_ids": account_ids,
                "competitor_ids": competitor_ids,
                "generation_provider_id": generation_provider_id,
                "generation_model_name": generation_model_name,
                "combination_rule": "关键词 × 模板 × 媒介账号",
            }
            queue_row = {
                "queue_id": queue_id,
                "project_id": project_id,
                "queue_name": queue_name,
                "sequence_no": sequence_no,
                "status": "待运行",
                "selection_json": _json_dumps(selection),
                "generation_provider_id": generation_provider_id,
                "generation_model_name": generation_model_name,
                "article_total": item_count,
                "total_price": total_price,
                "completed_count": 0,
                "failed_count": 0,
                "created_at": created_at,
                "updated_at": created_at,
            }
            self._upsert(connection, "article_queues", queue_row, "queue_id")
            sort_order = 0
            for keyword_id in keyword_ids:
                for template_id in template_ids:
                    for account_id in account_ids:
                        sort_order += 1
                        keyword = keywords[keyword_id]
                        template = templates[template_id]
                        account = accounts[account_id]
                        item_row = {
                            "queue_item_id": f"{queue_id}-item-{sort_order:04d}",
                            "queue_id": queue_id,
                            "project_id": project_id,
                            "sort_order": sort_order,
                            "keyword_id": keyword_id,
                            "keyword": _normalize_text(keyword.get("keyword")),
                            "template_id": template_id,
                            "template_name": _normalize_text(template.get("template_name")),
                            "media_account_id": account_id,
                            "media_platform_id": _normalize_text(account.get("platform_id")),
                            "media_name": _normalize_text(account.get("platform_name")),
                            "account_name": _normalize_text(account.get("account_name")),
                            "unit_price": float(account.get("price") or 0),
                            "price_known": 1 if account.get("price_known") else 0,
                            "competitor_ids_json": _json_dumps(competitor_ids),
                            "status": "待生成",
                            "created_at": created_at,
                            "updated_at": created_at,
                        }
                        self._upsert(connection, "article_queue_items", item_row, "queue_item_id")
            connection.commit()
        return self.get_article_queue(queue_id)

    def delete_article_queue(self, queue_id: str) -> Dict[str, Any]:
        queue_id = _normalize_text(queue_id)
        with self._connect() as connection:
            queue = connection.execute("SELECT * FROM article_queues WHERE queue_id = ?", (queue_id,)).fetchone()
            if queue is None:
                raise RuntimeError(f"未找到 queue_id={queue_id} 对应的队列。")
            if _normalize_text(queue["status"]) == "运行中":
                raise RuntimeError("队列运行中，不能删除。")
            item_rows = connection.execute("SELECT article_task_id, publish_task_id FROM article_queue_items WHERE queue_id = ?", (queue_id,)).fetchall()
            publish_ids = [str(row["publish_task_id"]) for row in item_rows if row["publish_task_id"]]
            article_ids = [str(row["article_task_id"]) for row in item_rows if row["article_task_id"]]
            if publish_ids:
                connection.execute(f"DELETE FROM publish_receipts WHERE publish_task_id IN ({','.join('?' for _ in publish_ids)})", publish_ids)
                connection.execute(f"DELETE FROM publish_tasks WHERE publish_task_id IN ({','.join('?' for _ in publish_ids)})", publish_ids)
            if article_ids:
                connection.execute(f"DELETE FROM article_quality_checks WHERE article_task_id IN ({','.join('?' for _ in article_ids)})", article_ids)
                connection.execute(f"DELETE FROM article_versions WHERE article_task_id IN ({','.join('?' for _ in article_ids)})", article_ids)
                connection.execute(f"DELETE FROM article_tasks WHERE article_task_id IN ({','.join('?' for _ in article_ids)})", article_ids)
            connection.execute("DELETE FROM article_queue_items WHERE queue_id = ?", (queue_id,))
            connection.execute("DELETE FROM article_queues WHERE queue_id = ?", (queue_id,))
            connection.commit()
        return {"queue_id": queue_id, "deleted": True}

    def publish_article_queue(self, queue_id: str) -> Dict[str, Any]:
        queue_id = _normalize_text(queue_id)
        if not queue_id:
            raise RuntimeError("缺少 queue_id，无法发布队列。")
        with self._connect() as connection:
            queue = connection.execute(
                "SELECT project_id FROM article_queues WHERE queue_id = ?",
                (queue_id,),
            ).fetchone()
            if queue is None:
                raise RuntimeError(f"未找到 queue_id={queue_id} 对应的队列。")
            publish_rows = connection.execute(
                """
                SELECT DISTINCT publish_task_id
                FROM article_queue_items
                WHERE queue_id = ? AND publish_task_id IS NOT NULL AND publish_task_id != ''
                """,
                (queue_id,),
            ).fetchall()
        publish_task_ids = [_normalize_text(row["publish_task_id"]) for row in publish_rows]
        if not publish_task_ids:
            raise RuntimeError("该队列还没有可发布的文章任务，请先完成文章生成。")
        project_id = _normalize_text(queue["project_id"])
        retry_at = _now_iso()
        with self._connect() as connection:
            placeholders = ", ".join("?" for _ in publish_task_ids)
            connection.execute(
                f"UPDATE publish_tasks SET status = '待发布', failure_reason = NULL, updated_at = ? WHERE project_id = ? AND publish_task_id IN ({placeholders}) AND status = '发布失败'",
                [retry_at, project_id, *publish_task_ids],
            )
            connection.commit()
        result = self.publish_pending_tasks(
            project_id=project_id,
            publish_task_ids=publish_task_ids,
        )
        result["queue_id"] = queue_id
        result["queue"] = self.get_article_queue(queue_id)
        return result

    def mark_article_queue_running(self, queue_id: str) -> Dict[str, Any]:
        queue_id = _normalize_text(queue_id)
        updated_at = _now_iso()
        with self._connect() as connection:
            connection.execute("UPDATE article_queues SET status = ?, updated_at = ? WHERE queue_id = ?", ("运行中", updated_at, queue_id))
            connection.execute("UPDATE article_queue_items SET status = ?, updated_at = ? WHERE queue_id = ? AND status IN ('待生成', '失败')", ("生成中", updated_at, queue_id))
            connection.commit()
        return self.get_article_queue(queue_id)

    def link_article_queue_items(self, queue_id: str, links: Dict[str, Dict[str, str]]) -> None:
        updated_at = _now_iso()
        with self._connect() as connection:
            for queue_item_id, link in links.items():
                connection.execute(
                    """
                    UPDATE article_queue_items
                    SET article_task_id = ?, publish_task_id = ?, updated_at = ?
                    WHERE queue_id = ? AND queue_item_id = ?
                    """,
                    (
                        _normalize_text(link.get("article_task_id")),
                        _normalize_text(link.get("publish_task_id")),
                        updated_at,
                        _normalize_text(queue_id),
                        _normalize_text(queue_item_id),
                    ),
                )
            connection.commit()

    def update_article_queue_progress(
        self,
        queue_id: str,
        article_task_id: str,
        *,
        status: str,
        title: str = "",
        quality_status: str = "",
        quality_score: float = 0.0,
    ) -> None:
        updated_at = _now_iso()
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE article_queue_items
                SET status = ?, title = COALESCE(NULLIF(?, ''), title),
                    quality_status = COALESCE(NULLIF(?, ''), quality_status),
                    quality_score = CASE WHEN ? > 0 THEN ? ELSE quality_score END,
                    updated_at = ?
                WHERE queue_id = ? AND article_task_id = ?
                """,
                (
                    _normalize_text(status),
                    _normalize_text(title),
                    _normalize_text(quality_status),
                    float(quality_score or 0),
                    float(quality_score or 0),
                    updated_at,
                    _normalize_text(queue_id),
                    _normalize_text(article_task_id),
                ),
            )
            counts = connection.execute(
                """
                SELECT
                    SUM(CASE WHEN status = '生成完成' THEN 1 ELSE 0 END) AS completed,
                    SUM(CASE WHEN status = '失败' THEN 1 ELSE 0 END) AS failed
                FROM article_queue_items WHERE queue_id = ?
                """,
                (_normalize_text(queue_id),),
            ).fetchone()
            connection.execute(
                """
                UPDATE article_queues
                SET completed_count = ?, failed_count = ?, updated_at = ?
                WHERE queue_id = ?
                """,
                (
                    int(counts["completed"] or 0),
                    int(counts["failed"] or 0),
                    updated_at,
                    _normalize_text(queue_id),
                ),
            )
            connection.commit()

    def finalize_article_queue(self, queue_id: str, *, error_message: str = "") -> Dict[str, Any]:
        queue_id = _normalize_text(queue_id)
        updated_at = _now_iso()
        with self._connect() as connection:
            item_rows = connection.execute("SELECT * FROM article_queue_items WHERE queue_id = ?", (queue_id,)).fetchall()
            completed = 0
            failed = 0
            for row in item_rows:
                item_id = _normalize_text(row["queue_item_id"])
                article_id = _normalize_text(row["article_task_id"])
                publish_id = _normalize_text(row["publish_task_id"])
                article = connection.execute("SELECT title, status, review_json, local_review_json, llm_review_json FROM article_tasks WHERE article_task_id = ?", (article_id,)).fetchone() if article_id else None
                publish = connection.execute("SELECT publish_url, status FROM publish_tasks WHERE publish_task_id = ?", (publish_id,)).fetchone() if publish_id else None
                status = "生成完成" if article else "失败"
                if article and "失败" in _normalize_text(article["status"]):
                    status = "失败"
                if status == "失败":
                    failed += 1
                else:
                    completed += 1
                quality_status = "未检测"
                quality_score = 0.0
                if article:
                    reviews = [
                        _json_loads(article["review_json"], {}),
                        _json_loads(article["local_review_json"], {}),
                        _json_loads(article["llm_review_json"], {}),
                    ]
                    review = next((item for item in reviews if isinstance(item, dict) and item), {})
                    try:
                        quality_score = float(review.get("score") or review.get("local_score") or 0)
                    except (TypeError, ValueError):
                        quality_score = 0.0
                    if 0 < quality_score <= 1:
                        quality_score *= 100
                    quality_status = "通过" if review.get("pass") and quality_score >= 60 else "需复查"
                connection.execute(
                    """
                    UPDATE article_queue_items
                    SET status = ?, title = ?, publish_url = ?, quality_status = ?, quality_score = ?, error_message = ?, updated_at = ?
                    WHERE queue_item_id = ?
                    """,
                    (status, _normalize_text(article["title"]) if article else None, _normalize_text(publish["publish_url"]) if publish else None, quality_status, quality_score, error_message if not article else None, updated_at, item_id),
                )
            status = "失败" if failed and not completed else "部分失败" if failed else "生成完成"
            connection.execute(
                "UPDATE article_queues SET status = ?, completed_count = ?, failed_count = ?, updated_at = ? WHERE queue_id = ?",
                (status, completed, failed, updated_at, queue_id),
            )
            connection.commit()
        return self.get_article_queue(queue_id)

    def log_job_run(
        self,
        *,
        job_name: str,
        project_id: str = "",
        status: str,
        started_at: str,
        input_payload: Dict[str, Any],
        output_payload: Dict[str, Any],
        idempotency_key: str = "",
        attempt: int = 1,
        error_code: str = "",
        error_text: str = "",
        error_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        finished_at = _now_iso()
        computed_idempotency_key = idempotency_key or _stable_token(
            job_name,
            project_id or "global",
            _json_dumps(input_payload),
            prefix="idem",
        )
        stable_key = computed_idempotency_key or started_at
        job_run_id = _stable_token(job_name, project_id or "global", stable_key, attempt, prefix="job")
        normalized_error = None
        if error_text or error_payload:
            normalized_error = _normalize_error_payload(
                error_payload or error_text,
                error_code=error_code,
                context={
                    "job_name": job_name,
                    "project_id": project_id,
                    "idempotency_key": computed_idempotency_key,
                    "attempt": attempt,
                },
            )
        row = {
            "job_run_id": job_run_id,
            "job_name": job_name,
            "project_id": project_id or None,
            "idempotency_key": computed_idempotency_key,
            "attempt": int(attempt or 1),
            "status": status,
            "started_at": started_at,
            "finished_at": finished_at,
            "duration_ms": _duration_ms(started_at, finished_at),
            "input_json": _json_dumps(input_payload),
            "output_json": _json_dumps(output_payload),
            "error_code": (normalized_error or {}).get("error_code") or error_code or None,
            "error_text": (normalized_error or {}).get("error_message") or error_text or None,
            "error_json": _json_dumps(normalized_error or {}),
        }
        with self._connect() as connection:
            self._upsert(connection, "job_runs", row, "job_run_id")
            connection.commit()
        return {
            "job_run_id": job_run_id,
            "started_at": started_at,
            "finished_at": finished_at,
            "status": status,
            "idempotency_key": computed_idempotency_key,
            "attempt": int(attempt or 1),
        }

    def record_task_error(
        self,
        *,
        job_name: str,
        project_id: str = "",
        job_run_id: str = "",
        entity_type: str = "",
        entity_id: str = "",
        severity: str = "error",
        error: Any,
        error_code: str = "",
        retryable: bool = False,
        next_action: str = "",
        status: str = "open",
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        created_at = _now_iso()
        payload = _normalize_error_payload(
            error,
            error_code=error_code,
            retryable=retryable,
            next_action=next_action,
            context=context,
        )
        row = self._build_task_error_row(
            job_name=job_name,
            project_id=project_id,
            job_run_id=job_run_id,
            entity_type=entity_type,
            entity_id=entity_id,
            severity=severity,
            payload=payload,
            status=status,
            created_at=created_at,
        )
        with self._connect() as connection:
            self._upsert(connection, "task_errors", row, "error_id")
            connection.commit()
        return {
            "error_id": row["error_id"],
            "job_run_id": job_run_id,
            "project_id": project_id,
            "error_code": payload["error_code"],
            "error_message": payload["error_message"],
            "retryable": bool(payload.get("retryable")),
            "status": row["status"],
        }

    def _build_task_error_row(
        self,
        *,
        job_name: str,
        project_id: str,
        job_run_id: str,
        entity_type: str,
        entity_id: str,
        severity: str,
        payload: Dict[str, Any],
        status: str,
        created_at: str,
    ) -> Dict[str, Any]:
        error_id = _stable_token(
            job_run_id or job_name,
            project_id,
            entity_type,
            entity_id,
            payload["error_code"],
            created_at,
            prefix="err",
        )
        return {
            "error_id": error_id,
            "job_run_id": job_run_id or None,
            "job_name": job_name,
            "project_id": project_id or None,
            "entity_type": entity_type or None,
            "entity_id": entity_id or None,
            "severity": _normalize_text(severity) or "error",
            "error_code": payload["error_code"],
            "error_message": payload["error_message"],
            "error_json": _json_dumps(payload),
            "status": _normalize_text(status) or "open",
            "retryable": 1 if payload.get("retryable") else 0,
            "next_action": _normalize_text(payload.get("next_action")) or None,
            "created_at": created_at,
            "resolved_at": None,
        }

    def _record_task_error_in_connection(
        self,
        connection: sqlite3.Connection,
        *,
        job_name: str,
        project_id: str,
        entity_type: str,
        entity_id: str,
        error: Any,
        error_code: str,
        retryable: bool,
        next_action: str,
        context: Optional[Dict[str, Any]] = None,
        severity: str = "error",
        status: str = "open",
        created_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        created_at = _normalize_text(created_at) or _now_iso()
        payload = _normalize_error_payload(
            error,
            error_code=error_code,
            retryable=retryable,
            next_action=next_action,
            context=context,
        )
        row = self._build_task_error_row(
            job_name=job_name,
            project_id=project_id,
            job_run_id="",
            entity_type=entity_type,
            entity_id=entity_id,
            severity=severity,
            payload=payload,
            status=status,
            created_at=created_at,
        )
        self._upsert(connection, "task_errors", row, "error_id")
        return {
            "error_id": row["error_id"],
            "error_code": payload["error_code"],
            "error_message": payload["error_message"],
        }

    def _record_task_state_event(
        self,
        connection: sqlite3.Connection,
        *,
        project_id: str,
        entity_type: str,
        entity_id: str,
        from_status: str,
        to_status: str,
        reason: str,
        actor: str = "system",
        metadata: Optional[Dict[str, Any]] = None,
        created_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        created_at = _normalize_text(created_at) or _now_iso()
        event_id = _stable_token(
            project_id,
            entity_type,
            entity_id,
            from_status,
            to_status,
            reason,
            created_at,
            prefix="state",
        )
        row = {
            "event_id": event_id,
            "project_id": project_id or None,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "from_status": from_status or None,
            "to_status": to_status,
            "reason": reason,
            "actor": actor,
            "job_run_id": None,
            "metadata_json": _json_dumps(metadata or {}),
            "created_at": created_at,
        }
        self._upsert(connection, "task_state_events", row, "event_id")
        return row

    def list_task_errors(
        self,
        *,
        project_id: str = "",
        status: str = "open",
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        conditions: List[str] = []
        params: List[Any] = []
        if project_id:
            conditions.append("project_id = ?")
            params.append(project_id)
        if status and status != "all":
            conditions.append("status = ?")
            params.append(status)
        where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT *
                FROM task_errors
                {where_sql}
                ORDER BY created_at DESC, error_id DESC
                LIMIT ?
                """,
                (*params, max(int(limit or 20), 1)),
            ).fetchall()
        result: List[Dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["error"] = _json_loads(item.get("error_json"), {})
            item["retryable"] = bool(item.get("retryable"))
            result.append(item)
        return result

    def update_task_error_status(
        self,
        *,
        error_id: str,
        status: str,
        next_action: str = "",
    ) -> Dict[str, Any]:
        normalized_error_id = _normalize_text(error_id)
        normalized_status = _normalize_text(status) or "resolved"
        if not normalized_error_id:
            raise RuntimeError("缺少 error_id。")
        resolved_at = _now_iso() if normalized_status in {"resolved", "ignored", "closed", "已处理", "已忽略"} else None
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM task_errors WHERE error_id = ?",
                (normalized_error_id,),
            ).fetchone()
            if row is None:
                raise RuntimeError(f"未找到 error_id={normalized_error_id} 对应的错误记录。")
            connection.execute(
                """
                UPDATE task_errors
                SET status = ?,
                    next_action = COALESCE(NULLIF(?, ''), next_action),
                    resolved_at = ?
                WHERE error_id = ?
                """,
                (normalized_status, _normalize_text(next_action), resolved_at, normalized_error_id),
            )
            connection.commit()
        return {
            "error_id": normalized_error_id,
            "status": normalized_status,
            "resolved_at": resolved_at,
        }

    def retry_task_error(self, *, error_id: str) -> Dict[str, Any]:
        normalized_error_id = _normalize_text(error_id)
        if not normalized_error_id:
            raise RuntimeError("缺少 error_id。")
        retried_at = _now_iso()
        with self._connect() as connection:
            error_row = connection.execute(
                "SELECT * FROM task_errors WHERE error_id = ?",
                (normalized_error_id,),
            ).fetchone()
            if error_row is None:
                raise RuntimeError(f"未找到 error_id={normalized_error_id} 对应的错误记录。")

            entity_type = _normalize_text(error_row["entity_type"])
            entity_id = _normalize_text(error_row["entity_id"])
            project_id = _normalize_text(error_row["project_id"])
            if entity_type == "publish_task":
                task_row = connection.execute(
                    "SELECT * FROM publish_tasks WHERE publish_task_id = ?",
                    (entity_id,),
                ).fetchone()
                if task_row is None:
                    raise RuntimeError(f"未找到 publish_task_id={entity_id} 对应的发文任务。")
                from_status = _normalize_text(task_row["status"])
                target_status = "待补发" if int(task_row["is_republish"] or 0) else "待发布"
                connection.execute(
                    """
                    UPDATE publish_tasks
                    SET status = ?,
                        failure_reason = NULL,
                        updated_at = ?
                    WHERE publish_task_id = ?
                    """,
                    (target_status, retried_at, entity_id),
                )
                connection.execute(
                    """
                    UPDATE article_tasks
                    SET status = ?,
                        updated_at = ?
                    WHERE article_task_id = ?
                    """,
                    (target_status, retried_at, _normalize_text(task_row["article_task_id"])),
                )
                self._record_task_state_event(
                    connection,
                    project_id=project_id,
                    entity_type="publish_task",
                    entity_id=entity_id,
                    from_status=from_status,
                    to_status=target_status,
                    reason="retry_queued",
                    metadata={"error_id": normalized_error_id},
                    created_at=retried_at,
                )
                next_action = "已重新排入发布队列。"
            elif entity_type == "detection_task":
                task_row = connection.execute(
                    "SELECT * FROM detection_tasks WHERE detection_task_id = ?",
                    (entity_id,),
                ).fetchone()
                if task_row is None:
                    raise RuntimeError(f"未找到 detection_task_id={entity_id} 对应的检测任务。")
                from_status = _normalize_text(task_row["status"])
                target_status = "待检测"
                connection.execute(
                    """
                    UPDATE detection_tasks
                    SET status = ?,
                        updated_at = ?
                    WHERE detection_task_id = ?
                    """,
                    (target_status, retried_at, entity_id),
                )
                self._record_task_state_event(
                    connection,
                    project_id=project_id,
                    entity_type="detection_task",
                    entity_id=entity_id,
                    from_status=from_status,
                    to_status=target_status,
                    reason="retry_queued",
                    metadata={"error_id": normalized_error_id},
                    created_at=retried_at,
                )
                next_action = "已重新排入检测队列。"
            else:
                raise RuntimeError(f"当前错误类型不支持自动重试：{entity_type or 'unknown'}。")

            connection.execute(
                """
                UPDATE task_errors
                SET status = ?,
                    next_action = ?,
                    resolved_at = ?
                WHERE error_id = ?
                """,
                ("retrying", next_action, retried_at, normalized_error_id),
            )
            if project_id:
                self._refresh_project_rollups(connection, project_id)
            connection.commit()

        return {
            "error_id": normalized_error_id,
            "project_id": project_id,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "status": "retrying",
            "next_action": next_action,
            "retried_at": retried_at,
        }

    def list_task_state_events(
        self,
        *,
        project_id: str = "",
        entity_type: str = "",
        entity_id: str = "",
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        conditions: List[str] = []
        params: List[Any] = []
        if project_id:
            conditions.append("project_id = ?")
            params.append(project_id)
        if entity_type:
            conditions.append("entity_type = ?")
            params.append(entity_type)
        if entity_id:
            conditions.append("entity_id = ?")
            params.append(entity_id)
        where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT *
                FROM task_state_events
                {where_sql}
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (*params, max(int(limit or 50), 1)),
            ).fetchall()
        result: List[Dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["metadata"] = _json_loads(item.get("metadata_json"), {})
            result.append(item)
        return result

    def persist_campaign_package(
        self,
        campaign: Dict[str, Any],
        *,
        output_dir: Optional[str | Path] = None,
    ) -> Dict[str, Any]:
        generated_at = _normalize_text(campaign.get("generated_at")) or now_text()
        intake = dict(campaign.get("input", {}))
        bootstrap = dict(campaign.get("bootstrap", {}))
        project_payload = dict(bootstrap.get("project", {}))
        if not project_payload:
            raise RuntimeError("campaign_package 缺少 bootstrap.project，无法落库。")

        project_id = _normalize_text(project_payload.get("project_id"))
        company_id = _stable_token(
            intake.get("company_entity") or intake.get("customer_name"),
            intake.get("brand_name"),
            prefix="company",
        )
        package_type = _derive_package_type(intake)
        start_date = generated_at
        end_date = _plus_days(start_date, int(project_payload.get("delivery_cycle_days") or 30))
        company_name = _company_name_from_input(intake)
        profile_id = _stable_token(company_id, project_id, prefix="profile")
        profile_name = f"{company_name}主档"
        output_dir_text = _normalize_text(output_dir or campaign.get("output_dir"))
        strategy_snapshot_id = _normalize_text(intake.get("strategy_snapshot_id")) or _stable_token(
            project_id, generated_at, prefix="strategy"
        )
        strategy_snapshot = {
            "strategy_snapshot_id": strategy_snapshot_id,
            "optimization_directions": intake.get("optimization_directions", []),
            "brand_facts": bootstrap.get("brand_facts", []),
            "structured_brand_facts": intake.get("structured_brand_facts", []),
            "competitor_profiles": intake.get("competitor_profiles", []),
            "competitor_terms": intake.get("competitor_terms", []),
            "selected_media_platforms": intake.get("selected_media_platforms", []),
            "content_plan": intake.get("content_plan", {}),
        }

        with self._connect() as connection:
            company_row = {
                "company_id": company_id,
                "company_name": company_name,
                "brand_name": _normalize_text(intake.get("brand_name")),
                "package_type": package_type,
                "status": "待发布",
                "expire_at": end_date,
                "overall_visibility": 0.0,
                "doubao_visibility": 0.0,
                "qianwen_visibility": 0.0,
                "deepseek_visibility": 0.0,
                "yuanbao_visibility": 0.0,
                "baidu_visibility": 0.0,
                "latest_task_name": "run-local-campaign",
                "latest_task_at": generated_at,
                "latest_detection_at": None,
                "latest_detection_batch": None,
                "latest_article_publish_at": None,
                "active_project_id": project_id,
                "source_intake_id": _normalize_text(intake.get("intake_id")),
                "notes": _normalize_text(intake.get("notes")),
                "created_at": generated_at,
                "updated_at": generated_at,
            }
            self._upsert(connection, "companies", company_row, "company_id")

            project_row = {
                "project_id": project_id,
                "company_id": company_id,
                "run_id": _normalize_text(campaign.get("run_id")),
                "intake_id": _normalize_text(intake.get("intake_id")),
                "source_record_id": _normalize_text(intake.get("source_record_id")),
                "project_name": _normalize_text(project_payload.get("project_name")),
                "customer_name": _normalize_text(project_payload.get("customer_name")),
                "brand_name": _normalize_text(project_payload.get("brand_name")),
                "product_or_service": _normalize_text(project_payload.get("product_or_service")),
                "company_entity": _normalize_text(project_payload.get("company_entity")),
                "website": _normalize_text(intake.get("website")),
                "contact_name": _normalize_text(intake.get("contact_name")),
                "contact_phone": _normalize_text(intake.get("contact_phone")),
                "package_type": package_type,
                "delivery_cycle_days": int(project_payload.get("delivery_cycle_days") or 30),
                "exposure_threshold": float(project_payload.get("exposure_threshold") or 0.6),
                "mention_threshold": float(project_payload.get("mention_threshold") or 0.5),
                "status": "待发布",
                "current_stage": "生成完成",
                "start_date": start_date,
                "end_date": end_date,
                "regions_json": _json_dumps(project_payload.get("regions", [])),
                "target_platforms_json": _json_dumps(project_payload.get("target_platforms", [])),
                "notes": _normalize_text(intake.get("notes")),
                "output_dir": output_dir_text or None,
                "retry_round": 0,
                "last_branch_key": "",
                "active_delivery_id": None,
                "strategy_snapshot_id": strategy_snapshot_id,
                "created_at": generated_at,
                "updated_at": generated_at,
            }
            self._upsert(connection, "projects", project_row, "project_id")
            self._upsert(
                connection,
                "strategy_snapshots",
                {
                    "strategy_snapshot_id": strategy_snapshot_id,
                    "company_id": company_id,
                    "project_id": project_id,
                    "snapshot_json": _json_dumps(strategy_snapshot),
                    "source": "campaign_input",
                    "created_at": generated_at,
                },
                "strategy_snapshot_id",
            )

            intake_payload_id = _stable_token(project_id, intake.get("intake_id"), prefix="intake")
            intake_row = {
                "intake_payload_id": intake_payload_id,
                "company_id": company_id,
                "project_id": project_id,
                "intake_id": _normalize_text(intake.get("intake_id")),
                "source_record_id": _normalize_text(intake.get("source_record_id")),
                "payload_json": _json_dumps(intake),
                "source_type": "campaign_input",
                "created_at": generated_at,
                "updated_at": generated_at,
            }
            self._upsert(connection, "intake_payloads", intake_row, "intake_payload_id")

            profile_row = {
                "profile_id": profile_id,
                "profile_name": profile_name,
                "company_id": company_id,
                "project_id": project_id,
                "website": _normalize_text(intake.get("website")),
                "contact_name": _normalize_text(intake.get("contact_name")),
                "contact_phone": _normalize_text(intake.get("contact_phone")),
                "profile_body": _join_lines(intake.get("brand_facts", [])),
                "keyword_prefixes_json": _json_dumps(intake.get("regions", [])),
                "keyword_suffixes_json": _json_dumps([]),
                "banned_terms_json": _json_dumps(intake.get("banned_terms", [])),
                "competitor_terms_json": _json_dumps(intake.get("competitor_terms", [])),
                "notes": _normalize_text(intake.get("notes")),
                "created_at": generated_at,
                "updated_at": generated_at,
            }
            self._upsert(connection, "company_profiles", profile_row, "profile_id")

            for item in bootstrap.get("brand_facts", []):
                row = {
                    "fact_id": _normalize_text(item.get("fact_id")),
                    "project_id": project_id,
                    "fact_type": _normalize_text(item.get("fact_type")) or "品牌事实",
                    "statement": _normalize_text(item.get("statement")),
                    "source": _normalize_text(item.get("source")) or "导入资料",
                    "priority": int(item.get("priority") or 1),
                    "status": _normalize_text(item.get("status")) or "启用",
                    "created_at": _normalize_text(item.get("created_at")) or generated_at,
                    "updated_at": generated_at,
                }
                self._upsert(connection, "brand_facts", row, "fact_id")

            for item in bootstrap.get("keywords", []):
                row = {
                    "keyword_id": _normalize_text(item.get("keyword_id")),
                    "project_id": project_id,
                    "keyword": _normalize_text(item.get("keyword")),
                    "region": _normalize_text(item.get("region")),
                    "keyword_type": _normalize_text(item.get("keyword_type")) or "核心词",
                    "search_intent": _normalize_text(item.get("search_intent")) or "通用型",
                    "priority": int(item.get("priority") or 1),
                    "target_platforms_json": _json_dumps(item.get("target_platforms", [])),
                    "status": _normalize_text(item.get("status")) or "待检测",
                    "exposure_rate": 0.0,
                    "mention_rate": 0.0,
                    "target_met": 0,
                    "action": "待发布",
                    "notes": "",
                    "created_at": _normalize_text(item.get("created_at")) or generated_at,
                    "updated_at": generated_at,
                }
                self._upsert(connection, "keywords", row, "keyword_id")

            for plan in campaign.get("keyword_channel_plan", []):
                keyword_id = _normalize_text(plan.get("keyword_id"))
                article_task_variants = plan.get("article_task_variants", [])
                for index, channel in enumerate(plan.get("selected_channels", []), start=1):
                    plan_id = _stable_token(project_id, keyword_id, channel.get("channel_name"), index, prefix="plan")
                    row = {
                        "plan_id": plan_id,
                        "plan_name": f"{project_id}-{keyword_id}-{index:02d}",
                        "project_id": project_id,
                        "keyword_id": keyword_id,
                        "article_task_id": article_task_variants[index - 1] if index - 1 < len(article_task_variants) else None,
                        "channel_name": _normalize_text(channel.get("channel_name")),
                        "platform": _normalize_text(channel.get("platform_key")),
                        "vendor_name": _normalize_text(channel.get("source")),
                        "account_name": _normalize_text(channel.get("channel_name")),
                        "price": float(channel.get("price") or 0),
                        "selected": 1,
                        "status": "已选定",
                        "notes": _normalize_text(channel.get("selection_reason")),
                        "source_json": _json_dumps(channel),
                        "created_at": generated_at,
                        "updated_at": generated_at,
                    }
                    self._upsert(connection, "channel_plans", row, "plan_id")

            for draft in campaign.get("drafts", []):
                review = dict(draft.get("review", {}))
                article_task_id = _normalize_text(draft.get("article_task_id"))
                row = {
                    "article_task_id": article_task_id,
                    "seed_article_task_id": _normalize_text(draft.get("seed_article_task_id")),
                    "project_id": _normalize_text(draft.get("project_id")),
                    "keyword_id": _normalize_text(draft.get("keyword_id")),
                    "keyword": _normalize_text(draft.get("keyword")),
                    "template_hint": _normalize_text(draft.get("review_profile", {}).get("template_hint")) or DEFAULT_TEMPLATE_NAME,
                    "planned_channel_count": int(draft.get("variant_total") or 1),
                    "actual_channel_count": len(draft.get("channels", [])),
                    "generation_model": _normalize_text(draft.get("writer_model")),
                    "review_model": _normalize_text(draft.get("review_model")),
                    "generation_round": max(1, len(draft.get("rewrite_attempts", [])) + 1),
                    "strategy_snapshot_id": _normalize_text(draft.get("strategy_snapshot_id")) or strategy_snapshot_id,
                    "strategy_snapshot_json": _json_dumps(strategy_snapshot),
                    "status": "待发布" if review.get("pass", False) else "待重写",
                    "assigned_channel_name": _normalize_text(draft.get("channels", [{}])[0].get("channel_name") if draft.get("channels") else ""),
                    "assigned_platform_key": _normalize_text(draft.get("channels", [{}])[0].get("platform_key") if draft.get("channels") else ""),
                    "title": _normalize_text(review.get("final_title") or draft.get("draft", {}).get("title")),
                    "summary": _normalize_text(review.get("final_summary") or draft.get("draft", {}).get("summary")),
                    "body_markdown": _normalize_text(review.get("final_body_markdown") or draft.get("draft", {}).get("body_markdown")),
                    "writer_prompt": _normalize_text(draft.get("writer_prompt")),
                    "review_prompt": _normalize_text(draft.get("review_prompt")),
                    "review_json": _json_dumps(review),
                    "local_review_json": _json_dumps(draft.get("local_review", {})),
                    "llm_review_json": _json_dumps(draft.get("llm_review", {})),
                    "review_notes": _review_notes(review),
                    "variant_index": int(draft.get("variant_index") or 1),
                    "variant_total": int(draft.get("variant_total") or 1),
                    "used_fallback": 1 if draft.get("used_fallback") else 0,
                    "notes": " | ".join(
                        [
                            part
                            for part in [
                                f"writer_mode={_normalize_text(draft.get('writer_mode'))}",
                                f"writer_vendor={_normalize_text(draft.get('writer_vendor'))}",
                                f"generation_error={_normalize_text(draft.get('generation_trace', {}).get('error_message'))}",
                            ]
                            if not part.endswith("=")
                        ]
                    ),
                    "created_at": generated_at,
                    "updated_at": generated_at,
                }
                self._upsert(connection, "article_tasks", row, "article_task_id")
                self._persist_article_versions(connection, draft, created_at=generated_at)

            for publish_row in campaign.get("publish_queue", []):
                row = {
                    "publish_task_id": _normalize_text(publish_row.get("publish_task_id")),
                    "project_id": _normalize_text(publish_row.get("project_id")),
                    "article_task_id": _normalize_text(publish_row.get("article_task_id")),
                    "keyword_id": _normalize_text(publish_row.get("keyword_id")),
                    "keyword": _normalize_text(publish_row.get("keyword")),
                    "channel_name": _normalize_text(publish_row.get("channel_name")),
                    "platform_key": _normalize_text(publish_row.get("platform_key")),
                    "channel_type": _normalize_text(publish_row.get("channel_type")),
                    "vendor_name": _normalize_text(publish_row.get("vendor_name")),
                    "estimated_cost": float(publish_row.get("estimated_cost") or 0),
                    "price_known": 1 if publish_row.get("price_known") else 0,
                    "title": _normalize_text(publish_row.get("title")),
                    "summary": _normalize_text(publish_row.get("summary")),
                    "body_markdown": _normalize_text(publish_row.get("body_markdown")),
                    "status": _normalize_text(publish_row.get("status")) or "待发布",
                    "is_republish": 1 if publish_row.get("is_republish") else 0,
                    "publish_url": None,
                    "external_order_id": None,
                    "indexed": 0,
                    "publication_mode": None,
                    "failure_reason": None,
                    "published_at": None,
                    "notes": _normalize_text(publish_row.get("notes")),
                    "payload_json": _json_dumps(publish_row),
                    "created_at": generated_at,
                    "updated_at": generated_at,
                }
                self._upsert(connection, "publish_tasks", row, "publish_task_id")

            for detection_row in campaign.get("detection_queue", []):
                row = {
                    "detection_task_id": _normalize_text(detection_row.get("detection_task_id")),
                    "project_id": _normalize_text(detection_row.get("project_id")),
                    "keyword_id": _normalize_text(detection_row.get("keyword_id")),
                    "keyword": _normalize_text(detection_row.get("keyword")),
                    "platform": _normalize_text(detection_row.get("platform")),
                    "checkpoint": _normalize_text(detection_row.get("checkpoint")),
                    "offset_days": int(detection_row.get("offset_days") or 0),
                    "batch": _normalize_text(detection_row.get("batch"))
                    or f"{_normalize_text(detection_row.get('checkpoint')) or 'checkpoint'}-{generated_at.replace(' ', 'T').replace(':', '')}",
                    "status": _normalize_text(detection_row.get("status")) or "待检测",
                    "detection_count": int(detection_row.get("detection_count") or 0),
                    "scheduled_at": _plus_days(generated_at, int(detection_row.get("offset_days") or 0)),
                    "last_detected_at": None,
                    "latest_result_id": None,
                    "notes": _normalize_text(detection_row.get("notes")),
                    "created_at": generated_at,
                    "updated_at": generated_at,
                }
                self._upsert(connection, "detection_tasks", row, "detection_task_id")

            delivery_row = dict(campaign.get("delivery_record", {}))
            if delivery_row:
                row = {
                    "delivery_id": _normalize_text(delivery_row.get("delivery_id")),
                    "project_id": _normalize_text(delivery_row.get("project_id")),
                    "cycle": _normalize_text(delivery_row.get("cycle")) or "D0-D30",
                    "total_keywords": int(delivery_row.get("total_keywords") or 0),
                    "met_keywords": int(delivery_row.get("met_keywords") or 0),
                    "publish_count": int(delivery_row.get("publish_count") or 0),
                    "indexed_count": int(delivery_row.get("indexed_count") or 0),
                    "average_exposure": float(delivery_row.get("average_exposure") or 0),
                    "average_mention": float(delivery_row.get("average_mention") or 0),
                    "target_met": 1 if delivery_row.get("target_met") else 0,
                    "status": _normalize_text(delivery_row.get("status")) or "待首轮发布",
                    "next_action": _normalize_text(delivery_row.get("next_action")) or "待执行",
                    "notes": _normalize_text(delivery_row.get("notes")),
                    "snapshot_json": _json_dumps(delivery_row),
                    "created_at": generated_at,
                    "updated_at": generated_at,
                }
                self._upsert(connection, "delivery_records", row, "delivery_id")
                connection.execute(
                    """
                    UPDATE projects
                    SET active_delivery_id = ?,
                        updated_at = ?
                    WHERE project_id = ?
                    """,
                    (_normalize_text(row["delivery_id"]), generated_at, project_id),
                )

            rollup = self._refresh_project_rollups(connection, project_id)
            connection.commit()

        return {
            "db_path": str(self.db_path),
            "company_id": company_id,
            "project_id": project_id,
            "intake_payload_id": intake_payload_id,
            "rollup": rollup,
        }

    def _get_latest_delivery(self, project_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM delivery_records
                WHERE project_id = ?
                ORDER BY created_at DESC, delivery_id DESC
                LIMIT 1
                """,
                (project_id,),
            ).fetchone()
        return _row_to_dict(row)

    def save_strategy_snapshot(
        self,
        *,
        project_id: str,
        company_id: str = "",
        strategy: Dict[str, Any],
        source: str = "company_knowledge",
    ) -> Dict[str, Any]:
        created_at = _now_iso()
        project_id = _normalize_text(project_id)
        with self._connect() as connection:
            project = connection.execute("SELECT company_id FROM projects WHERE project_id = ?", (project_id,)).fetchone()
            if project is None:
                raise RuntimeError(f"未找到 project_id={project_id} 对应的项目。")
            resolved_company_id = _normalize_text(company_id) or _normalize_text(project["company_id"])
            snapshot_id = _stable_token(project_id, created_at, _json_dumps(strategy), prefix="strategy")
            row = {
                "strategy_snapshot_id": snapshot_id,
                "company_id": resolved_company_id,
                "project_id": project_id,
                "snapshot_json": _json_dumps(strategy),
                "source": _normalize_text(source) or "company_knowledge",
                "created_at": created_at,
            }
            self._upsert(connection, "strategy_snapshots", row, "strategy_snapshot_id")
            connection.execute(
                "UPDATE projects SET strategy_snapshot_id = ?, updated_at = ? WHERE project_id = ?",
                (snapshot_id, created_at, project_id),
            )
            connection.commit()
        return {"db_path": str(self.db_path), **row}

    def save_company_profile(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        saved_at = _now_iso()
        requested_project_id = _normalize_text(payload.get("project_id"))
        requested_company_id = _normalize_text(payload.get("company_id"))

        with self._connect() as connection:
            project = None
            company = None
            if requested_project_id:
                project = connection.execute("SELECT * FROM projects WHERE project_id = ?", (requested_project_id,)).fetchone()
                if project is None:
                    raise RuntimeError(f"未找到 project_id={requested_project_id} 对应的项目。")
                company = connection.execute(
                    "SELECT * FROM companies WHERE company_id = ?",
                    (_normalize_text(project["company_id"]),),
                ).fetchone()
            elif requested_company_id:
                company = connection.execute("SELECT * FROM companies WHERE company_id = ?", (requested_company_id,)).fetchone()
                if company is not None:
                    active_project_id = _normalize_text(company["active_project_id"])
                    if active_project_id:
                        project = connection.execute("SELECT * FROM projects WHERE project_id = ?", (active_project_id,)).fetchone()
                    if project is None:
                        project = connection.execute(
                            """
                            SELECT * FROM projects
                            WHERE company_id = ?
                            ORDER BY updated_at DESC, created_at DESC, project_id DESC
                            LIMIT 1
                            """,
                            (requested_company_id,),
                        ).fetchone()

            existing_profile = None
            if project is not None:
                existing_profile = connection.execute(
                    """
                    SELECT * FROM company_profiles
                    WHERE project_id = ?
                    ORDER BY updated_at DESC, profile_id DESC
                    LIMIT 1
                    """,
                    (_normalize_text(project["project_id"]),),
                ).fetchone()

            project_dict = _row_to_dict(project) or {}
            company_dict = _row_to_dict(company) or {}
            profile_dict = _row_to_dict(existing_profile) or {}

            company_name = (
                _normalize_text(payload.get("company_name"))
                or _normalize_text(payload.get("company_entity"))
                or _normalize_text(project_dict.get("customer_name"))
                or _normalize_text(company_dict.get("company_name"))
            )
            brand_name = (
                _normalize_text(payload.get("brand_name"))
                or _normalize_text(project_dict.get("brand_name"))
                or _normalize_text(company_dict.get("brand_name"))
                or company_name
            )
            product_or_service = (
                _normalize_text(payload.get("product_or_service"))
                or _normalize_text(project_dict.get("product_or_service"))
                or "待补充产品/服务"
            )
            company_entity = (
                _normalize_text(payload.get("company_entity"))
                or _normalize_text(project_dict.get("company_entity"))
                or company_name
            )
            if not company_name:
                raise RuntimeError("公司名称不能为空。")

            company_id = _normalize_text(project_dict.get("company_id")) or requested_company_id or _stable_token(
                company_name,
                brand_name,
                prefix="company",
            )
            project_id = _normalize_text(project_dict.get("project_id")) or _stable_token(
                company_id,
                product_or_service,
                prefix="project",
            )
            profile_id = _normalize_text(profile_dict.get("profile_id")) or _stable_token(company_id, project_id, prefix="profile")
            package_type = (
                _normalize_text(payload.get("package_type"))
                or _normalize_text(project_dict.get("package_type"))
                or _normalize_text(company_dict.get("package_type"))
                or _derive_package_type(payload)
            )
            delivery_cycle_days = _coerce_int(
                payload.get("delivery_cycle_days"),
                _coerce_int(project_dict.get("delivery_cycle_days"), 30),
            )
            exposure_threshold = _coerce_float(
                payload.get("exposure_threshold"),
                _coerce_float(project_dict.get("exposure_threshold"), 0.6),
            )
            mention_threshold = _coerce_float(
                payload.get("mention_threshold"),
                _coerce_float(project_dict.get("mention_threshold"), 0.5),
            )
            website = _normalize_text(payload.get("website")) or _normalize_text(project_dict.get("website"))
            contact_name = _normalize_text(payload.get("contact_name")) or _normalize_text(project_dict.get("contact_name"))
            contact_phone = _normalize_text(payload.get("contact_phone")) or _normalize_text(project_dict.get("contact_phone"))
            notes = _normalize_text(payload.get("notes")) or _normalize_text(project_dict.get("notes")) or _normalize_text(company_dict.get("notes"))

            existing_regions = _json_loads(project["regions_json"], []) if project is not None else []
            existing_platforms = _json_loads(project["target_platforms_json"], []) if project is not None else []
            regions = _normalize_text_list(payload.get("regions")) or _normalize_text_list(existing_regions)
            target_platforms = _normalize_text_list(payload.get("target_platforms")) or _normalize_text_list(existing_platforms) or ["豆包", "千问"]
            banned_terms = _normalize_text_list(payload.get("banned_terms")) or _normalize_text_list(profile_dict.get("banned_terms_json"))
            competitor_terms = _normalize_text_list(payload.get("competitor_terms")) or _normalize_text_list(
                profile_dict.get("competitor_terms_json")
            )
            core_keywords = _normalize_text_list(payload.get("core_keywords"))

            raw_structured_facts = payload.get("structured_brand_facts") or payload.get("brand_facts") or []
            fact_payloads: List[Dict[str, Any]] = []
            plain_fact_values: List[str] = []
            for item in raw_structured_facts if isinstance(raw_structured_facts, list) else [raw_structured_facts]:
                if isinstance(item, dict):
                    statement = _normalize_text(item.get("statement") or item.get("fact"))
                    if not statement:
                        continue
                    fact_payloads.append(
                        {
                            "fact_type": _normalize_text(item.get("fact_type")) or "品牌事实",
                            "statement": statement,
                            "source": _normalize_text(item.get("source")) or "公司档案",
                            "status": _normalize_text(item.get("status")) or "启用",
                            "priority": _coerce_int(item.get("priority"), len(fact_payloads) + 1),
                        }
                    )
                    plain_fact_values.append(statement)
                else:
                    statement = _normalize_text(item)
                    if statement:
                        plain_fact_values.append(statement)
            generated_facts = [
                f"品牌正式名称为{brand_name}" if brand_name else "",
                f"主营产品/服务为{product_or_service}" if product_or_service else "",
                f"公司主体为{company_entity}" if company_entity else "",
                f"官网为{website}" if website else "",
                f"重点地域为{'、'.join(regions)}" if regions else "",
            ]
            for statement in generated_facts:
                if statement:
                    plain_fact_values.append(statement)
                    fact_payloads.append(
                        {
                            "fact_type": "基础档案",
                            "statement": statement,
                            "source": "公司档案",
                            "status": "启用",
                            "priority": len(fact_payloads) + 1,
                        }
                    )
            brand_facts = _normalize_text_list(plain_fact_values)
            profile_body = _normalize_text(payload.get("profile_body")) or _join_lines(brand_facts)

            start_date = _normalize_text(project_dict.get("start_date")) or saved_at
            try:
                end_date = _plus_days(start_date, delivery_cycle_days)
            except ValueError:
                start_date = saved_at
                end_date = _plus_days(start_date, delivery_cycle_days)
            created_at = _normalize_text(project_dict.get("created_at")) or saved_at

            company_row = {
                "company_id": company_id,
                "company_name": company_name,
                "brand_name": brand_name,
                "package_type": package_type,
                "status": _normalize_text(company_dict.get("status")) or "待发布",
                "expire_at": _normalize_text(company_dict.get("expire_at")) or end_date,
                "overall_visibility": _coerce_float(company_dict.get("overall_visibility"), 0.0),
                "doubao_visibility": _coerce_float(company_dict.get("doubao_visibility"), 0.0),
                "qianwen_visibility": _coerce_float(company_dict.get("qianwen_visibility"), 0.0),
                "deepseek_visibility": _coerce_float(company_dict.get("deepseek_visibility"), 0.0),
                "yuanbao_visibility": _coerce_float(company_dict.get("yuanbao_visibility"), 0.0),
                "baidu_visibility": _coerce_float(company_dict.get("baidu_visibility"), 0.0),
                "latest_task_name": "save-company-profile",
                "latest_task_at": saved_at,
                "latest_detection_at": _normalize_text(company_dict.get("latest_detection_at")) or None,
                "latest_detection_batch": _normalize_text(company_dict.get("latest_detection_batch")) or None,
                "latest_article_publish_at": _normalize_text(company_dict.get("latest_article_publish_at")) or None,
                "active_project_id": project_id,
                "source_intake_id": _normalize_text(company_dict.get("source_intake_id")) or None,
                "notes": notes,
                "created_at": _normalize_text(company_dict.get("created_at")) or saved_at,
                "updated_at": saved_at,
            }
            self._upsert(connection, "companies", company_row, "company_id")

            project_row = {
                "project_id": project_id,
                "company_id": company_id,
                "run_id": _normalize_text(project_dict.get("run_id")) or _stable_token(project_id, "manual", prefix="run"),
                "intake_id": _normalize_text(project_dict.get("intake_id")) or "",
                "source_record_id": _normalize_text(project_dict.get("source_record_id")) or "",
                "project_name": _normalize_text(payload.get("project_name")) or _normalize_text(project_dict.get("project_name")) or f"{company_name} GEO 项目",
                "customer_name": company_name,
                "brand_name": brand_name,
                "product_or_service": product_or_service,
                "company_entity": company_entity,
                "website": website,
                "contact_name": contact_name,
                "contact_phone": contact_phone,
                "package_type": package_type,
                "delivery_cycle_days": delivery_cycle_days,
                "exposure_threshold": exposure_threshold,
                "mention_threshold": mention_threshold,
                "status": _normalize_text(project_dict.get("status")) or "待发布",
                "current_stage": _normalize_text(project_dict.get("current_stage")) or "资料建档",
                "start_date": start_date,
                "end_date": end_date,
                "regions_json": _json_dumps(regions),
                "target_platforms_json": _json_dumps(target_platforms),
                "notes": notes,
                "output_dir": _normalize_text(project_dict.get("output_dir")) or None,
                "retry_round": _coerce_int(project_dict.get("retry_round"), 0),
                "last_branch_key": _normalize_text(project_dict.get("last_branch_key")),
                "active_delivery_id": _normalize_text(project_dict.get("active_delivery_id")) or None,
                "created_at": created_at,
                "updated_at": saved_at,
            }
            self._upsert(connection, "projects", project_row, "project_id")

            profile_row = {
                "profile_id": profile_id,
                "profile_name": _normalize_text(profile_dict.get("profile_name")) or f"{company_name}主档",
                "company_id": company_id,
                "project_id": project_id,
                "website": website,
                "contact_name": contact_name,
                "contact_phone": contact_phone,
                "profile_body": profile_body,
                "keyword_prefixes_json": _json_dumps(regions),
                "keyword_suffixes_json": _json_dumps(core_keywords),
                "banned_terms_json": _json_dumps(banned_terms),
                "competitor_terms_json": _json_dumps(competitor_terms),
                "notes": notes,
                "created_at": _normalize_text(profile_dict.get("created_at")) or saved_at,
                "updated_at": saved_at,
            }
            self._upsert(connection, "company_profiles", profile_row, "profile_id")

            connection.execute("DELETE FROM brand_facts WHERE project_id = ?", (project_id,))
            for index, fact in enumerate(fact_payloads, start=1):
                fact_row = {
                    "fact_id": _stable_token(project_id, fact["statement"], fact.get("source"), prefix="fact"),
                    "project_id": project_id,
                    "fact_type": fact.get("fact_type") or "品牌事实",
                    "statement": fact["statement"],
                    "source": fact.get("source") or "公司档案",
                    "priority": int(fact.get("priority") or index),
                    "status": fact.get("status") or "启用",
                    "created_at": saved_at,
                    "updated_at": saved_at,
                }
                self._upsert(connection, "brand_facts", fact_row, "fact_id")

            existing_keywords = {
                _normalize_text(row["keyword"]): row
                for row in connection.execute("SELECT * FROM keywords WHERE project_id = ?", (project_id,)).fetchall()
            }
            incoming_keywords = set(core_keywords)
            for existing_keyword, existing_row in existing_keywords.items():
                if existing_keyword not in incoming_keywords:
                    connection.execute(
                        "UPDATE keywords SET status = ?, updated_at = ? WHERE keyword_id = ?",
                        ("已移除", saved_at, _normalize_text(existing_row["keyword_id"])),
                    )
            for index, keyword in enumerate(core_keywords, start=1):
                if keyword in existing_keywords:
                    connection.execute(
                        """
                        UPDATE keywords
                        SET target_platforms_json = ?,
                            priority = ?,
                            status = ?,
                            updated_at = ?
                        WHERE keyword_id = ?
                        """,
                        (
                            _json_dumps(target_platforms),
                            index,
                            "待检测",
                            saved_at,
                            _normalize_text(existing_keywords[keyword]["keyword_id"]),
                        ),
                    )
                    continue
                keyword_row = {
                    "keyword_id": _stable_token(project_id, keyword, prefix="kw"),
                    "project_id": project_id,
                    "keyword": keyword,
                    "region": "",
                    "keyword_type": "核心词",
                    "search_intent": "通用型",
                    "priority": index,
                    "target_platforms_json": _json_dumps(target_platforms),
                    "status": "待检测",
                    "exposure_rate": 0.0,
                    "mention_rate": 0.0,
                    "target_met": 0,
                    "action": "待发布",
                    "notes": "",
                    "created_at": saved_at,
                    "updated_at": saved_at,
                }
                self._upsert(connection, "keywords", keyword_row, "keyword_id")

            rollup = self._refresh_project_rollups(connection, project_id)
            connection.commit()

        snapshot = self.build_project_snapshot(project_id)
        return {
            "db_path": str(self.db_path),
            "company_id": company_id,
            "project_id": project_id,
            "saved_at": saved_at,
            "rollup": rollup,
            "snapshot": snapshot,
        }

    def record_branch_decision(
        self,
        *,
        project_id: str,
        branch_key: str,
        decided_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        decided_at = _normalize_text(decided_at) or _now_iso()
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE projects
                SET last_branch_key = ?,
                    updated_at = ?
                WHERE project_id = ?
                """,
                (_normalize_text(branch_key), decided_at, project_id),
            )
            connection.commit()
        return {
            "project_id": project_id,
            "branch_key": _normalize_text(branch_key),
            "decided_at": decided_at,
        }

    def record_regeneration_run(
        self,
        *,
        project_id: str,
        retry_round: int,
        checkpoint: str,
        branch_key: str,
        keyword_count: int,
        article_task_count: int,
        detection_task_count: int,
        bootstrap_path: str,
        created_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        created_at = _normalize_text(created_at) or _now_iso()
        regeneration_run_id = _stable_token(project_id, retry_round, checkpoint, prefix="regen")
        row = {
            "regeneration_run_id": regeneration_run_id,
            "project_id": project_id,
            "retry_round": int(retry_round),
            "checkpoint": _normalize_text(checkpoint),
            "branch_key": _normalize_text(branch_key),
            "keyword_count": int(keyword_count),
            "article_task_count": int(article_task_count),
            "detection_task_count": int(detection_task_count),
            "bootstrap_path": _normalize_text(bootstrap_path),
            "created_at": created_at,
            "updated_at": created_at,
        }
        with self._connect() as connection:
            self._upsert(connection, "regeneration_runs", row, "regeneration_run_id")
            connection.execute(
                """
                UPDATE projects
                SET retry_round = ?,
                    last_branch_key = ?,
                    updated_at = ?
                WHERE project_id = ?
                """,
                (int(retry_round), _normalize_text(branch_key), created_at, project_id),
            )
            connection.commit()
        return {
            "regeneration_run_id": regeneration_run_id,
            "project_id": project_id,
            "retry_round": int(retry_round),
            "checkpoint": _normalize_text(checkpoint),
        }

    def record_delivery_report(
        self,
        *,
        project_id: str,
        report_mode: str,
        report_json_path: str,
        report_markdown_path: str,
        generated_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        generated_at = _normalize_text(generated_at) or _now_iso()
        delivery = self._get_latest_delivery(project_id)
        if delivery is None:
            raise RuntimeError(f"未找到 project_id={project_id} 对应的交付记录。")

        delivery_result = "待人工复核" if _normalize_text(report_mode) == "manual_review" else "待交付确认"
        with self._connect() as connection:
            delivery_id = _normalize_text(delivery["delivery_id"])
            start_status = _normalize_text(delivery["status"]) or _normalize_text(delivery["delivery_result"])
            if start_status != "报告生成中":
                self._record_task_state_event(
                    connection,
                    project_id=project_id,
                    entity_type="delivery_record",
                    entity_id=delivery_id,
                    from_status=start_status,
                    to_status="报告生成中",
                    reason="report_started",
                    metadata={"report_mode": _normalize_text(report_mode)},
                    created_at=generated_at,
                )
                connection.execute(
                    """
                    UPDATE delivery_records
                    SET status = ?,
                        updated_at = ?
                    WHERE delivery_id = ?
                    """,
                    ("报告生成中", generated_at, delivery_id),
                )
            connection.execute(
                """
                UPDATE delivery_records
                SET report_json_path = ?,
                    report_markdown_path = ?,
                    delivery_result = ?,
                    status = ?,
                    updated_at = ?
                WHERE delivery_id = ?
                """,
                (
                    _normalize_text(report_json_path),
                    _normalize_text(report_markdown_path),
                    delivery_result,
                    delivery_result,
                    generated_at,
                    delivery_id,
                ),
            )
            self._record_task_state_event(
                connection,
                project_id=project_id,
                entity_type="delivery_record",
                entity_id=delivery_id,
                from_status="报告生成中",
                to_status=delivery_result,
                reason="report_finished",
                metadata={
                    "report_mode": _normalize_text(report_mode),
                    "report_json_path": _normalize_text(report_json_path),
                    "report_markdown_path": _normalize_text(report_markdown_path),
                },
                created_at=generated_at,
            )
            connection.commit()
        return {
            "delivery_id": delivery_id,
            "project_id": project_id,
            "delivery_result": delivery_result,
            "report_json_path": _normalize_text(report_json_path),
            "report_markdown_path": _normalize_text(report_markdown_path),
        }

    def claim_delivery_report(
        self,
        *,
        project_id: str,
        report_mode: str = "delivery",
        claimed_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        claimed_at = _normalize_text(claimed_at) or _now_iso()
        delivery = self._get_latest_delivery(project_id)
        if delivery is None:
            raise RuntimeError(f"未找到 project_id={project_id} 对应的交付记录。")
        delivery_id = _normalize_text(delivery["delivery_id"])
        current_status = _normalize_text(delivery["status"]) or _normalize_text(delivery["delivery_result"])
        if current_status == "报告生成中":
            raise RuntimeError(f"交付报告正在生成中: delivery_id={delivery_id}")
        if current_status == "已交付":
            raise RuntimeError(f"交付记录已完成，禁止重复生成报告: delivery_id={delivery_id}")
        with self._connect() as connection:
            claim_result = connection.execute(
                """
                UPDATE delivery_records
                SET status = ?,
                    updated_at = ?
                WHERE delivery_id = ?
                  AND status NOT IN ('报告生成中', '已交付')
                """,
                ("报告生成中", claimed_at, delivery_id),
            )
            if claim_result.rowcount != 1:
                raise RuntimeError(f"交付报告已被其他执行器抢占或状态已变化: delivery_id={delivery_id}")
            self._record_task_state_event(
                connection,
                project_id=project_id,
                entity_type="delivery_record",
                entity_id=delivery_id,
                from_status=current_status,
                to_status="报告生成中",
                reason="report_claimed",
                metadata={"report_mode": _normalize_text(report_mode)},
                created_at=claimed_at,
            )
            connection.commit()
        return {
            "delivery_id": delivery_id,
            "project_id": project_id,
            "from_status": current_status,
            "to_status": "报告生成中",
            "claimed_at": claimed_at,
        }

    def finalize_delivery(
        self,
        *,
        project_id: str,
        report_json_path: str,
        report_markdown_path: str,
        delivered_at: Optional[str] = None,
        delivery_result: str = "已交付",
        delivery_gate: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        delivered_at = _normalize_text(delivered_at) or _now_iso()
        if delivery_result == "已交付" and not (delivery_gate and delivery_gate.get("ready")):
            raise RuntimeError("交付门禁未通过，禁止完成正式交付。")
        delivery = self._get_latest_delivery(project_id)
        if delivery is None:
            raise RuntimeError(f"未找到 project_id={project_id} 对应的交付记录。")

        with self._connect() as connection:
            delivery_id = _normalize_text(delivery["delivery_id"])
            start_status = _normalize_text(delivery["status"]) or _normalize_text(delivery["delivery_result"])
            connection.execute(
                """
                UPDATE delivery_records
                SET delivered_at = ?,
                    report_json_path = ?,
                    report_markdown_path = ?,
                    delivery_result = ?,
                    status = ?,
                    updated_at = ?
                WHERE delivery_id = ?
                """,
                (
                    delivered_at,
                    _normalize_text(report_json_path),
                    _normalize_text(report_markdown_path),
                    _normalize_text(delivery_result),
                    "已交付",
                    delivered_at,
                    delivery_id,
                ),
            )
            connection.execute(
                """
                UPDATE projects
                SET status = ?,
                    current_stage = ?,
                    updated_at = ?
                WHERE project_id = ?
                """,
                ("已交付", "完成", delivered_at, project_id),
            )
            connection.execute(
                """
                UPDATE companies
                SET status = ?,
                    updated_at = ?
                WHERE company_id = (SELECT company_id FROM projects WHERE project_id = ?)
                """,
                ("已交付", delivered_at, project_id),
            )
            self._record_task_state_event(
                connection,
                project_id=project_id,
                entity_type="delivery_record",
                entity_id=delivery_id,
                from_status=start_status,
                to_status="已交付",
                reason="delivery_finalized",
                metadata={
                    "delivery_result": _normalize_text(delivery_result),
                    "report_json_path": _normalize_text(report_json_path),
                    "report_markdown_path": _normalize_text(report_markdown_path),
                },
                created_at=delivered_at,
            )
            connection.commit()
        return {
            "delivery_id": delivery_id,
            "project_id": project_id,
            "delivered_at": delivered_at,
            "delivery_result": _normalize_text(delivery_result),
        }

    def _persist_article_versions(
        self,
        connection: sqlite3.Connection,
        draft: Dict[str, Any],
        *,
        created_at: str,
    ) -> None:
        article_task_id = _normalize_text(draft.get("article_task_id"))
        initial_draft = dict(draft.get("initial_draft", {}))
        if initial_draft:
            row = {
                "version_id": f"{article_task_id}-v01",
                "article_task_id": article_task_id,
                "version_no": 1,
                "version_type": "initial",
                "title": _normalize_text(initial_draft.get("title")),
                "summary": _normalize_text(initial_draft.get("summary")),
                "body_markdown": _normalize_text(initial_draft.get("body_markdown")),
                "writer_prompt": _normalize_text(draft.get("writer_prompt")),
                "review_prompt": _normalize_text(draft.get("review_prompt")),
                "rewrite_prompt": "",
                "review_json": _json_dumps(draft.get("initial_review", {})),
                "local_review_json": _json_dumps(draft.get("initial_local_review", {})),
                "llm_review_json": _json_dumps(draft.get("initial_llm_review", {})),
                "created_at": created_at,
            }
            self._upsert(connection, "article_versions", row, "version_id")

        next_version = 2 if initial_draft else 1
        for attempt in draft.get("rewrite_attempts", []):
            attempt_draft = dict(attempt.get("draft", {}))
            if not attempt_draft:
                continue
            row = {
                "version_id": f"{article_task_id}-v{next_version:02d}",
                "article_task_id": article_task_id,
                "version_no": next_version,
                "version_type": _normalize_text(attempt.get("round")) or "rewrite",
                "title": _normalize_text(attempt_draft.get("title")),
                "summary": _normalize_text(attempt_draft.get("summary")),
                "body_markdown": _normalize_text(attempt_draft.get("body_markdown")),
                "writer_prompt": _normalize_text(draft.get("writer_prompt")),
                "review_prompt": _normalize_text(draft.get("review_prompt")),
                "rewrite_prompt": _normalize_text(attempt.get("rewrite_prompt")),
                "review_json": _json_dumps(attempt.get("review", {})),
                "local_review_json": _json_dumps(attempt.get("local_review", {})),
                "llm_review_json": _json_dumps(attempt.get("llm_review", {})),
                "created_at": created_at,
            }
            self._upsert(connection, "article_versions", row, "version_id")
            next_version += 1

        final_draft = dict(draft.get("draft", {}))
        final_row = {
            "version_id": f"{article_task_id}-v{next_version:02d}",
            "article_task_id": article_task_id,
            "version_no": next_version,
            "version_type": "final",
            "title": _normalize_text(final_draft.get("title")),
            "summary": _normalize_text(final_draft.get("summary")),
            "body_markdown": _normalize_text(final_draft.get("body_markdown")),
            "writer_prompt": _normalize_text(draft.get("writer_prompt")),
            "review_prompt": _normalize_text(draft.get("review_prompt")),
            "rewrite_prompt": "",
            "review_json": _json_dumps(draft.get("review", {})),
            "local_review_json": _json_dumps(draft.get("local_review", {})),
            "llm_review_json": _json_dumps(draft.get("llm_review", {})),
            "created_at": created_at,
        }
        self._upsert(connection, "article_versions", final_row, "version_id")

    def _latest_article_version_id(self, connection: sqlite3.Connection, article_task_id: str) -> str:
        row = connection.execute(
            """
            SELECT version_id
            FROM article_versions
            WHERE article_task_id = ?
            ORDER BY version_no DESC, created_at DESC, version_id DESC
            LIMIT 1
            """,
            (_normalize_text(article_task_id),),
        ).fetchone()
        return _normalize_text(row["version_id"]) if row else ""

    def _publish_confirmation_in_connection(
        self,
        connection: sqlite3.Connection,
        project_id: str,
    ) -> Dict[str, Any]:
        row = connection.execute(
            """
            SELECT *
            FROM publish_confirmations
            WHERE project_id = ? AND status = 'active'
            ORDER BY confirmed_at DESC, updated_at DESC
            LIMIT 1
            """,
            (_normalize_text(project_id),),
        ).fetchone()
        if row is None:
            return {}
        payload = _row_to_dict(row) or {}
        payload["confirmed"] = True
        payload["article_versions"] = _json_loads(payload.pop("article_versions_json", ""), {})
        return payload

    def get_publish_confirmation(self, *, project_id: str) -> Dict[str, Any]:
        with self._connect() as connection:
            confirmation = self._publish_confirmation_in_connection(connection, project_id)
        return {
            "db_path": str(self.db_path),
            "project_id": _normalize_text(project_id),
            "confirmation": confirmation,
        }

    def build_publish_gates(self, *, project_id: str) -> Dict[str, Any]:
        project_id = _normalize_text(project_id)
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM publish_tasks
                WHERE project_id = ? AND status IN ('待发布', '待补发')
                ORDER BY created_at ASC, publish_task_id ASC
                """,
                (project_id,),
            ).fetchall()
            gates = [
                {
                    "publish_task_id": _normalize_text(row["publish_task_id"]),
                    **self._publish_gate_for_row(connection, row),
                }
                for row in rows
            ]
        return {
            "db_path": str(self.db_path),
            "project_id": project_id,
            "task_count": len(gates),
            "ready_count": len([item for item in gates if item.get("ready")]),
            "blocked_count": len([item for item in gates if not item.get("ready")]),
            "gates": gates,
        }

    def confirm_project_publish(
        self,
        *,
        project_id: str,
        article_task_ids: Optional[Sequence[str]] = None,
        confirmed_by: str = "",
        notes: str = "",
    ) -> Dict[str, Any]:
        project_id = _normalize_text(project_id)
        confirmed_at = _now_iso()
        with self._connect() as connection:
            project = connection.execute("SELECT project_id FROM projects WHERE project_id = ?", (project_id,)).fetchone()
            if project is None:
                raise RuntimeError(f"未找到 project_id={project_id} 对应的项目。")
            requested_ids = [_normalize_text(item) for item in article_task_ids or [] if _normalize_text(item)]
            if requested_ids:
                placeholders = ", ".join("?" for _ in requested_ids)
                article_rows = connection.execute(
                    f"SELECT article_task_id FROM article_tasks WHERE project_id = ? AND article_task_id IN ({placeholders})",
                    [project_id, *requested_ids],
                ).fetchall()
            else:
                article_rows = connection.execute(
                    """
                    SELECT DISTINCT at.article_task_id
                    FROM article_tasks at
                    JOIN publish_tasks pt ON pt.article_task_id = at.article_task_id
                    WHERE at.project_id = ? AND pt.status IN ('待发布', '待补发')
                    ORDER BY at.article_task_id ASC
                    """,
                    (project_id,),
                ).fetchall()
            article_versions = {
                _normalize_text(item["article_task_id"]): self._latest_article_version_id(
                    connection, _normalize_text(item["article_task_id"])
                )
                for item in article_rows
            }
            article_versions = {key: value for key, value in article_versions.items() if key and value}
            if not article_versions:
                raise RuntimeError("没有可确认发布的文章版本。")
            connection.execute(
                "UPDATE publish_confirmations SET status = 'superseded', updated_at = ? WHERE project_id = ? AND status = 'active'",
                (confirmed_at, project_id),
            )
            confirmation_id = _stable_token(project_id, confirmed_at, prefix="publish-confirm")
            row = {
                "confirmation_id": confirmation_id,
                "project_id": project_id,
                "article_versions_json": _json_dumps(article_versions),
                "confirmed_by": _normalize_text(confirmed_by) or None,
                "confirmed_at": confirmed_at,
                "status": "active",
                "notes": _normalize_text(notes) or None,
                "created_at": confirmed_at,
                "updated_at": confirmed_at,
            }
            self._upsert(connection, "publish_confirmations", row, "confirmation_id")
            connection.commit()
        return {
            "db_path": str(self.db_path),
            "project_id": project_id,
            "confirmation": {**row, "confirmed": True, "article_versions": article_versions},
        }

    def _publish_gate_for_row(self, connection: sqlite3.Connection, row: sqlite3.Row) -> Dict[str, Any]:
        from .workflow_policy import evaluate_publish_gate

        article_task_id = _normalize_text(row["article_task_id"])
        article_version_id = self._latest_article_version_id(connection, article_task_id)
        quality_rows = connection.execute(
            """
            SELECT *
            FROM article_quality_checks
            WHERE project_id = ? AND article_task_id = ?
            ORDER BY checked_at DESC, created_at DESC, quality_check_id DESC
            """,
            (_normalize_text(row["project_id"]), article_task_id),
        ).fetchall()
        publishing_row = connection.execute(
            "SELECT setting_value FROM system_settings WHERE setting_key = 'publishing'"
        ).fetchone()
        publishing = _json_loads(publishing_row["setting_value"], {}) if publishing_row else {}
        return evaluate_publish_gate(
            {
                "article_task_id": article_task_id,
                "article_version_id": article_version_id,
                "quality_checks": [_row_to_dict(item) or {} for item in quality_rows],
                "confirmation": self._publish_confirmation_in_connection(
                    connection, _normalize_text(row["project_id"])
                ),
                "require_confirmation": publishing.get("require_confirm_publish") is not False,
            }
        )

    def publish_pending_tasks(
        self,
        *,
        project_id: str = "",
        publish_task_id: str = "",
        publish_task_ids: Optional[Sequence[str]] = None,
        limit: Optional[int] = None,
    ) -> Dict[str, Any]:
        from .services.publisher import publish_article

        normalized_publish_task_ids = [
            _normalize_text(item) for item in (publish_task_ids or []) if _normalize_text(item)
        ]
        status_filter = ("待发布", "待补发")
        query = (
            "SELECT * FROM publish_tasks WHERE status IN (?, ?)"
            + (" AND project_id = ?" if project_id else "")
            + (" AND publish_task_id = ?" if publish_task_id else "")
            + (
                f" AND publish_task_id IN ({', '.join('?' for _ in normalized_publish_task_ids)})"
                if normalized_publish_task_ids
                else ""
            )
            + " ORDER BY is_republish ASC, created_at ASC, publish_task_id ASC"
            + (" LIMIT ?" if limit is not None else "")
        )
        params: List[Any] = list(status_filter)
        if project_id:
            params.append(project_id)
        if publish_task_id:
            params.append(publish_task_id)
        if normalized_publish_task_ids:
            params.extend(normalized_publish_task_ids)
        if limit is not None:
            params.append(int(limit))

        processed: List[Dict[str, Any]] = []
        blocked: List[Dict[str, Any]] = []
        now_value = _now_iso()
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
            touched_projects = set()
            for row in rows:
                publish_task_id = _normalize_text(row["publish_task_id"])
                current_project_id = _normalize_text(row["project_id"])
                article_task_id = _normalize_text(row["article_task_id"])
                start_status = _normalize_text(row["status"])
                publish_gate = self._publish_gate_for_row(connection, row)
                if not publish_gate["ready"]:
                    blocked.append(
                        {
                            "publish_task_id": publish_task_id,
                            "project_id": current_project_id,
                            "article_task_id": article_task_id,
                            "status": "已阻断",
                            "blockers": publish_gate["blockers"],
                        }
                    )
                    continue
                claim_result = connection.execute(
                    """
                    UPDATE publish_tasks
                    SET status = ?,
                        updated_at = ?
                    WHERE publish_task_id = ?
                      AND status IN ('待发布', '待补发')
                    """,
                    ("发布中", now_value, publish_task_id),
                )
                if claim_result.rowcount != 1:
                    processed.append(
                        {
                            "publish_task_id": publish_task_id,
                            "project_id": current_project_id,
                            "status": "已跳过",
                            "skip_reason": "任务已被其他执行器抢占或状态已变化。",
                            "is_republish": bool(row["is_republish"]),
                        }
                    )
                    continue
                self._record_task_state_event(
                    connection,
                    project_id=current_project_id,
                    entity_type="publish_task",
                    entity_id=publish_task_id,
                    from_status=start_status,
                    to_status="发布中",
                    reason="publish_started",
                    metadata={"is_republish": bool(row["is_republish"])},
                    created_at=now_value,
                )
                connection.execute(
                    """
                    UPDATE article_tasks
                    SET status = ?,
                        updated_at = ?
                    WHERE article_task_id = ?
                    """,
                    ("发布中", now_value, article_task_id),
                )
                original_payload = _json_loads(row["payload_json"], {})
                try:
                    publish_result = publish_article(_row_to_dict(row) or {})
                except Exception as error:  # noqa: BLE001 - keep batch moving and record structured failure
                    publish_result = {
                        "ok": False,
                        "mode": "exception",
                        "vendor": _normalize_text(row["vendor_name"]),
                        "error_message": str(error),
                        "error_type": error.__class__.__name__,
                    }
                updated_payload = dict(original_payload) if isinstance(original_payload, dict) else {"payload": original_payload}
                updated_payload["publish_trace"] = publish_result
                updated_payload["last_publish_attempt_at"] = now_value
                final_status = "已发布" if publish_result.get("ok") else "发布失败"
                published_row = {
                    "publish_url": _normalize_text(publish_result.get("publish_url")),
                    "external_order_id": _normalize_text(publish_result.get("external_order_id")),
                    "status": final_status,
                    "published_at": now_value if publish_result.get("ok") else None,
                    "failure_reason": None if publish_result.get("ok") else _normalize_text(publish_result.get("error_message")),
                    "publication_mode": _normalize_text(publish_result.get("mode")) or "unknown",
                    "payload_json": _json_dumps(updated_payload),
                    "updated_at": now_value,
                }
                connection.execute(
                    """
                    UPDATE publish_tasks
                    SET publish_url = :publish_url,
                        external_order_id = :external_order_id,
                        status = :status,
                        published_at = :published_at,
                        failure_reason = :failure_reason,
                        publication_mode = :publication_mode,
                        payload_json = :payload_json,
                        updated_at = :updated_at
                    WHERE publish_task_id = :publish_task_id
                    """,
                    {**published_row, "publish_task_id": publish_task_id},
                )
                connection.execute(
                    """
                    UPDATE article_tasks
                    SET status = ?,
                        updated_at = ?
                    WHERE article_task_id = ?
                    """,
                    (
                        final_status,
                        now_value,
                        article_task_id,
                    ),
                )
                self._record_task_state_event(
                    connection,
                    project_id=current_project_id,
                    entity_type="publish_task",
                    entity_id=publish_task_id,
                    from_status="发布中",
                    to_status=final_status,
                    reason="publish_finished" if publish_result.get("ok") else "publish_failed",
                    metadata={
                        "vendor": _normalize_text(publish_result.get("vendor")),
                        "mode": _normalize_text(publish_result.get("mode")),
                        "error_message": _normalize_text(publish_result.get("error_message")),
                    },
                    created_at=now_value,
                )
                if not publish_result.get("ok"):
                    self._record_task_error_in_connection(
                        connection,
                        job_name="publish-pending-tasks",
                        project_id=current_project_id,
                        entity_type="publish_task",
                        entity_id=publish_task_id,
                        error=publish_result,
                        error_code="publish_failed",
                        retryable=True,
                        next_action="检查媒介接口、发布桥或回执后重试发布。",
                        context={"article_task_id": article_task_id},
                        created_at=now_value,
                    )
                receipt_row = self._upsert_publish_receipt(
                    connection,
                    project_id=current_project_id,
                    publish_task_id=publish_task_id,
                    article_task_id=article_task_id,
                    publish_url=published_row["publish_url"],
                    external_order_id=published_row["external_order_id"],
                    vendor_name=_normalize_text(publish_result.get("vendor")) or _normalize_text(row["vendor_name"]),
                    link_status="可访问" if publish_result.get("ok") else "发布失败",
                    checked_at=now_value,
                    notes=(
                        f"{_normalize_text(publish_result.get('mode')) or 'publish'} 自动回执"
                        if publish_result.get("ok")
                        else _normalize_text(publish_result.get("error_message")) or "发布失败"
                    ),
                )
                touched_projects.add(current_project_id)
                processed.append(
                    {
                        "publish_task_id": publish_task_id,
                        "project_id": current_project_id,
                        "status": published_row["status"],
                        "publish_url": published_row["publish_url"],
                        "receipt_id": receipt_row["receipt_id"],
                        "link_status": receipt_row["link_status"],
                        "is_republish": bool(row["is_republish"]),
                        "vendor": _normalize_text(publish_result.get("vendor")),
                        "mode": _normalize_text(publish_result.get("mode")),
                        "action_shape_id": _normalize_text(publish_result.get("action_shape_id")),
                        "action_stage": _normalize_text(publish_result.get("action_stage")),
                        "resolved_channel_id": _normalize_text(publish_result.get("resolved_channel_id")),
                        "resolved_platform_id": _normalize_text(publish_result.get("resolved_platform_id")),
                        "error_message": _normalize_text(publish_result.get("error_message")),
                    }
                )

            rollups = {item: self._refresh_project_rollups(connection, item) for item in touched_projects}
            connection.commit()

        return {
            "db_path": str(self.db_path),
            "processed_count": len(processed),
            "processed": processed,
            "blocked_count": len(blocked),
            "blocked": blocked,
            "rollups": rollups,
        }

    def run_detection_cycle(
        self,
        *,
        project_id: str = "",
        detection_task_id: str = "",
        checkpoint: str = "",
        force: bool = False,
        limit: Optional[int] = None,
    ) -> Dict[str, Any]:
        conditions = ["status = '待检测'"]
        params: List[Any] = []
        if project_id:
            conditions.append("project_id = ?")
            params.append(project_id)
        if detection_task_id:
            conditions.append("detection_task_id = ?")
            params.append(detection_task_id)
        if checkpoint:
            conditions.append("checkpoint = ?")
            params.append(checkpoint)
        if not force:
            conditions.append("scheduled_at <= ?")
            params.append(_now_iso())

        query = (
            "SELECT * FROM detection_tasks WHERE "
            + " AND ".join(conditions)
            + " ORDER BY scheduled_at ASC, detection_task_id ASC"
            + (" LIMIT ?" if limit is not None else "")
        )
        if limit is not None:
            params.append(int(limit))

        results: List[Dict[str, Any]] = []
        touched_projects = set()
        now_value = _now_iso()

        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
            for row in rows:
                detection_task_id = _normalize_text(row["detection_task_id"])
                current_project_id = _normalize_text(row["project_id"])
                start_status = _normalize_text(row["status"])
                claim_result = connection.execute(
                    """
                    UPDATE detection_tasks
                    SET status = ?,
                        updated_at = ?
                    WHERE detection_task_id = ?
                      AND status = '待检测'
                    """,
                    ("检测中", now_value, detection_task_id),
                )
                if claim_result.rowcount != 1:
                    results.append(
                        {
                            "detection_task_id": detection_task_id,
                            "project_id": current_project_id,
                            "judgement": "已跳过",
                            "action": "无需处理",
                            "skip_reason": "任务已被其他执行器抢占或状态已变化。",
                            "overall_score": 0.0,
                        }
                    )
                    continue
                self._record_task_state_event(
                    connection,
                    project_id=current_project_id,
                    entity_type="detection_task",
                    entity_id=detection_task_id,
                    from_status=start_status,
                    to_status="检测中",
                    reason="detection_started",
                    metadata={
                        "checkpoint": _normalize_text(row["checkpoint"]),
                        "platform": _normalize_text(row["platform"]),
                        "keyword": _normalize_text(row["keyword"]),
                    },
                    created_at=now_value,
                )
                try:
                    result = self._execute_detection_task(connection, row, detected_at=now_value)
                except Exception as error:  # noqa: BLE001 - record and continue batch
                    result = {
                        "detection_task_id": detection_task_id,
                        "project_id": current_project_id,
                        "judgement": "检测异常",
                        "action": "重试检测",
                        "overall_score": 0.0,
                        "error_message": str(error),
                    }
                    connection.execute(
                        """
                        UPDATE detection_tasks
                        SET status = ?,
                            detection_count = detection_count + 1,
                            last_detected_at = ?,
                            updated_at = ?
                        WHERE detection_task_id = ?
                        """,
                        ("检测失败", now_value, now_value, detection_task_id),
                    )
                    self._record_task_error_in_connection(
                        connection,
                        job_name="run-detection-cycle",
                        project_id=current_project_id,
                        entity_type="detection_task",
                        entity_id=detection_task_id,
                        error=error,
                        error_code="detection_failed",
                        retryable=True,
                        next_action="检查检测平台、无痕环境或登录状态后重试检测。",
                        context={
                            "checkpoint": _normalize_text(row["checkpoint"]),
                            "platform": _normalize_text(row["platform"]),
                            "keyword": _normalize_text(row["keyword"]),
                        },
                        created_at=now_value,
                    )
                final_status = "检测失败" if _normalize_text(result.get("judgement")) == "检测异常" else "已检测"
                if final_status == "检测失败":
                    connection.execute(
                        """
                        UPDATE detection_tasks
                        SET status = ?,
                            updated_at = ?
                        WHERE detection_task_id = ?
                        """,
                        (final_status, now_value, detection_task_id),
                    )
                    self._record_task_error_in_connection(
                        connection,
                        job_name="run-detection-cycle",
                        project_id=current_project_id,
                        entity_type="detection_task",
                        entity_id=detection_task_id,
                        error={
                            "error_code": "detection_failed",
                            "error_message": _normalize_text(result.get("error_message"))
                            or _normalize_text(result.get("action"))
                            or "检测异常",
                            "retryable": True,
                            "next_action": "检查检测平台、无痕环境或登录状态后重试检测。",
                        },
                        error_code="detection_failed",
                        retryable=True,
                        next_action="检查检测平台、无痕环境或登录状态后重试检测。",
                        context={
                            "checkpoint": _normalize_text(row["checkpoint"]),
                            "platform": _normalize_text(row["platform"]),
                            "keyword": _normalize_text(row["keyword"]),
                        },
                        created_at=now_value,
                    )
                self._record_task_state_event(
                    connection,
                    project_id=current_project_id,
                    entity_type="detection_task",
                    entity_id=detection_task_id,
                    from_status="检测中",
                    to_status=final_status,
                    reason="detection_failed" if final_status == "检测失败" else "detection_finished",
                    metadata={
                        "judgement": _normalize_text(result.get("judgement")),
                        "action": _normalize_text(result.get("action")),
                        "overall_score": result.get("overall_score"),
                    },
                    created_at=now_value,
                )
                results.append(result)
                touched_projects.add(current_project_id)

            republish_rows = []
            for current_project_id in touched_projects:
                republish_rows.extend(self._ensure_republish_tasks(connection, current_project_id, created_at=now_value))
            rollups = {item: self._refresh_project_rollups(connection, item) for item in touched_projects}
            connection.commit()

        return {
            "db_path": str(self.db_path),
            "detected_count": len(results),
            "results": results,
            "generated_republish_tasks": republish_rows,
            "rollups": rollups,
        }

    def list_project_summaries(self, *, limit: int = 50) -> Dict[str, Any]:
        limit = max(int(limit or 50), 1)
        rows: List[Dict[str, Any]] = []
        with self._connect() as connection:
            project_rows = connection.execute(
                """
                SELECT
                    p.*,
                    c.company_name,
                    c.overall_visibility,
                    c.doubao_visibility,
                    c.qianwen_visibility,
                    c.deepseek_visibility,
                    c.yuanbao_visibility,
                    c.baidu_visibility,
                    c.latest_detection_at,
                    c.latest_detection_batch,
                    c.latest_article_publish_at
                FROM projects p
                LEFT JOIN companies c ON c.company_id = p.company_id
                ORDER BY p.updated_at DESC, p.created_at DESC, p.project_id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            for project in project_rows:
                project_id = _normalize_text(project["project_id"])
                rollup = self._refresh_project_rollups(connection, project_id)
                due_schedule_items = self._project_due_schedule_items(connection, project_id)
                rows.append(
                    {
                        "project_id": project_id,
                        "project_name": _normalize_text(project["project_name"]),
                        "company_name": _normalize_text(project["company_name"]),
                        "customer_name": _normalize_text(project["customer_name"]),
                        "brand_name": _normalize_text(project["brand_name"]),
                        "product_or_service": _normalize_text(project["product_or_service"]),
                        "target_platforms": _json_loads(project["target_platforms_json"], []),
                        "platform_visibility": {
                            "豆包": float(project["doubao_visibility"] or 0),
                            "千问": float(project["qianwen_visibility"] or 0),
                            "DeepSeek": float(project["deepseek_visibility"] or 0),
                            "元宝": float(project["yuanbao_visibility"] or 0),
                            "文心一言": float(project["baidu_visibility"] or 0),
                        },
                        "status": _normalize_text(project["status"]),
                        "current_stage": _normalize_text(project["current_stage"]),
                        "package_type": _normalize_text(project["package_type"]),
                        "updated_at": _normalize_text(project["updated_at"]),
                        "created_at": _normalize_text(project["created_at"]),
                        "output_dir": _normalize_text(project["output_dir"]),
                        "rollup": rollup,
                        "due_schedule_items": due_schedule_items,
                        "due_schedule_count": len(due_schedule_items),
                    }
                )
            connection.commit()

        return {
            "db_path": str(self.db_path),
            "project_count": len(rows),
            "projects": rows,
        }

    def _project_due_schedule_items(
        self,
        connection: sqlite3.Connection,
        project_id: str,
        *,
        limit: int = 5,
    ) -> List[Dict[str, Any]]:
        project = connection.execute("SELECT * FROM projects WHERE project_id = ?", (project_id,)).fetchone()
        if project is None:
            return []
        now_value = _now_iso()
        rows = connection.execute(
            """
            SELECT * FROM company_schedule_items
            WHERE (
                    project_id = ?
                    OR (company_id = ? AND (project_id IS NULL OR project_id = ''))
                  )
              AND status NOT IN ('已完成', '完成', '取消', '已取消')
              AND due_at <= ?
            ORDER BY due_at ASC, created_at DESC
            LIMIT ?
            """,
            (project_id, _normalize_text(project["company_id"]), now_value, max(int(limit or 5), 1)),
        ).fetchall()
        return [_row_to_dict(item) for item in rows]

    def list_due_schedule_items(self, *, limit: int = 50, project_id: str = "") -> Dict[str, Any]:
        max_limit = max(int(limit or 50), 1)
        target_project_id = _normalize_text(project_id)
        items: List[Dict[str, Any]] = []
        with self._connect() as connection:
            if target_project_id:
                items = self._project_due_schedule_items(connection, target_project_id, limit=max_limit)
            else:
                project_rows = connection.execute(
                    """
                    SELECT project_id FROM projects
                    ORDER BY updated_at DESC, created_at DESC, project_id DESC
                    LIMIT ?
                    """,
                    (max_limit,),
                ).fetchall()
                for project in project_rows:
                    remaining = max_limit - len(items)
                    if remaining <= 0:
                        break
                    items.extend(
                        self._project_due_schedule_items(
                            connection,
                            _normalize_text(project["project_id"]),
                            limit=remaining,
                        )
                    )
        return {
            "db_path": str(self.db_path),
            "due_count": len(items),
            "schedule_items": items[:max_limit],
        }

    def _resolve_project_context(
        self,
        connection: sqlite3.Connection,
        *,
        project_id: str = "",
        company_id: str = "",
    ) -> tuple[sqlite3.Row, sqlite3.Row]:
        project_id = _normalize_text(project_id)
        company_id = _normalize_text(company_id)
        project = None
        if project_id:
            project = connection.execute("SELECT * FROM projects WHERE project_id = ?", (project_id,)).fetchone()
        elif company_id:
            company = connection.execute("SELECT * FROM companies WHERE company_id = ?", (company_id,)).fetchone()
            if company is not None and _normalize_text(company["active_project_id"]):
                project = connection.execute(
                    "SELECT * FROM projects WHERE project_id = ?",
                    (_normalize_text(company["active_project_id"]),),
                ).fetchone()
            if project is None:
                project = connection.execute(
                    """
                    SELECT * FROM projects
                    WHERE company_id = ?
                    ORDER BY updated_at DESC, created_at DESC, project_id DESC
                    LIMIT 1
                    """,
                    (company_id,),
                ).fetchone()
        if project is None:
            raise RuntimeError("未找到可用项目，请先选择公司或项目。")
        company = connection.execute(
            "SELECT * FROM companies WHERE company_id = ?",
            (_normalize_text(project["company_id"]),),
        ).fetchone()
        if company is None:
            raise RuntimeError("项目缺少公司记录。")
        return project, company

    def create_company_touchpoint(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        created_at = _now_iso()
        with self._connect() as connection:
            project, company = self._resolve_project_context(
                connection,
                project_id=_normalize_text(payload.get("project_id")),
                company_id=_normalize_text(payload.get("company_id")),
            )
            row = {
                "touchpoint_id": _normalize_text(payload.get("touchpoint_id"))
                or _stable_token(
                    project["project_id"],
                    payload.get("touchpoint_type"),
                    payload.get("summary"),
                    created_at,
                    prefix="touch",
                ),
                "company_id": _normalize_text(company["company_id"]),
                "project_id": _normalize_text(project["project_id"]),
                "touchpoint_type": _normalize_text(payload.get("touchpoint_type")) or "客户沟通",
                "summary": _normalize_text(payload.get("summary")) or "未填写沟通摘要",
                "owner": _normalize_text(payload.get("owner")) or None,
                "contact_at": _normalize_text(payload.get("contact_at")) or created_at,
                "next_follow_at": _normalize_text(payload.get("next_follow_at")) or None,
                "notes": _normalize_text(payload.get("notes")) or None,
                "created_at": created_at,
                "updated_at": created_at,
            }
            self._upsert(connection, "company_touchpoints", row, "touchpoint_id")
            connection.commit()
        return {"db_path": str(self.db_path), "touchpoint": row}

    def create_company_schedule_item(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        created_at = _now_iso()
        with self._connect() as connection:
            project, company = self._resolve_project_context(
                connection,
                project_id=_normalize_text(payload.get("project_id")),
                company_id=_normalize_text(payload.get("company_id")),
            )
            row = {
                "schedule_id": _normalize_text(payload.get("schedule_id"))
                or _stable_token(
                    project["project_id"],
                    payload.get("item_type"),
                    payload.get("title"),
                    payload.get("due_at"),
                    created_at,
                    prefix="sched",
                ),
                "company_id": _normalize_text(company["company_id"]),
                "project_id": _normalize_text(project["project_id"]),
                "item_type": _normalize_text(payload.get("item_type")) or "下次跟进",
                "title": _normalize_text(payload.get("title")) or "待办节点",
                "due_at": _normalize_text(payload.get("due_at")) or created_at,
                "status": _normalize_text(payload.get("status")) or "待处理",
                "owner": _normalize_text(payload.get("owner")) or None,
                "notes": _normalize_text(payload.get("notes")) or None,
                "created_at": created_at,
                "updated_at": created_at,
            }
            self._upsert(connection, "company_schedule_items", row, "schedule_id")
            connection.commit()
        return {"db_path": str(self.db_path), "schedule_item": row}

    def accept_suggested_schedule_items(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        created_at = _now_iso()
        with self._connect() as connection:
            project, company = self._resolve_project_context(
                connection,
                project_id=_normalize_text(payload.get("project_id")),
                company_id=_normalize_text(payload.get("company_id")),
            )
            snapshot = self.build_project_snapshot(_normalize_text(project["project_id"]))
            suggestions = self._derive_schedule_suggestions(snapshot)
            accepted: List[Dict[str, Any]] = []
            skipped: List[Dict[str, Any]] = []
            for suggestion in suggestions:
                item_type = _normalize_text(suggestion.get("item_type"))
                schedule_id = _normalize_text(suggestion.get("schedule_id")) or _stable_token(
                    project["project_id"],
                    item_type,
                    suggestion.get("title"),
                    suggestion.get("due_at"),
                    prefix="sched_suggest",
                )
                exists = connection.execute(
                    """
                    SELECT schedule_id FROM company_schedule_items
                    WHERE schedule_id = ?
                       OR (project_id = ? AND item_type = ? AND title = ?)
                    LIMIT 1
                    """,
                    (
                        schedule_id,
                        _normalize_text(project["project_id"]),
                        item_type,
                        _normalize_text(suggestion.get("title")),
                    ),
                ).fetchone()
                if exists is not None:
                    skipped.append({**suggestion, "schedule_id": schedule_id})
                    continue
                row = {
                    "schedule_id": schedule_id,
                    "company_id": _normalize_text(company["company_id"]),
                    "project_id": _normalize_text(project["project_id"]),
                    "item_type": item_type or "下次跟进",
                    "title": _normalize_text(suggestion.get("title")) or "系统建议节点",
                    "due_at": _normalize_text(suggestion.get("due_at")) or created_at,
                    "status": _normalize_text(suggestion.get("status")) or "建议",
                    "owner": _normalize_text(suggestion.get("owner")) or None,
                    "notes": _normalize_text(suggestion.get("notes")) or None,
                    "created_at": created_at,
                    "updated_at": created_at,
                }
                self._upsert(connection, "company_schedule_items", row, "schedule_id")
                accepted.append(row)
            connection.commit()
        return {
            "db_path": str(self.db_path),
            "accepted_count": len(accepted),
            "skipped_count": len(skipped),
            "schedule_items": accepted,
            "skipped_items": skipped,
        }

    def update_company_schedule_item_status(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        schedule_id = _normalize_text(payload.get("schedule_id"))
        if not schedule_id:
            raise RuntimeError("缺少 schedule_id。")
        status = _normalize_text(payload.get("status")) or "已完成"
        updated_at = _now_iso()
        with self._connect() as connection:
            project, company = self._resolve_project_context(
                connection,
                project_id=_normalize_text(payload.get("project_id")),
                company_id=_normalize_text(payload.get("company_id")),
            )
            row = connection.execute(
                """
                SELECT * FROM company_schedule_items
                WHERE schedule_id = ?
                  AND (
                        project_id = ?
                        OR (company_id = ? AND (project_id IS NULL OR project_id = ''))
                      )
                LIMIT 1
                """,
                (schedule_id, _normalize_text(project["project_id"]), _normalize_text(company["company_id"])),
            ).fetchone()
            if row is None:
                raise RuntimeError("未找到当前项目的计划节点。")
            notes = _normalize_text(payload.get("notes"))
            next_notes = _normalize_text(row["notes"])
            if notes:
                next_notes = f"{next_notes}\n{notes}".strip()
            connection.execute(
                """
                UPDATE company_schedule_items
                SET status = ?,
                    notes = ?,
                    updated_at = ?
                WHERE schedule_id = ?
                """,
                (status, next_notes or None, updated_at, schedule_id),
            )
            connection.commit()
            updated = connection.execute(
                "SELECT * FROM company_schedule_items WHERE schedule_id = ?",
                (schedule_id,),
            ).fetchone()
        return {
            "db_path": str(self.db_path),
            "schedule_item": _row_to_dict(updated) if updated else {},
        }

    def create_article_quality_check(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        created_at = _now_iso()
        project_id = _normalize_text(payload.get("project_id"))
        article_task_id = _normalize_text(payload.get("article_task_id"))
        if not article_task_id:
            raise RuntimeError("缺少 article_task_id。")
        with self._connect() as connection:
            project, _company = self._resolve_project_context(connection, project_id=project_id)
            article = connection.execute(
                "SELECT * FROM article_tasks WHERE article_task_id = ? AND project_id = ?",
                (article_task_id, _normalize_text(project["project_id"])),
            ).fetchone()
            if article is None:
                raise RuntimeError("未找到要质检的文章。")
            row = {
                "quality_check_id": _normalize_text(payload.get("quality_check_id"))
                or _stable_token(article_task_id, created_at, payload.get("check_status"), prefix="qc"),
                "project_id": _normalize_text(project["project_id"]),
                "article_task_id": article_task_id,
                "article_version_id": _normalize_text(payload.get("article_version_id"))
                or self._latest_article_version_id(connection, article_task_id),
                "check_status": _normalize_text(payload.get("check_status")) or "待修复",
                "score": float(payload.get("score") or 0),
                "issues_json": _json_dumps(payload.get("issues") if isinstance(payload.get("issues"), list) else []),
                "suggestions_json": _json_dumps(
                    payload.get("suggestions") if isinstance(payload.get("suggestions"), list) else []
                ),
                "checked_at": _normalize_text(payload.get("checked_at")) or created_at,
                "created_at": created_at,
                "updated_at": created_at,
            }
            self._upsert(connection, "article_quality_checks", row, "quality_check_id")
            connection.commit()
        return {"db_path": str(self.db_path), "quality_check": row}

    def create_publish_receipt(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        created_at = _now_iso()
        with self._connect() as connection:
            project, _company = self._resolve_project_context(
                connection,
                project_id=_normalize_text(payload.get("project_id")),
                company_id=_normalize_text(payload.get("company_id")),
            )
            publish_task_id = _normalize_text(payload.get("publish_task_id"))
            article_task_id = _normalize_text(payload.get("article_task_id"))
            publish_task = None
            if publish_task_id:
                publish_task = connection.execute(
                    "SELECT * FROM publish_tasks WHERE publish_task_id = ? AND project_id = ?",
                    (publish_task_id, _normalize_text(project["project_id"])),
                ).fetchone()
                if publish_task is None:
                    raise RuntimeError("未找到要记录回执的发文任务。")
                article_task_id = article_task_id or _normalize_text(publish_task["article_task_id"])
            row = self._upsert_publish_receipt(
                connection,
                project_id=_normalize_text(project["project_id"]),
                publish_task_id=publish_task_id,
                article_task_id=article_task_id,
                publish_url=_normalize_text(payload.get("publish_url"))
                or (_normalize_text(publish_task["publish_url"]) if publish_task else ""),
                external_order_id=_normalize_text(payload.get("external_order_id"))
                or (_normalize_text(publish_task["external_order_id"]) if publish_task else ""),
                vendor_name=_normalize_text(payload.get("vendor_name"))
                or (_normalize_text(publish_task["vendor_name"]) if publish_task else ""),
                link_status=_normalize_text(payload.get("link_status")) or "待检查",
                checked_at=_normalize_text(payload.get("checked_at")) or created_at,
                notes=_normalize_text(payload.get("notes")),
                receipt_id=_normalize_text(payload.get("receipt_id")),
            )
            if publish_task_id:
                link_status = _normalize_text(row["link_status"])
                status_text = link_status.lower()
                is_failure = bool(
                    re.search(r"失败|异常|404|失效|断链|不可访问|failed|error", link_status, re.IGNORECASE)
                    or status_text in {"fail", "failed", "error"}
                )
                is_indexed = bool(re.search(r"已收录|收录成功|indexed", link_status, re.IGNORECASE))
                is_published = bool(
                    is_indexed
                    or re.search(r"已发布|可访问|正常|发布成功|live|ok|success|published", link_status, re.IGNORECASE)
                )
                publish_status = None
                article_status = None
                if is_failure:
                    publish_status = "发布失败"
                    article_status = "发布失败"
                elif is_published:
                    publish_status = "已发布"
                    article_status = "已发布"
                update_values = {
                    "publish_task_id": publish_task_id,
                    "publish_url": row["publish_url"] or "",
                    "external_order_id": row["external_order_id"] or "",
                    "status": publish_status,
                    "is_indexed": 1 if is_indexed else 0,
                    "is_failure": 1 if is_failure else 0,
                    "is_published": 1 if is_published else 0,
                    "indexed_at": row["checked_at"] if is_indexed else None,
                    "published_at": row["checked_at"] if is_published else None,
                    "failure_reason": (row["notes"] or link_status) if is_failure else None,
                    "updated_at": created_at,
                }
                connection.execute(
                    """
                    UPDATE publish_tasks
                    SET publish_url = COALESCE(NULLIF(?, ''), publish_url),
                        external_order_id = COALESCE(NULLIF(?, ''), external_order_id),
                        status = COALESCE(?, status),
                        indexed = CASE
                            WHEN ? = 1 THEN 1
                            WHEN ? = 1 THEN 0
                            ELSE indexed
                        END,
                        indexed_at = CASE WHEN ? = 1 THEN COALESCE(?, indexed_at) ELSE indexed_at END,
                        published_at = COALESCE(published_at, ?),
                        failure_reason = CASE
                            WHEN ? = 1 THEN ?
                            WHEN ? = 1 THEN NULL
                            ELSE failure_reason
                        END,
                        updated_at = ?
                    WHERE publish_task_id = ?
                    """,
                    (
                        update_values["publish_url"],
                        update_values["external_order_id"],
                        update_values["status"],
                        update_values["is_indexed"],
                        update_values["is_failure"],
                        update_values["is_indexed"],
                        update_values["indexed_at"],
                        update_values["published_at"],
                        update_values["is_failure"],
                        update_values["failure_reason"],
                        update_values["is_published"],
                        update_values["updated_at"],
                        update_values["publish_task_id"],
                    ),
                )
                if article_task_id and article_status:
                    connection.execute(
                        """
                        UPDATE article_tasks
                        SET status = ?,
                            updated_at = ?
                        WHERE article_task_id = ?
                        """,
                        (article_status, created_at, article_task_id),
                    )
                self._refresh_project_rollups(connection, _normalize_text(project["project_id"]))
            connection.commit()
        return {"db_path": str(self.db_path), "publish_receipt": row}

    def run_link_health_check(self, payload: Dict[str, Any], probe_func: Any) -> Dict[str, Any]:
        checked_at = _now_iso()
        limit = int(payload.get("limit") or 50)
        limit = max(1, min(limit, 200))
        with self._connect() as connection:
            project, _company = self._resolve_project_context(
                connection,
                project_id=_normalize_text(payload.get("project_id")),
                company_id=_normalize_text(payload.get("company_id")),
            )
            project_id = _normalize_text(project["project_id"])
            receipts = self._select_workspace_rows(
                connection,
                """
                SELECT pr.*, pt.title
                FROM publish_receipts pr
                LEFT JOIN publish_tasks pt ON pt.publish_task_id = pr.publish_task_id
                WHERE pr.project_id = ?
                ORDER BY pr.checked_at DESC, pr.created_at DESC
                LIMIT ?
                """,
                (project_id, limit),
            )
            if not receipts:
                publish_rows = self._select_workspace_rows(
                    connection,
                    """
                    SELECT * FROM publish_tasks
                    WHERE project_id = ?
                    ORDER BY updated_at DESC, created_at DESC
                    LIMIT ?
                    """,
                    (project_id, limit),
                )
                receipts = self._derive_publish_receipts(publish_rows)

            checked_rows: List[Dict[str, Any]] = []
            healthy = 0
            broken = 0
            pending = 0
            for receipt in receipts:
                publish_url = _normalize_text(receipt.get("publish_url"))
                if not publish_url:
                    probe = {
                        "ok": False,
                        "status": 0,
                        "link_status": "缺少链接",
                        "message": "回执没有发布链接，无法巡检。",
                    }
                else:
                    probe = probe_func(publish_url)
                link_status = _normalize_text(probe.get("link_status")) or ("可访问" if probe.get("ok") else "不可访问")
                notes = _normalize_text(probe.get("message")) or _normalize_text(receipt.get("notes"))
                row = self._upsert_publish_receipt(
                    connection,
                    project_id=project_id,
                    publish_task_id=_normalize_text(receipt.get("publish_task_id")),
                    article_task_id=_normalize_text(receipt.get("article_task_id")),
                    publish_url=publish_url,
                    external_order_id=_normalize_text(receipt.get("external_order_id")),
                    vendor_name=_normalize_text(receipt.get("vendor_name")),
                    link_status=link_status,
                    checked_at=checked_at,
                    notes=notes,
                    receipt_id=_normalize_text(receipt.get("receipt_id")).removeprefix("derived-"),
                )
                checked_rows.append({**row, "probe": probe})
                if re.search(r"可访问|正常|已收录|live|ok|success", link_status, re.IGNORECASE):
                    healthy += 1
                elif re.search(r"失败|异常|404|失效|断链|不可访问|缺少链接|failed|error", link_status, re.IGNORECASE):
                    broken += 1
                else:
                    pending += 1

            self._refresh_project_rollups(connection, project_id)
            connection.commit()
        return {
            "db_path": str(self.db_path),
            "project_id": project_id,
            "checked_at": checked_at,
            "checked_count": len(checked_rows),
            "healthy_count": healthy,
            "broken_count": broken,
            "pending_count": pending,
            "receipts": checked_rows,
        }

    def _workspace_project_id(self, *, project_id: str = "", company_id: str = "") -> str:
        with self._connect() as connection:
            project, _company = self._resolve_project_context(
                connection,
                project_id=project_id,
                company_id=company_id,
            )
            return _normalize_text(project["project_id"])

    def _select_workspace_rows(
        self,
        connection: sqlite3.Connection,
        sql: str,
        params: Sequence[Any],
    ) -> List[Dict[str, Any]]:
        return [_row_to_dict(row) or {} for row in connection.execute(sql, tuple(params)).fetchall()]

    def _table_exists(self, connection: sqlite3.Connection, table_name: str) -> bool:
        return (
            connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ? LIMIT 1",
                (table_name,),
            ).fetchone()
            is not None
        )

    def _derive_schedule_suggestions(self, snapshot: Dict[str, Any]) -> List[Dict[str, Any]]:
        project = snapshot.get("project", {})
        rollup = snapshot.get("rollup", {})
        start_date = _normalize_text(project.get("start_date")) or _now_iso()
        latest_detection = _normalize_text(rollup.get("latest_detection_at")) or _normalize_text(project.get("updated_at")) or start_date
        suggestions = [
            {
                "schedule_id": f"suggest-detect-{project.get('project_id', '')}",
                "item_type": "下次检测",
                "title": "发文后检测 T+1 / T+3 / T+7",
                "due_at": latest_detection,
                "status": "建议",
                "owner": "",
                "notes": "发布后按 T+1、T+3、T+7 或周检节奏复查 AI 曝光；无痕环境必须先验证。",
                "source": "system_suggestion",
            },
            {
                "schedule_id": f"suggest-weekly-{project.get('project_id', '')}",
                "item_type": "周检",
                "title": "周检复测与链接存活确认",
                "due_at": _plus_days(latest_detection, 7),
                "status": "建议",
                "owner": "",
                "notes": "对存活链接、收录状态和低曝光词做每周巡检。",
                "source": "system_suggestion",
            },
            {
                "schedule_id": f"suggest-monthly-{project.get('project_id', '')}",
                "item_type": "月检",
                "title": "月检复盘与媒介策略调整",
                "due_at": _plus_days(latest_detection, 30),
                "status": "建议",
                "owner": "",
                "notes": "汇总月度曝光、提及、补发和媒介性价比，调整下月策略。",
                "source": "system_suggestion",
            },
            {
                "schedule_id": f"suggest-feedback-{project.get('project_id', '')}",
                "item_type": "客户反馈",
                "title": "整理曝光结果并反馈客户",
                "due_at": _normalize_text(project.get("end_date")) or _plus_days(start_date, 7),
                "status": "建议",
                "owner": "",
                "notes": "默认按整体曝光 >=50%、豆包曝光 >=50% 做阶段验收说明。",
                "source": "system_suggestion",
            },
        ]
        if rollup.get("publish_failed_count"):
            suggestions.append(
                {
                    "schedule_id": f"suggest-publish-fix-{project.get('project_id', '')}",
                    "item_type": "失败处理",
                    "title": "处理失败发文和替代媒体",
                    "due_at": _now_iso(),
                    "status": "建议",
                    "owner": "",
                    "notes": "存在发布失败任务，应记录失败原因、替代媒体和重试状态。",
                    "source": "system_suggestion",
                }
            )
        if int(rollup.get("low_exposure_count") or 0) > 0:
            suggestions.append(
                {
                    "schedule_id": f"suggest-low-exposure-{project.get('project_id', '')}",
                    "item_type": "低曝光处理",
                    "title": "处理低曝光词和复投建议",
                    "due_at": latest_detection,
                    "status": "建议",
                    "owner": "",
                    "notes": "当前存在低曝光词，需要补发、替换媒介或重做摘要。",
                    "source": "system_suggestion",
                }
            )
        return suggestions

    def _derive_quality_checks(self, article_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for article in article_rows:
            review = article.get("review_json") if isinstance(article.get("review_json"), dict) else {}
            local_review = article.get("local_review_json") if isinstance(article.get("local_review_json"), dict) else {}
            llm_review = article.get("llm_review_json") if isinstance(article.get("llm_review_json"), dict) else {}
            issues: List[str] = []
            suggestions: List[str] = []
            for review_payload in (review, local_review, llm_review):
                if not isinstance(review_payload, dict):
                    continue
                issues.extend(str(item).strip() for item in review_payload.get("issues", []) if str(item).strip())
                suggestions.extend(
                    str(item).strip()
                    for item in review_payload.get("rewrite_advice", review_payload.get("suggestions", []))
                    if str(item).strip()
                )
            title = _normalize_text(article.get("title"))
            body = _normalize_text(article.get("body_markdown"))
            if title and body and not body.lstrip().startswith(title):
                issues.append("标题与正文首行可能不一致")
            if int(article.get("used_fallback") or 0):
                issues.append("文章使用了模板兜底，需要人工复查")
            score = (
                review.get("score")
                or local_review.get("score")
                or llm_review.get("score")
                or review.get("local_score")
                or 0
            )
            try:
                score_value = float(score or 0)
            except (TypeError, ValueError):
                score_value = 0.0
            passed = bool(review.get("pass") or local_review.get("pass") or llm_review.get("pass"))
            rows.append(
                {
                    "quality_check_id": f"derived-{article.get('article_task_id', '')}",
                    "project_id": article.get("project_id", ""),
                    "article_task_id": article.get("article_task_id", ""),
                    "title": title,
                    "keyword": article.get("keyword", ""),
                    "check_status": "通过" if passed and not issues else "需复查",
                    "score": score_value,
                    "issues": sorted(set(issues)),
                    "suggestions": sorted(set(suggestions)),
                    "checked_at": article.get("updated_at") or article.get("created_at") or "",
                    "source": "article_review",
                }
            )
        return rows

    def _derive_publish_receipts(self, publish_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for item in publish_rows:
            failure_reason = _normalize_text(item.get("failure_reason"))
            status = _normalize_text(item.get("status"))
            publish_url = _normalize_text(item.get("publish_url"))
            if failure_reason:
                link_status = "失败"
            elif publish_url and int(item.get("indexed") or 0):
                link_status = "已收录"
            elif publish_url:
                link_status = "已发布待收录"
            else:
                link_status = status or "待发布"
            rows.append(
                {
                    "receipt_id": f"derived-{item.get('publish_task_id', '')}",
                    "project_id": item.get("project_id", ""),
                    "publish_task_id": item.get("publish_task_id", ""),
                    "article_task_id": item.get("article_task_id", ""),
                    "title": item.get("title", ""),
                    "publish_url": publish_url,
                    "external_order_id": item.get("external_order_id", ""),
                    "vendor_name": item.get("vendor_name", ""),
                    "link_status": link_status,
                    "checked_at": item.get("indexed_at") or item.get("published_at") or item.get("updated_at") or "",
                    "notes": failure_reason or item.get("notes", ""),
                    "source": "publish_task",
                }
            )
        return rows

    def _upsert_publish_receipt(
        self,
        connection: sqlite3.Connection,
        *,
        project_id: str,
        publish_task_id: str = "",
        article_task_id: str = "",
        publish_url: str = "",
        external_order_id: str = "",
        vendor_name: str = "",
        link_status: str = "",
        checked_at: str = "",
        notes: str = "",
        receipt_id: str = "",
    ) -> Dict[str, Any]:
        checked_at = _normalize_text(checked_at) or _now_iso()
        row = {
            "receipt_id": _normalize_text(receipt_id)
            or _stable_token(project_id, publish_task_id, article_task_id, publish_url, prefix="receipt"),
            "project_id": _normalize_text(project_id),
            "publish_task_id": _normalize_text(publish_task_id) or None,
            "article_task_id": _normalize_text(article_task_id) or None,
            "publish_url": _normalize_text(publish_url) or None,
            "external_order_id": _normalize_text(external_order_id) or None,
            "vendor_name": _normalize_text(vendor_name) or None,
            "link_status": _normalize_text(link_status) or "待检查",
            "checked_at": checked_at,
            "notes": _normalize_text(notes) or None,
            "created_at": checked_at,
            "updated_at": checked_at,
        }
        self._upsert(connection, "publish_receipts", row, "receipt_id")
        return row

    def _quality_summary(self, checks: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        total = len(checks)
        pass_count = len([item for item in checks if _normalize_text(item.get("check_status")) in {"通过", "合格"}])
        issue_count = sum(len(item.get("issues") or _json_loads(item.get("issues_json"), [])) for item in checks)
        average_score = round(sum(float(item.get("score") or 0) for item in checks) / total, 2) if total else 0
        return {
            "total": total,
            "pass_count": pass_count,
            "risk_count": max(total - pass_count, 0),
            "issue_count": issue_count,
            "average_score": average_score,
        }

    def build_company_workspace(self, *, project_id: str = "", company_id: str = "") -> Dict[str, Any]:
        resolved_project_id = self._workspace_project_id(project_id=project_id, company_id=company_id)
        snapshot = self.build_project_snapshot(resolved_project_id)
        company = snapshot.get("company", {})
        project = snapshot.get("project", {})
        rollup = snapshot.get("rollup", {})
        with self._connect() as connection:
            touchpoints = self._select_workspace_rows(
                connection,
                """
                SELECT * FROM company_touchpoints
                WHERE company_id = ? OR project_id = ?
                ORDER BY contact_at DESC, created_at DESC
                LIMIT 80
                """,
                (company.get("company_id", ""), resolved_project_id),
            )
            schedule_items = self._select_workspace_rows(
                connection,
                """
                SELECT * FROM company_schedule_items
                WHERE project_id = ?
                   OR (company_id = ? AND (project_id IS NULL OR project_id = ''))
                ORDER BY due_at ASC, created_at DESC
                LIMIT 80
                """,
                (resolved_project_id, company.get("company_id", "")),
            )
        operations = {
            "recent_touchpoints": touchpoints,
            "schedule_items": schedule_items,
            "suggested_schedule_items": self._derive_schedule_suggestions(snapshot),
            "next_follow_at": next((item.get("next_follow_at") for item in touchpoints if item.get("next_follow_at")), ""),
            "next_schedule_at": next((item.get("due_at") for item in schedule_items if item.get("status") != "已完成"), ""),
            "current_risks": [
                item
                for item in [
                    "整体曝光低于 50%" if float(rollup.get("overall_visibility") or 0) < 0.5 else "",
                    "豆包曝光低于 50%" if float(company.get("doubao_visibility") or 0) < 0.5 else "",
                    "存在发布失败任务" if int(rollup.get("publish_failed_count") or 0) > 0 else "",
                    "存在未发布文章" if int(rollup.get("pending_publish_count") or 0) > 0 else "",
                    "存在断链或巡检异常" if int(rollup.get("broken_link_count") or 0) > 0 else "",
                ]
                if item
            ],
        }
        return {
            "generated_at": _now_iso(),
            "db_path": str(self.db_path),
            "company": company,
            "project": project,
            "profiles": snapshot.get("company_profiles", []),
            "brand_facts": snapshot.get("brand_facts", []),
            "keywords": snapshot.get("keywords", []),
            "competitors": ((snapshot.get("strategy_snapshot") or {}).get("snapshot") or {}).get("competitors", []),
            "metrics": {
                "package_type": project.get("package_type") or company.get("package_type"),
                "project_status": project.get("status"),
                "delivery_status": rollup.get("delivery_status"),
                "next_action": rollup.get("next_action"),
                "overall_visibility": rollup.get("overall_visibility", 0),
                "doubao_visibility": company.get("doubao_visibility", 0),
                "met_keywords": rollup.get("met_keywords", 0),
                "total_keywords": rollup.get("total_keywords", 0),
                "latest_detection_at": rollup.get("latest_detection_at"),
                "latest_published_at": rollup.get("latest_published_at"),
            },
            "operations": operations,
        }

    def build_content_workspace(self, *, project_id: str = "", company_id: str = "") -> Dict[str, Any]:
        resolved_project_id = self._workspace_project_id(project_id=project_id, company_id=company_id)
        snapshot = self.build_project_snapshot(resolved_project_id)
        article_rows = snapshot.get("article_tasks", [])
        publish_rows = snapshot.get("publish_tasks", [])
        with self._connect() as connection:
            article_versions = self._select_workspace_rows(
                connection,
                """
                SELECT av.*
                FROM article_versions av
                JOIN article_tasks at ON at.article_task_id = av.article_task_id
                WHERE at.project_id = ?
                ORDER BY av.created_at DESC, av.version_no DESC
                LIMIT 120
                """,
                (resolved_project_id,),
            )
            quality_checks = self._select_workspace_rows(
                connection,
                """
                SELECT qc.*, at.title, at.keyword
                FROM article_quality_checks qc
                LEFT JOIN article_tasks at ON at.article_task_id = qc.article_task_id
                WHERE qc.project_id = ?
                ORDER BY qc.checked_at DESC, qc.created_at DESC
                LIMIT 120
                """,
                (resolved_project_id,),
            )
            publish_receipts = self._select_workspace_rows(
                connection,
                """
                SELECT pr.*, pt.title
                FROM publish_receipts pr
                LEFT JOIN publish_tasks pt ON pt.publish_task_id = pr.publish_task_id
                WHERE pr.project_id = ?
                ORDER BY pr.checked_at DESC, pr.created_at DESC
                LIMIT 120
                """,
                (resolved_project_id,),
            )
        derived_checks = self._derive_quality_checks(article_rows)
        derived_receipts = self._derive_publish_receipts(publish_rows)
        actual_check_ids = {_normalize_text(item.get("article_task_id")) for item in quality_checks}
        all_checks = list(quality_checks) + [
            item for item in derived_checks
            if _normalize_text(item.get("article_task_id")) not in actual_check_ids
        ]
        actual_receipt_ids = {_normalize_text(item.get("publish_task_id")) for item in publish_receipts}
        all_receipts = list(publish_receipts) + [
            item for item in derived_receipts
            if _normalize_text(item.get("publish_task_id")) not in actual_receipt_ids
        ]
        return {
            "generated_at": _now_iso(),
            "db_path": str(self.db_path),
            "company": snapshot.get("company", {}),
            "project": snapshot.get("project", {}),
            "strategy": {
                "brand_facts": snapshot.get("brand_facts", []),
                "keywords": snapshot.get("keywords", []),
                "channel_plans": snapshot.get("channel_plans", []),
                "target_platforms": _json_loads(snapshot.get("project", {}).get("target_platforms_json"), []),
                "regions": _json_loads(snapshot.get("project", {}).get("regions_json"), []),
                "strategy_snapshot_id": (snapshot.get("strategy_snapshot") or {}).get("strategy_snapshot_id", ""),
                "strategy_snapshot": (snapshot.get("strategy_snapshot") or {}).get("snapshot", {}),
            },
            "articles": article_rows,
            "article_versions": article_versions,
            "quality_checks": all_checks,
            "quality_summary": self._quality_summary(all_checks),
            "publish_tasks": publish_rows,
            "publish_receipts": all_receipts,
            "publish_overview": snapshot.get("publish_overview", {}),
            "rollup": snapshot.get("rollup", {}),
        }

    def build_delivery_workspace(self, *, project_id: str = "", company_id: str = "") -> Dict[str, Any]:
        resolved_project_id = self._workspace_project_id(project_id=project_id, company_id=company_id)
        snapshot = self.build_project_snapshot(resolved_project_id)
        rollup = snapshot.get("rollup", {})
        company = snapshot.get("company", {})
        with self._connect() as connection:
            publish_receipts = self._select_workspace_rows(
                connection,
                """
                SELECT pr.*, pt.title
                FROM publish_receipts pr
                LEFT JOIN publish_tasks pt ON pt.publish_task_id = pr.publish_task_id
                WHERE pr.project_id = ?
                ORDER BY pr.checked_at DESC, pr.created_at DESC
                LIMIT 120
                """,
                (resolved_project_id,),
            )
            exposure_sessions: List[Dict[str, Any]] = []
            if self._table_exists(connection, "exposure_sessions"):
                exposure_sessions = self._select_workspace_rows(
                    connection,
                    """
                    SELECT * FROM exposure_sessions
                    WHERE source_project_id = ?
                    ORDER BY updated_at DESC, created_at DESC
                    LIMIT 80
                    """,
                    (resolved_project_id,),
                )
        link_checks = publish_receipts or self._derive_publish_receipts(snapshot.get("publish_tasks", []))
        overall_pass = float(rollup.get("overall_visibility") or 0) >= 0.5
        doubao_pass = float(company.get("doubao_visibility") or 0) >= 0.5
        low_keywords = [
            item
            for item in snapshot.get("keywords", [])
            if float(item.get("exposure_rate") or 0) < 0.5 or float(item.get("mention_rate") or 0) < 0.5
        ]
        republish_advice = []
        if not overall_pass:
            republish_advice.append("整体曝光低于 50%，优先补发低曝光核心词。")
        if not doubao_pass:
            republish_advice.append("豆包曝光低于 50%，优先围绕豆包可引用来源补发。")
        if int(rollup.get("publish_failed_count") or 0) > 0:
            republish_advice.append("存在发布失败任务，先补齐发布回执并替换同价位媒体。")
        if low_keywords:
            republish_advice.append("低曝光词：" + "、".join(item.get("keyword", "") for item in low_keywords[:8]))
        return {
            "generated_at": _now_iso(),
            "db_path": str(self.db_path),
            "company": company,
            "project": snapshot.get("project", {}),
            "scorecard": {
                "overall_visibility": rollup.get("overall_visibility", 0),
                "doubao_visibility": company.get("doubao_visibility", 0),
                "average_exposure": rollup.get("average_exposure", 0),
                "average_mention": rollup.get("average_mention", 0),
                "brand_hit_keywords": rollup.get("met_keywords", 0),
                "total_keywords": rollup.get("total_keywords", 0),
                "best_rank": min(
                    [
                        int(item.get("ranking_position"))
                        for item in snapshot.get("detection_results", [])
                        if item.get("ranking_position")
                    ]
                    or [None],
                    key=lambda value: value if value is not None else 999999,
                ),
                "overall_threshold": 0.5,
                "doubao_threshold": 0.5,
                "overall_pass": overall_pass,
                "doubao_pass": doubao_pass,
                "delivery_status": rollup.get("delivery_status"),
                "next_action": rollup.get("next_action"),
            },
            "detection_tasks": snapshot.get("detection_tasks", []),
            "detection_results": snapshot.get("detection_results", []),
            "delivery_record": snapshot.get("delivery_record", {}),
            "exposure_sessions": exposure_sessions,
            "link_checks": link_checks,
            "low_exposure_keywords": low_keywords,
            "republish_advice": republish_advice or ["当前指标达到默认验收线，进入报告整理和客户反馈。"],
        }

    def _execute_detection_task(
        self,
        connection: sqlite3.Connection,
        row: sqlite3.Row,
        *,
        detected_at: str,
    ) -> Dict[str, Any]:
        from .services.detector import (
            analyze_detection_capture,
            build_detection_question,
            run_browser_detection,
            supports_real_detection,
        )

        project = connection.execute(
            "SELECT * FROM projects WHERE project_id = ?",
            (_normalize_text(row["project_id"]),),
        ).fetchone()
        keyword_row = connection.execute(
            "SELECT * FROM keywords WHERE keyword_id = ?",
            (_normalize_text(row["keyword_id"]),),
        ).fetchone()
        published_rows = connection.execute(
            """
            SELECT * FROM publish_tasks
            WHERE project_id = ? AND keyword_id = ? AND status = '已发布'
            ORDER BY published_at DESC, updated_at DESC
            """,
            (_normalize_text(row["project_id"]), _normalize_text(row["keyword_id"])),
        ).fetchall()

        if supports_real_detection(_normalize_text(row["platform"])):
            question_text = build_detection_question(
                keyword=_normalize_text(row["keyword"]),
                product_or_service=_normalize_text(project["product_or_service"]) if project else "",
                region=_normalize_text(keyword_row["region"]) if keyword_row else "",
            )
            published_seeds = [
                {
                    "title": _normalize_text(item["title"]),
                    "url": _normalize_text(item["publish_url"]),
                    "mediaName": _normalize_text(item["channel_name"]),
                }
                for item in published_rows
            ]
            capture = run_browser_detection(
                platform_name=_normalize_text(row["platform"]),
                question_text=question_text,
                project_id=_normalize_text(row["project_id"]),
                detection_task_id=_normalize_text(row["detection_task_id"]),
                detected_at=detected_at,
                payload={
                    "projectName": _normalize_text(project["project_name"]) if project else "",
                    "companyName": _normalize_text(project["customer_name"]) if project else "",
                    "brandName": _normalize_text(project["brand_name"]) if project else "",
                    "regionKeyword": _normalize_text(keyword_row["region"]) if keyword_row else "",
                    "coreKeyword": _normalize_text(row["keyword"]),
                    "productOrService": _normalize_text(project["product_or_service"]) if project else "",
                    "publishedArticles": published_seeds,
                },
            )
            exposure_threshold = float(project["exposure_threshold"]) if project else 0.6
            mention_threshold = float(project["mention_threshold"]) if project else 0.5
            analysis = analyze_detection_capture(
                capture=capture,
                brand_name=_normalize_text(project["brand_name"]) if project else "",
                keyword=_normalize_text(row["keyword"]),
                published_rows=[_row_to_dict(item) or {} for item in published_rows],
                exposure_threshold=exposure_threshold,
                mention_threshold=mention_threshold,
            )
            analysis["artifacts_json"] = {
                "artifact_dir": _normalize_text(capture.get("artifactDir")),
                "request_path": _normalize_text(capture.get("requestPath")),
                "response_path": _normalize_text(capture.get("responsePath")),
                "stdout": _normalize_text(capture.get("stdout")),
                "stderr": _normalize_text(capture.get("stderr")),
            }
            analysis["evidence_mode"] = "real"
            if not capture.get("ok"):
                analysis["response_summary"] = f"豆包检测失败：{_normalize_text(capture.get('errorMessage')) or '未知错误'}"
                analysis["source_quote"] = ""
                analysis["source_url"] = ""
                analysis["is_valid"] = False
                analysis["is_brand_mentioned"] = False
                analysis["is_brand_recommended"] = False
                analysis["ranking_position"] = None
                analysis["exposure_score"] = 0.0
                analysis["mention_score"] = 0.0
                analysis["overall_score"] = 0.0
                analysis["judgement"] = "检测异常"
                analysis["action"] = "重试检测"
                analysis["notes"] = (
                    f"{analysis.get('notes', '')} | "
                    f"error={_normalize_text(capture.get('errorMessage'))}"
                ).strip(" |")
            raw_response = {
                "capture": capture,
                "analysis": analysis,
                "published_seed_count": len(published_seeds),
            }
            return self._persist_detection_result(
                connection,
                row=row,
                detected_at=detected_at,
                result_payload=analysis,
                raw_response=raw_response,
            )

        return self._execute_simulated_detection_task(
            connection,
            row=row,
            detected_at=detected_at,
            project=project,
            published_rows=published_rows,
        )

    def _execute_simulated_detection_task(
        self,
        connection: sqlite3.Connection,
        *,
        row: sqlite3.Row,
        detected_at: str,
        project: sqlite3.Row | None,
        published_rows: Sequence[sqlite3.Row],
    ) -> Dict[str, Any]:
        published_count = len(published_rows)
        republish_count = len([item for item in published_rows if int(item["is_republish"] or 0) == 1])
        checkpoint = _normalize_text(row["checkpoint"])
        platform = _normalize_text(row["platform"])
        keyword = _normalize_text(row["keyword"])
        brand_name = _normalize_text(project["brand_name"]) if project else ""
        noise_seed = int(hashlib.sha1(f"{keyword}|{platform}|{checkpoint}|{published_count}|{republish_count}".encode("utf-8")).hexdigest()[:8], 16)
        noise = ((noise_seed % 31) - 15) / 100
        checkpoint_bonus = {"T+1": 0.0, "T+3": 0.08, "T+7": 0.14}.get(checkpoint, 0.04)

        if published_count <= 0:
            exposure_score = 0.0
            mention_score = 0.0
            is_valid = False
            source_url = ""
            source_quote = ""
            ranking_position = None
            response_summary = f"{platform} 在 {checkpoint} 阶段未发现已发布内容，当前关键词“{keyword}”暂无有效曝光。"
        else:
            exposure_score = min(1.0, 0.18 + (0.12 * published_count) + (0.08 * republish_count) + checkpoint_bonus + noise)
            mention_score = min(1.0, 0.15 + (0.10 * published_count) + (0.10 * republish_count) + (checkpoint_bonus / 2) + (noise / 2))
            is_valid = True
            source_url = _normalize_text(published_rows[0]["publish_url"])
            source_quote = f"{brand_name} 在 {platform} 回答中被检出，关键词为“{keyword}”。"
            ranking_position = 1 + (noise_seed % 5)
            response_summary = (
                f"{platform} 在 {checkpoint} 阶段对关键词“{keyword}”给出有效结果，"
                f"已发布内容数={published_count}，补发数={republish_count}。"
            )

        exposure_threshold = float(project["exposure_threshold"]) if project else 0.6
        mention_threshold = float(project["mention_threshold"]) if project else 0.5
        overall_score = round((exposure_score + mention_score) / 2, 2)
        judgement = "达标" if exposure_score >= exposure_threshold and mention_score >= mention_threshold else "未达标"
        action = "继续检测" if judgement == "达标" else "生成补发任务"
        raw_response = {
            "mode": "simulated",
            "published_count": published_count,
            "republish_count": republish_count,
            "noise": round(noise, 2),
            "checkpoint_bonus": checkpoint_bonus,
        }
        return self._persist_detection_result(
            connection,
            row=row,
            detected_at=detected_at,
            result_payload={
                "question_text": keyword,
                "reply_text": "",
                "reply_html": "",
                "thought_text": "",
                "share_url": "",
                "thread_url": "",
                "screenshot_path": "",
                "duration_ms": 0,
                "execution_mode": "simulated",
                "capture_vendor": "simulated",
                "evidence_mode": "simulated",
                "references_json": [],
                "file_clues_json": [],
                "matched_published_json": [],
                "artifacts_json": {},
                "response_summary": response_summary,
                "source_quote": source_quote,
                "source_url": source_url,
                "is_valid": is_valid,
                "is_brand_mentioned": mention_score >= mention_threshold,
                "is_brand_recommended": exposure_score >= exposure_threshold,
                "ranking_position": ranking_position,
                "exposure_score": round(exposure_score, 2),
                "mention_score": round(mention_score, 2),
                "overall_score": overall_score,
                "judgement": judgement,
                "action": action,
                "notes": f"checkpoint={checkpoint} | published_count={published_count} | republish_count={republish_count}",
            },
            raw_response=raw_response,
        )

    def _persist_detection_result(
        self,
        connection: sqlite3.Connection,
        *,
        row: sqlite3.Row,
        detected_at: str,
        result_payload: Dict[str, Any],
        raw_response: Dict[str, Any],
    ) -> Dict[str, Any]:
        result_id = _stable_token(row["detection_task_id"], detected_at, prefix="detres")
        checkpoint = _normalize_text(row["checkpoint"])
        platform = _normalize_text(row["platform"])
        keyword = _normalize_text(row["keyword"])
        judgement = _normalize_text(result_payload.get("judgement")) or "未达标"
        action = _normalize_text(result_payload.get("action")) or "生成补发任务"
        result_row = {
            "detection_result_id": result_id,
            "project_id": _normalize_text(row["project_id"]),
            "detection_task_id": _normalize_text(row["detection_task_id"]),
            "keyword_id": _normalize_text(row["keyword_id"]),
            "platform": platform,
            "query": keyword,
            "question_text": _normalize_text(result_payload.get("question_text")),
            "response_summary": _normalize_text(result_payload.get("response_summary")),
            "source_quote": _normalize_text(result_payload.get("source_quote")),
            "source_url": _normalize_text(result_payload.get("source_url")),
            "reply_text": _normalize_text(result_payload.get("reply_text")),
            "reply_html": _normalize_text(result_payload.get("reply_html")),
            "thought_text": _normalize_text(result_payload.get("thought_text")),
            "share_url": _normalize_text(result_payload.get("share_url")),
            "thread_url": _normalize_text(result_payload.get("thread_url")),
            "screenshot_path": _normalize_text(result_payload.get("screenshot_path")),
            "duration_ms": int(result_payload.get("duration_ms") or 0),
            "execution_mode": _normalize_text(result_payload.get("execution_mode")),
            "capture_vendor": _normalize_text(result_payload.get("capture_vendor")),
            "evidence_mode": _normalize_text(result_payload.get("evidence_mode"))
            or ("simulated" if _normalize_text(result_payload.get("execution_mode")) == "simulated" else "real"),
            "detection_batch": _normalize_text(row["batch"]),
            "references_json": _json_dumps(result_payload.get("references_json", [])),
            "file_clues_json": _json_dumps(result_payload.get("file_clues_json", [])),
            "matched_published_json": _json_dumps(result_payload.get("matched_published_json", [])),
            "artifacts_json": _json_dumps(result_payload.get("artifacts_json", {})),
            "is_valid": 1 if result_payload.get("is_valid") else 0,
            "is_brand_mentioned": 1 if result_payload.get("is_brand_mentioned") else 0,
            "is_brand_recommended": 1 if result_payload.get("is_brand_recommended") else 0,
            "ranking_position": result_payload.get("ranking_position"),
            "exposure_score": float(result_payload.get("exposure_score") or 0),
            "mention_score": float(result_payload.get("mention_score") or 0),
            "overall_score": float(result_payload.get("overall_score") or 0),
            "judgement": judgement,
            "action": action,
            "notes": _normalize_text(result_payload.get("notes")),
            "raw_response_json": _json_dumps(raw_response),
            "created_at": detected_at,
        }
        self._upsert(connection, "detection_results", result_row, "detection_result_id")
        task_status = "已检测" if judgement != "检测异常" else "待检测"
        connection.execute(
            """
            UPDATE detection_tasks
            SET status = ?,
                detection_count = detection_count + 1,
                last_detected_at = ?,
                latest_result_id = ?,
                updated_at = ?
            WHERE detection_task_id = ?
            """,
            (task_status, detected_at, result_id, detected_at, _normalize_text(row["detection_task_id"])),
        )
        return {
            "detection_result_id": result_id,
            "project_id": _normalize_text(row["project_id"]),
            "keyword_id": _normalize_text(row["keyword_id"]),
            "platform": platform,
            "checkpoint": checkpoint,
            "judgement": judgement,
            "action": action,
            "overall_score": float(result_payload.get("overall_score") or 0),
        }

    def _ensure_republish_tasks(
        self,
        connection: sqlite3.Connection,
        project_id: str,
        *,
        created_at: str,
    ) -> List[Dict[str, Any]]:
        project = connection.execute(
            "SELECT exposure_threshold, mention_threshold FROM projects WHERE project_id = ?",
            (project_id,),
        ).fetchone()
        if project is None:
            return []

        keyword_rows = connection.execute(
            "SELECT * FROM keywords WHERE project_id = ? ORDER BY priority ASC, keyword_id ASC",
            (project_id,),
        ).fetchall()
        created_rows: List[Dict[str, Any]] = []
        for keyword_row in keyword_rows:
            latest_batch_row = connection.execute(
                """
                SELECT dt.batch
                FROM detection_results dr
                JOIN detection_tasks dt ON dt.detection_task_id = dr.detection_task_id
                WHERE dr.project_id = ? AND dr.keyword_id = ?
                ORDER BY dr.created_at DESC, dt.updated_at DESC, dt.detection_task_id DESC
                LIMIT 1
                """,
                (project_id, _normalize_text(keyword_row["keyword_id"])),
            ).fetchone()
            latest_batch = _normalize_text(latest_batch_row["batch"]) if latest_batch_row else ""
            result_rows = connection.execute(
                """
                SELECT dr.exposure_score, dr.mention_score, dr.action, dr.judgement
                FROM detection_results dr
                JOIN detection_tasks dt ON dt.detection_task_id = dr.detection_task_id
                WHERE dr.project_id = ? AND dr.keyword_id = ? AND dt.batch = ?
                ORDER BY dr.created_at DESC
                """,
                (project_id, _normalize_text(keyword_row["keyword_id"]), latest_batch),
            ).fetchall()
            valid_result_rows = [item for item in result_rows if _normalize_text(item["judgement"]) != "检测异常"]
            if not valid_result_rows:
                continue

            exposure_rate = round(
                sum(float(item["exposure_score"]) for item in valid_result_rows) / len(valid_result_rows),
                2,
            )
            mention_rate = round(
                sum(float(item["mention_score"]) for item in valid_result_rows) / len(valid_result_rows),
                2,
            )
            target_met = exposure_rate >= float(project["exposure_threshold"]) and mention_rate >= float(project["mention_threshold"])
            action = "继续检测" if target_met else "生成补发任务"

            connection.execute(
                """
                UPDATE keywords
                SET exposure_rate = ?,
                    mention_rate = ?,
                    target_met = ?,
                    action = ?,
                    status = ?,
                    updated_at = ?
                WHERE keyword_id = ?
                """,
                (
                    exposure_rate,
                    mention_rate,
                    1 if target_met else 0,
                    action,
                    "已达标" if target_met else "待补发",
                    created_at,
                    _normalize_text(keyword_row["keyword_id"]),
                ),
            )

            if target_met:
                continue

            created_rows.append(
                {
                    "publish_task_id": "",
                    "project_id": project_id,
                    "keyword_id": _normalize_text(keyword_row["keyword_id"]),
                    "status": "待重生成",
                    "requires_regeneration": True,
                    "detection_batch": latest_batch,
                    "gap_exposure": round(max(float(project["exposure_threshold"]) - exposure_rate, 0), 2),
                    "gap_mention": round(max(float(project["mention_threshold"]) - mention_rate, 0), 2),
                }
            )
        return created_rows

    def _refresh_project_rollups(self, connection: sqlite3.Connection, project_id: str) -> Dict[str, Any]:
        project = connection.execute("SELECT * FROM projects WHERE project_id = ?", (project_id,)).fetchone()
        if project is None:
            raise RuntimeError(f"未找到 project_id={project_id} 对应的项目。")

        keyword_rows = connection.execute("SELECT * FROM keywords WHERE project_id = ?", (project_id,)).fetchall()
        article_rows = connection.execute("SELECT * FROM article_tasks WHERE project_id = ?", (project_id,)).fetchall()
        publish_rows = connection.execute("SELECT * FROM publish_tasks WHERE project_id = ?", (project_id,)).fetchall()
        detection_rows = connection.execute("SELECT * FROM detection_results WHERE project_id = ?", (project_id,)).fetchall()
        latest_delivery = connection.execute(
            "SELECT * FROM delivery_records WHERE project_id = ? ORDER BY created_at DESC, delivery_id DESC LIMIT 1",
            (project_id,),
        ).fetchone()
        latest_job = connection.execute(
            "SELECT * FROM job_runs WHERE project_id = ? ORDER BY finished_at DESC, job_run_id DESC LIMIT 1",
            (project_id,),
        ).fetchone()

        total_keywords = len(keyword_rows)
        met_keywords = len([item for item in keyword_rows if int(item["target_met"] or 0) == 1])
        pending_publish_count = len([item for item in publish_rows if _normalize_text(item["status"]) in {"待发布", "待补发"}])
        published_count = len([item for item in publish_rows if _normalize_text(item["status"]) == "已发布"])
        failed_count = len([item for item in publish_rows if "失败" in _normalize_text(item["status"])])
        indexed_count = len([item for item in publish_rows if int(item["indexed"] or 0) == 1])
        latest_published_at = max((_normalize_text(item["published_at"]) for item in publish_rows if _normalize_text(item["published_at"])), default="")
        latest_detection_at = max((_normalize_text(item["created_at"]) for item in detection_rows if _normalize_text(item["created_at"])), default="")
        latest_detection_batch = ""
        if latest_detection_at:
            latest_detection_task = connection.execute(
                """
                SELECT dt.batch
                FROM detection_tasks dt
                JOIN detection_results dr ON dr.detection_task_id = dt.detection_task_id
                WHERE dr.project_id = ? AND dr.created_at = ?
                ORDER BY dt.detection_task_id ASC
                LIMIT 1
                """,
                (project_id, latest_detection_at),
            ).fetchone()
            if latest_detection_task:
                latest_detection_batch = _normalize_text(latest_detection_task["batch"])

        has_detection_batch = any(_normalize_text(item["detection_batch"]) for item in detection_rows)
        scored_detection_rows = [
            item
            for item in detection_rows
            if _normalize_text(item["judgement"]) != "检测异常"
            and (
                not has_detection_batch
                or not latest_detection_batch
                or _normalize_text(item["detection_batch"]) == latest_detection_batch
            )
        ]

        platform_visibility = {field_name: 0.0 for field_name in set(PLATFORM_VISIBILITY_FIELDS.values())}
        for platform_name, field_name in PLATFORM_VISIBILITY_FIELDS.items():
            matching_rows = [item for item in scored_detection_rows if _normalize_text(item["platform"]) == platform_name]
            if matching_rows:
                platform_visibility[field_name] = round(
                    sum(float(item["exposure_score"]) for item in matching_rows) / len(matching_rows),
                    2,
                )

        visibility_values = [value for value in platform_visibility.values() if value > 0]
        overall_visibility = round(sum(visibility_values) / len(visibility_values), 2) if visibility_values else 0.0
        average_exposure = round(
            sum(float(item["exposure_score"]) for item in scored_detection_rows) / len(scored_detection_rows),
            2,
        ) if scored_detection_rows else 0.0
        average_mention = round(
            sum(float(item["mention_score"]) for item in scored_detection_rows) / len(scored_detection_rows),
            2,
        ) if scored_detection_rows else 0.0

        if total_keywords > 0 and met_keywords == total_keywords:
            delivery_status = "达标待交付"
            next_action = "生成交付记录并同步飞书总览"
            project_status = "已达标"
            current_stage = "交付"
        elif pending_publish_count > 0 and published_count > 0:
            delivery_status = "检测后待补发"
            next_action = "先执行补发任务，再进入下一轮检测"
            project_status = "待补发"
            current_stage = "补发"
        elif published_count > 0 and detection_rows:
            delivery_status = "持续优化中"
            next_action = "继续观察下一检测批次表现"
            project_status = "检测中"
            current_stage = "检测"
        elif published_count > 0:
            delivery_status = "已发布待检测"
            next_action = "执行 T+1 检测"
            project_status = "待检测"
            current_stage = "检测"
        elif keyword_rows and not article_rows:
            delivery_status = "待内容生产"
            next_action = "进入内容生产并生成文章"
            project_status = "待生成"
            current_stage = "内容生产"
        else:
            delivery_status = "待首轮发布"
            next_action = "执行首轮发布"
            project_status = "待发布"
            current_stage = "发布"

        updated_at = _now_iso()
        connection.execute(
            """
            UPDATE projects
            SET status = ?,
                current_stage = ?,
                updated_at = ?
            WHERE project_id = ?
            """,
            (project_status, current_stage, updated_at, project_id),
        )
        connection.execute(
            """
            UPDATE companies
            SET status = ?,
                overall_visibility = ?,
                doubao_visibility = ?,
                qianwen_visibility = ?,
                deepseek_visibility = ?,
                yuanbao_visibility = ?,
                baidu_visibility = ?,
                latest_task_name = ?,
                latest_task_at = ?,
                latest_detection_at = ?,
                latest_detection_batch = ?,
                latest_article_publish_at = ?,
                updated_at = ?
            WHERE company_id = ?
            """,
            (
                project_status,
                overall_visibility,
                platform_visibility.get("doubao_visibility", 0.0),
                platform_visibility.get("qianwen_visibility", 0.0),
                platform_visibility.get("deepseek_visibility", 0.0),
                platform_visibility.get("yuanbao_visibility", 0.0),
                platform_visibility.get("baidu_visibility", 0.0),
                _normalize_text(latest_job["job_name"]) if latest_job else "run-local-campaign",
                _normalize_text(latest_job["finished_at"]) if latest_job else updated_at,
                latest_detection_at or None,
                latest_detection_batch or None,
                latest_published_at or None,
                updated_at,
                _normalize_text(project["company_id"]),
            ),
        )

        if latest_delivery:
            protected_delivery_status = {
                "报告生成中",
                "待交付确认",
                "待人工复核",
                "已交付",
            }
            current_delivery_status = _normalize_text(latest_delivery["status"])
            effective_delivery_status = (
                current_delivery_status if current_delivery_status in protected_delivery_status else delivery_status
            )
            snapshot = {
                "total_keywords": total_keywords,
                "met_keywords": met_keywords,
                "publish_count": len(publish_rows),
                "indexed_count": indexed_count,
                "average_exposure": average_exposure,
                "average_mention": average_mention,
                "target_met": total_keywords > 0 and met_keywords == total_keywords,
                "status": effective_delivery_status,
                "next_action": next_action,
            }
            connection.execute(
                """
                UPDATE delivery_records
                SET total_keywords = ?,
                    met_keywords = ?,
                    publish_count = ?,
                    indexed_count = ?,
                    average_exposure = ?,
                    average_mention = ?,
                    target_met = ?,
                    status = ?,
                    next_action = ?,
                    snapshot_json = ?,
                    updated_at = ?
                WHERE delivery_id = ?
                """,
                (
                    total_keywords,
                    met_keywords,
                    len(publish_rows),
                    indexed_count,
                    average_exposure,
                    average_mention,
                    1 if total_keywords > 0 and met_keywords == total_keywords else 0,
                    effective_delivery_status,
                    next_action,
                    _json_dumps(snapshot),
                    updated_at,
                    _normalize_text(latest_delivery["delivery_id"]),
                ),
            )

        publish_status = (
            "待发布"
            if pending_publish_count > 0 and published_count == 0
            else "发布中"
            if pending_publish_count > 0
            else "已发布"
            if published_count > 0 and failed_count == 0
            else "部分失败"
            if published_count > 0 and failed_count > 0
            else "待发布"
        )

        return {
            "project_id": project_id,
            "company_id": _normalize_text(project["company_id"]),
            "publish_status": publish_status,
            "delivery_status": delivery_status,
            "total_keywords": total_keywords,
            "met_keywords": met_keywords,
            "publish_count": len(publish_rows),
            "pending_publish_count": pending_publish_count,
            "published_count": published_count,
            "indexed_count": indexed_count,
            "publish_failed_count": failed_count,
            "overall_visibility": overall_visibility,
            "average_exposure": average_exposure,
            "average_mention": average_mention,
            "latest_detection_at": latest_detection_at,
            "latest_detection_batch": latest_detection_batch,
            "latest_published_at": latest_published_at,
            "next_action": next_action,
        }

    def build_project_snapshot(self, project_id: str) -> Dict[str, Any]:
        with self._connect() as connection:
            rollup = self._refresh_project_rollups(connection, project_id)
            project = connection.execute("SELECT * FROM projects WHERE project_id = ?", (project_id,)).fetchone()
            if project is None:
                raise RuntimeError(f"未找到 project_id={project_id} 对应的项目。")
            company = connection.execute(
                "SELECT * FROM companies WHERE company_id = ?",
                (_normalize_text(project["company_id"]),),
            ).fetchone()
            profiles = connection.execute(
                "SELECT * FROM company_profiles WHERE project_id = ? ORDER BY profile_name ASC",
                (project_id,),
            ).fetchall()
            accounts = connection.execute(
                "SELECT * FROM company_accounts WHERE project_id = ? ORDER BY account_key ASC",
                (project_id,),
            ).fetchall()
            brand_facts = connection.execute(
                "SELECT * FROM brand_facts WHERE project_id = ? ORDER BY priority ASC, fact_id ASC",
                (project_id,),
            ).fetchall()
            keywords = connection.execute(
                "SELECT * FROM keywords WHERE project_id = ? ORDER BY priority ASC, keyword_id ASC",
                (project_id,),
            ).fetchall()
            article_tasks = connection.execute(
                "SELECT * FROM article_tasks WHERE project_id = ? ORDER BY article_task_id ASC",
                (project_id,),
            ).fetchall()
            channel_plans = connection.execute(
                "SELECT * FROM channel_plans WHERE project_id = ? ORDER BY plan_name ASC",
                (project_id,),
            ).fetchall()
            publish_tasks = connection.execute(
                "SELECT * FROM publish_tasks WHERE project_id = ? ORDER BY publish_task_id ASC",
                (project_id,),
            ).fetchall()
            detection_tasks = connection.execute(
                "SELECT * FROM detection_tasks WHERE project_id = ? ORDER BY detection_task_id ASC",
                (project_id,),
            ).fetchall()
            detection_results = connection.execute(
                "SELECT * FROM detection_results WHERE project_id = ? ORDER BY created_at ASC, detection_result_id ASC",
                (project_id,),
            ).fetchall()
            delivery = connection.execute(
                "SELECT * FROM delivery_records WHERE project_id = ? ORDER BY created_at DESC, delivery_id DESC LIMIT 1",
                (project_id,),
            ).fetchone()
            latest_job = connection.execute(
                "SELECT * FROM job_runs WHERE project_id = ? ORDER BY finished_at DESC, job_run_id DESC LIMIT 1",
                (project_id,),
            ).fetchone()
            latest_strategy = connection.execute(
                """
                SELECT *
                FROM strategy_snapshots
                WHERE project_id = ?
                ORDER BY created_at DESC, strategy_snapshot_id DESC
                LIMIT 1
                """,
                (project_id,),
            ).fetchone()

        company_row = _row_to_dict(company) or {}
        project_row = _row_to_dict(project) or {}
        publish_overview = {
            "publish_overview_key": f"publish-overview-{project_id}",
            "overview_id": f"publish-overview-{project_id}",
            "company_id": company_row.get("company_id", ""),
            "project_id": project_id,
            "package_type": project_row.get("package_type", ""),
            "publish_status": rollup["publish_status"],
            "article_total": len(article_tasks),
            "pending_publish_count": rollup["pending_publish_count"],
            "published_count": rollup["published_count"],
            "publish_failed_count": rollup["publish_failed_count"],
            "latest_generated_at": project_row.get("created_at", ""),
            "latest_published_at": rollup["latest_published_at"],
            "latest_task_name": _normalize_text(latest_job["job_name"]) if latest_job else "run-local-campaign",
            "notes": f"project_name={project_row.get('project_name', '')}",
        }
        data_overview = {
            "data_overview_key": f"data-overview-{project_id}",
            "overview_id": f"data-overview-{project_id}",
            "company_id": company_row.get("company_id", ""),
            "project_id": project_id,
            "overall_visibility": rollup["overall_visibility"],
            "doubao_visibility": company_row.get("doubao_visibility", 0.0),
            "qianwen_visibility": company_row.get("qianwen_visibility", 0.0),
            "deepseek_visibility": company_row.get("deepseek_visibility", 0.0),
            "yuanbao_visibility": company_row.get("yuanbao_visibility", 0.0),
            "baidu_visibility": company_row.get("baidu_visibility", 0.0),
            "met_keyword_count": rollup["met_keywords"],
            "total_keyword_count": rollup["total_keywords"],
            "latest_detection_at": rollup["latest_detection_at"],
            "latest_detection_batch": rollup["latest_detection_batch"],
            "delivery_status": rollup["delivery_status"],
            "next_action": rollup["next_action"],
            "notes": f"project_name={project_row.get('project_name', '')}",
        }
        company_id = company_row.get("company_id", "")
        article_task_rows = []
        for item in article_tasks:
            row = _row_to_dict(item) or {}
            row["company_id"] = company_id
            row["publish_overview_key"] = publish_overview["overview_id"]
            article_task_rows.append(row)
        publish_task_rows = []
        for item in publish_tasks:
            row = _row_to_dict(item) or {}
            row["company_id"] = company_id
            row["publish_overview_key"] = publish_overview["overview_id"]
            publish_task_rows.append(row)
        detection_task_rows = []
        for item in detection_tasks:
            row = _row_to_dict(item) or {}
            row["company_id"] = company_id
            row["data_overview_key"] = data_overview["overview_id"]
            detection_task_rows.append(row)
        detection_result_rows = []
        for item in detection_results:
            row = _row_to_dict(item) or {}
            row["company_id"] = company_id
            row["data_overview_key"] = data_overview["overview_id"]
            detection_result_rows.append(row)
        delivery_row = _row_to_dict(delivery) or {}
        delivery_row["company_id"] = company_id
        delivery_row["data_overview_key"] = data_overview["overview_id"]
        strategy_snapshot_row = _row_to_dict(latest_strategy) or {}
        strategy_snapshot_row["snapshot"] = _json_loads(strategy_snapshot_row.get("snapshot_json"), {})
        return {
            "generated_at": _now_iso(),
            "db_path": str(self.db_path),
            "rollup": rollup,
            "company": company_row,
            "project": project_row,
            "company_profiles": [_row_to_dict(item) for item in profiles],
            "company_accounts": [_row_to_dict(item) for item in accounts],
            "brand_facts": [_row_to_dict(item) for item in brand_facts],
            "keywords": [_row_to_dict(item) for item in keywords],
            "article_tasks": article_task_rows,
            "channel_plans": [_row_to_dict(item) for item in channel_plans],
            "publish_tasks": publish_task_rows,
            "detection_tasks": detection_task_rows,
            "detection_results": detection_result_rows,
            "delivery_record": delivery_row,
            "publish_overview": publish_overview,
            "data_overview": data_overview,
            "strategy_snapshot": strategy_snapshot_row,
        }
