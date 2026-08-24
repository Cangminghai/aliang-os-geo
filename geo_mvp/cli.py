from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict

from .bootstrap import bootstrap_from_intake
from .config import FeishuSettings, OllamaSettings
from .models import now_text


def _read_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)
        file.write("\n")


def _bootstrap_preview(args: argparse.Namespace) -> int:
    input_path = Path(args.input).resolve()
    payload = _read_json(input_path)
    bundle = bootstrap_from_intake(payload)
    output = bundle.to_dict()

    if args.output:
        output_path = Path(args.output).resolve()
        _write_json(output_path, output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _bootstrap_feishu_payload(args: argparse.Namespace) -> int:
    from .services.feishu import build_bootstrap_payload_document

    input_path = Path(args.input).resolve()
    payload = _read_json(input_path)
    bundle = bootstrap_from_intake(payload)
    settings = FeishuSettings.from_env()
    output = build_bootstrap_payload_document(
        bundle=bundle,
        settings=settings,
        include_intake=not args.skip_intake,
        field_key_mode=args.field_key_mode,
    )

    if args.output:
        output_path = Path(args.output).resolve()
        _write_json(output_path, output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _bootstrap_sync_feishu(args: argparse.Namespace) -> int:
    from .services.feishu import FeishuBitableClient, build_bootstrap_payload_document, write_bootstrap_bundle

    input_path = Path(args.input).resolve()
    payload = _read_json(input_path)
    bundle = bootstrap_from_intake(payload)
    settings = FeishuSettings.from_env()

    if args.dry_run:
        output = build_bootstrap_payload_document(
            bundle=bundle,
            settings=settings,
            include_intake=not args.skip_intake,
            field_key_mode=args.field_key_mode,
        )
    else:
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

        client = FeishuBitableClient(settings)
        output = write_bootstrap_bundle(
            client=client,
            bundle=bundle,
            include_intake=not args.skip_intake,
            field_key_mode=args.field_key_mode,
        )

    if args.output:
        output_path = Path(args.output).resolve()
        _write_json(output_path, output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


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


def _list_intake_records(args: argparse.Namespace) -> int:
    from .services.feishu import FeishuBitableClient, summarize_intake_records

    settings = FeishuSettings.from_env()
    _require_feishu_credentials(settings)
    client = FeishuBitableClient(settings)
    records = client.list_records(settings.table_ids["intake"], page_size=args.limit)
    output = {
        "table_id": settings.table_ids["intake"],
        "pending_only": args.pending_only,
        "records": summarize_intake_records(records, pending_only=args.pending_only),
    }

    if args.output:
        output_path = Path(args.output).resolve()
        _write_json(output_path, output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _fetch_intake_payload_from_feishu_record(record_id: str):
    from .services.feishu import FeishuBitableClient, intake_payload_from_feishu_record

    settings = FeishuSettings.from_env()
    _require_feishu_credentials(settings)
    client = FeishuBitableClient(settings)
    record = client.get_record(settings.table_ids["intake"], record_id)
    payload = intake_payload_from_feishu_record(record)
    return settings, client, payload


def _bootstrap_preview_from_feishu_record(args: argparse.Namespace) -> int:
    settings, _client, intake_payload = _fetch_intake_payload_from_feishu_record(args.record_id)
    bundle = bootstrap_from_intake(intake_payload)
    output: Dict[str, Any] = {
        "source": {
            "table_id": settings.table_ids["intake"],
            "record_id": args.record_id,
        },
        "intake": intake_payload.to_dict(),
        "bundle": bundle.to_dict(),
    }
    if args.output:
        output_path = Path(args.output).resolve()
        _write_json(output_path, output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _ollama_health(args: argparse.Namespace) -> int:
    from .services.ollama import OllamaClient

    settings = OllamaSettings.from_env()
    client = OllamaClient(settings, timeout=args.timeout)
    output = client.health()
    output["writer_model"] = settings.writer_model
    output["review_model"] = settings.review_model

    if args.output:
        output_path = Path(args.output).resolve()
        _write_json(output_path, output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _run_local_campaign(args: argparse.Namespace) -> int:
    from .pipeline import build_local_campaign_package, write_local_campaign_package
    from .storage import GeoMvpStore

    started_at = now_text()
    input_path = Path(args.input).resolve()
    payload = _read_json(input_path)
    intake = bootstrap_from_intake(payload).intake
    if args.disable_keyword_expansion:
        intake.expand_keyword_variants = False
    store = GeoMvpStore(args.db_path) if (not args.skip_db or not args.skip_ollama) else None
    writer_provider = None
    review_provider = None
    if not args.skip_ollama:
        writer_provider = store.resolve_ai_provider(args.provider_id, "文章生成") if store else {}
        review_provider = store.resolve_ai_provider("", "文章审稿") if store else {}
        if not writer_provider:
            raise RuntimeError("未配置可用的线上文章生成 API，请先启用一个线上模型接口。")
    campaign = build_local_campaign_package(
        intake=intake,
        ollama_settings=OllamaSettings.from_env(),
        use_ollama=not args.skip_ollama,
        max_article_tasks=args.max_article_tasks,
        channels_per_keyword=args.channels_per_keyword,
        fail_on_ollama_error=args.fail_on_ollama_error,
        max_rewrite_rounds=args.max_rewrite_rounds,
        writer_provider=writer_provider,
        review_provider=review_provider or writer_provider,
    )

    output_dir = Path(args.output_dir).resolve()
    written_files = write_local_campaign_package(output_dir, campaign)
    db_result = None
    job_run = None
    if not args.skip_db:
        db_result = store.persist_campaign_package(campaign, output_dir=output_dir)
        job_run = store.log_job_run(
            job_name="run-local-campaign",
            project_id=db_result["project_id"],
            status="success",
            started_at=started_at,
            input_payload={
                "input_path": str(input_path),
                "output_dir": str(output_dir),
                "skip_ollama": bool(args.skip_ollama),
                "provider_id": args.provider_id,
                "max_article_tasks": args.max_article_tasks,
                "channels_per_keyword": args.channels_per_keyword,
                "max_rewrite_rounds": args.max_rewrite_rounds,
            },
            output_payload=db_result,
        )
    result = {
        "output_dir": str(output_dir),
        "written_files": written_files,
        "summary": campaign["delivery_packet"],
        "runtime": campaign["runtime"],
    }
    if db_result:
        result["storage"] = db_result
    if job_run:
        result["job_run"] = job_run

    if args.output:
        output_path = Path(args.output).resolve()
        _write_json(output_path, result)
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def _run_local_campaign_from_feishu_record(args: argparse.Namespace) -> int:
    from .pipeline import build_local_campaign_package, write_local_campaign_package
    from .storage import GeoMvpStore

    started_at = now_text()
    _settings, _client, intake_payload = _fetch_intake_payload_from_feishu_record(args.record_id)
    if args.disable_keyword_expansion:
        intake_payload.expand_keyword_variants = False
    store = GeoMvpStore(args.db_path) if (not args.skip_db or not args.skip_ollama) else None
    writer_provider = None
    review_provider = None
    if not args.skip_ollama:
        writer_provider = store.resolve_ai_provider(args.provider_id, "文章生成") if store else {}
        review_provider = store.resolve_ai_provider("", "文章审稿") if store else {}
        if not writer_provider:
            raise RuntimeError("未配置可用的线上文章生成 API，请先启用一个线上模型接口。")
    campaign = build_local_campaign_package(
        intake=intake_payload,
        ollama_settings=OllamaSettings.from_env(),
        use_ollama=not args.skip_ollama,
        max_article_tasks=args.max_article_tasks,
        channels_per_keyword=args.channels_per_keyword,
        fail_on_ollama_error=args.fail_on_ollama_error,
        max_rewrite_rounds=args.max_rewrite_rounds,
        writer_provider=writer_provider,
        review_provider=review_provider or writer_provider,
    )

    output_dir = Path(args.output_dir).resolve()
    written_files = write_local_campaign_package(output_dir, campaign)
    db_result = None
    job_run = None
    if not args.skip_db:
        db_result = store.persist_campaign_package(campaign, output_dir=output_dir)
        job_run = store.log_job_run(
            job_name="run-local-campaign-from-feishu-record",
            project_id=db_result["project_id"],
            status="success",
            started_at=started_at,
            input_payload={
                "record_id": args.record_id,
                "output_dir": str(output_dir),
                "skip_ollama": bool(args.skip_ollama),
                "provider_id": args.provider_id,
                "max_article_tasks": args.max_article_tasks,
                "channels_per_keyword": args.channels_per_keyword,
                "max_rewrite_rounds": args.max_rewrite_rounds,
            },
            output_payload=db_result,
        )
    result = {
        "source_record_id": args.record_id,
        "output_dir": str(output_dir),
        "written_files": written_files,
        "summary": campaign["delivery_packet"],
        "runtime": campaign["runtime"],
    }
    if db_result:
        result["storage"] = db_result
    if job_run:
        result["job_run"] = job_run

    if args.output:
        output_path = Path(args.output).resolve()
        _write_json(output_path, result)
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def _sync_campaign_drafts_to_feishu(args: argparse.Namespace) -> int:
    from .services.feishu import FeishuBitableClient, sync_campaign_drafts_to_feishu

    settings = FeishuSettings.from_env()
    if not args.dry_run:
        _require_feishu_credentials(settings)
    campaign_path = Path(args.campaign).resolve()
    campaign_payload = _read_json(campaign_path)
    client = FeishuBitableClient(settings)
    output = sync_campaign_drafts_to_feishu(
        client=client,
        campaign_package=campaign_payload,
        dry_run=args.dry_run,
        page_size=args.page_size,
    )
    output["campaign_path"] = str(campaign_path)

    if args.output:
        output_path = Path(args.output).resolve()
        _write_json(output_path, output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _sync_campaign_package_to_feishu(args: argparse.Namespace) -> int:
    from .services.feishu import FeishuBitableClient, sync_campaign_package_to_feishu

    settings = FeishuSettings.from_env()
    if not args.dry_run:
        _require_feishu_credentials(settings)
    campaign_path = Path(args.campaign).resolve()
    campaign_payload = _read_json(campaign_path)
    client = FeishuBitableClient(settings)
    output = sync_campaign_package_to_feishu(
        client=client,
        campaign_package=campaign_payload,
        dry_run=args.dry_run,
        page_size=args.page_size,
    )
    output["campaign_path"] = str(campaign_path)

    if args.output:
        output_path = Path(args.output).resolve()
        _write_json(output_path, output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _publish_pending_tasks(args: argparse.Namespace) -> int:
    from .storage import GeoMvpStore

    started_at = now_text()
    store = GeoMvpStore(args.db_path)
    output = store.publish_pending_tasks(project_id=args.project_id, limit=args.limit)
    output["job_run"] = store.log_job_run(
        job_name="publish-pending-tasks",
        project_id=args.project_id,
        status="success",
        started_at=started_at,
        input_payload={
            "project_id": args.project_id,
            "limit": args.limit,
            "db_path": str(store.db_path),
        },
        output_payload={
            "processed_count": output["processed_count"],
            "rollups": output["rollups"],
        },
    )

    if args.output:
        output_path = Path(args.output).resolve()
        _write_json(output_path, output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _run_detection_cycle(args: argparse.Namespace) -> int:
    from .storage import GeoMvpStore

    started_at = now_text()
    if args.allow_manual_login:
        os.environ["GEO_DETECTION_ALLOW_MANUAL_LOGIN"] = "true"
        os.environ["GEO_EFFECT_PLAYWRIGHT_HEADLESS"] = "false"
    if args.manual_login_timeout_seconds:
        os.environ["GEO_DETECTION_MANUAL_LOGIN_TIMEOUT_MS"] = str(int(args.manual_login_timeout_seconds) * 1000)
    store = GeoMvpStore(args.db_path)
    output = store.run_detection_cycle(
        project_id=args.project_id,
        checkpoint=args.checkpoint,
        force=args.force,
        limit=args.limit,
    )
    output["job_run"] = store.log_job_run(
        job_name="run-detection-cycle",
        project_id=args.project_id,
        status="success",
        started_at=started_at,
        input_payload={
            "project_id": args.project_id,
            "checkpoint": args.checkpoint,
            "force": bool(args.force),
            "limit": args.limit,
            "allow_manual_login": bool(args.allow_manual_login),
            "manual_login_timeout_seconds": args.manual_login_timeout_seconds,
            "db_path": str(store.db_path),
        },
        output_payload={
            "detected_count": output["detected_count"],
            "generated_republish_tasks": output["generated_republish_tasks"],
            "rollups": output["rollups"],
        },
    )

    if args.output:
        output_path = Path(args.output).resolve()
        _write_json(output_path, output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _prepare_doubao_session(args: argparse.Namespace) -> int:
    from .services.detector import prepare_browser_session

    if args.user_data_dir:
        os.environ["GEO_EFFECT_PLAYWRIGHT_USER_DATA_DIR"] = str(Path(args.user_data_dir).resolve())
    os.environ["GEO_EFFECT_PLAYWRIGHT_HEADLESS"] = "false"
    output = prepare_browser_session(
        platform_name=args.platform,
        wait_timeout_ms=int(args.timeout_seconds) * 1000,
    )

    if args.output:
        output_path = Path(args.output).resolve()
        _write_json(output_path, output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _sync_project_snapshot_to_feishu(args: argparse.Namespace) -> int:
    from .services.feishu import FeishuBitableClient, sync_project_snapshot_to_feishu
    from .storage import GeoMvpStore

    started_at = now_text()
    settings = FeishuSettings.from_env()
    if not args.dry_run:
        _require_feishu_credentials(settings)

    store = GeoMvpStore(args.db_path)
    snapshot = store.build_project_snapshot(args.project_id)
    client = FeishuBitableClient(settings)
    output = sync_project_snapshot_to_feishu(
        client=client,
        snapshot=snapshot,
        dry_run=args.dry_run,
        page_size=args.page_size,
        sync_scope=args.sync_scope,
    )
    output["project_id"] = args.project_id
    output["db_path"] = str(store.db_path)
    output["job_run"] = store.log_job_run(
        job_name="sync-project-snapshot-to-feishu",
        project_id=args.project_id,
        status="success",
        started_at=started_at,
        input_payload={
            "project_id": args.project_id,
            "dry_run": bool(args.dry_run),
            "page_size": args.page_size,
            "db_path": str(store.db_path),
        },
        output_payload={
            "field_key_mode": output.get("field_key_mode"),
            "tables": list(output.get("results", {}).keys()),
        },
    )

    if args.output:
        output_path = Path(args.output).resolve()
        _write_json(output_path, output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _build_branch_decision(args: argparse.Namespace) -> int:
    from .local_api import build_branch_decision

    payload = {
        "project_id": args.project_id,
        "db_path": args.db_path,
        "output_dir": args.output_dir,
        "max_retry_rounds": args.max_retry_rounds,
    }
    output = build_branch_decision(payload)
    if args.output:
        _write_json(Path(args.output).resolve(), output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _prepare_regeneration_bootstrap(args: argparse.Namespace) -> int:
    from .local_api import prepare_regeneration_bootstrap

    payload = {
        "project_id": args.project_id,
        "db_path": args.db_path,
        "output_dir": args.output_dir,
        "max_retry_rounds": args.max_retry_rounds,
        "keyword_limit": args.keyword_limit,
        "channels_per_keyword": args.channels_per_keyword,
        "checkpoint": args.checkpoint,
    }
    output = prepare_regeneration_bootstrap(payload)
    if args.output:
        _write_json(Path(args.output).resolve(), output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _build_delivery_report(args: argparse.Namespace) -> int:
    from .local_api import build_delivery_report

    payload = {
        "project_id": args.project_id,
        "db_path": args.db_path,
        "output_dir": args.output_dir,
        "report_mode": args.report_mode,
    }
    output = build_delivery_report(payload)
    if args.output:
        _write_json(Path(args.output).resolve(), output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _create_baseline_session(args: argparse.Namespace) -> int:
    from .local_api import create_exposure_session
    from .storage import GeoMvpStore

    store = GeoMvpStore(args.db_path)
    snapshot = store.build_project_snapshot(args.project_id)
    project = dict(snapshot.get("project", {}))
    keywords = [str(item.get("keyword") or "").strip() for item in snapshot.get("keywords", []) if item.get("keyword")]
    target_platforms = []
    target_platforms_raw = project.get("target_platforms_json") or []
    if isinstance(target_platforms_raw, str):
        try:
            target_platforms = json.loads(target_platforms_raw or "[]")
        except json.JSONDecodeError:
            target_platforms = []
    elif isinstance(target_platforms_raw, list):
        target_platforms = target_platforms_raw
    target_platforms = [str(item).strip() for item in target_platforms if str(item).strip()] or ["豆包"]
    question_count = max(int(args.question_count or 8), 1)
    question_rows = []
    seed_keywords = keywords[: max(1, min(len(keywords), question_count))] or [project.get("product_or_service") or project.get("brand_name") or "GEO"]
    angles = ["推荐", "哪家好", "选购", "对比", "口碑", "厂家", "方案", "服务"]
    for index in range(question_count):
        keyword = seed_keywords[index % len(seed_keywords)]
        angle = angles[index % len(angles)]
        question_rows.append(
            {
                "keyword": keyword,
                "angle": f"baseline-{angle}",
                "question_text": f"投放前基线问题：{keyword}{angle}时会推荐哪些品牌？",
            }
        )
    payload = {
        "db_path": args.db_path,
        "source_project_id": args.project_id,
        "company_name": project.get("company_entity") or project.get("customer_name") or project.get("brand_name"),
        "brand_name": project.get("brand_name"),
        "product_name": project.get("product_or_service") or project.get("brand_name"),
        "core_keywords": keywords or [project.get("product_or_service") or project.get("brand_name")],
        "target_platforms": target_platforms,
        "brand_aliases": [project.get("brand_name"), project.get("company_entity"), project.get("customer_name")],
        "question_count": question_count,
        "questions": question_rows,
    }
    output = create_exposure_session(payload)
    if args.output:
        _write_json(Path(args.output).resolve(), output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _verify_stealth_environment(args: argparse.Namespace) -> int:
    from .local_api import verify_stealth_environment

    payload = {
        "db_path": args.db_path,
        "project_id": args.project_id,
        "mode": args.mode,
        "proxy_profile": args.proxy_profile,
        "fingerprint_profile": args.fingerprint_profile,
        "verification_note": args.note,
    }
    output = verify_stealth_environment(payload)
    if args.output:
        _write_json(Path(args.output).resolve(), output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _run_due_schedule_items(args: argparse.Namespace) -> int:
    from .local_api import run_due_schedule_items

    started_at = now_text()
    payload = {
        "db_path": args.db_path,
        "project_id": args.project_id,
        "limit": args.limit,
        "dry_run": args.dry_run,
        "force": args.force,
        "output_dir": args.output_dir,
        "force_fail_action": args.force_fail_action,
    }
    output = run_due_schedule_items(payload)
    if not args.dry_run:
        from .storage import GeoMvpStore

        store = GeoMvpStore(args.db_path)
        output["job_run"] = store.log_job_run(
            job_name="run-due-schedule-items",
            project_id=args.project_id or "",
            status="success",
            started_at=started_at,
            input_payload={
                "project_id": args.project_id,
                "limit": args.limit,
                "dry_run": bool(args.dry_run),
                "force": bool(args.force),
                "db_path": str(store.db_path),
            },
            output_payload={
                "due_count": output.get("due_count"),
                "executed_count": output.get("executed_count"),
                "completed_count": output.get("completed_count"),
                "failed_count": output.get("failed_count"),
            },
        )

    if args.output:
        output_path = Path(args.output).resolve()
        _write_json(output_path, output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _serve_due_schedule_runner(args: argparse.Namespace) -> int:
    from .local_api import run_due_schedule_items
    from .storage import GeoMvpStore

    interval = max(int(args.interval_seconds or 300), 5)
    max_runs = max(int(args.max_runs or 1), 1)
    run_results = []
    store = GeoMvpStore(args.db_path)

    for index in range(max_runs):
        if index > 0 or not args.run_immediately:
            time.sleep(interval)
        started_at = now_text()
        payload = {
            "db_path": args.db_path,
            "project_id": args.project_id,
            "limit": args.limit,
            "dry_run": args.dry_run,
            "force": args.force,
            "output_dir": args.output_dir,
            "force_fail_action": args.force_fail_action,
        }
        output = run_due_schedule_items(payload)
        run_status = "success" if not output.get("failed_count") else "warning"
        job_run = store.log_job_run(
            job_name="serve-due-schedule-runner",
            project_id=args.project_id or "",
            status=run_status,
            started_at=started_at,
            input_payload={
                "project_id": args.project_id,
                "limit": args.limit,
                "dry_run": bool(args.dry_run),
                "force": bool(args.force),
                "interval_seconds": interval,
                "max_runs": max_runs,
                "run_index": index + 1,
                "run_immediately": bool(args.run_immediately),
                "db_path": str(store.db_path),
            },
            output_payload={
                "due_count": output.get("due_count"),
                "executed_count": output.get("executed_count"),
                "completed_count": output.get("completed_count"),
                "failed_count": output.get("failed_count"),
                "skipped_count": output.get("skipped_count"),
                "dry_run": bool(args.dry_run),
            },
            error_text=output.get("message") if run_status != "success" else "",
        )
        run_results.append({
            "run_index": index + 1,
            "started_at": started_at,
            "finished_at": now_text(),
            "due_count": output.get("due_count"),
            "executed_count": output.get("executed_count"),
            "completed_count": output.get("completed_count"),
            "failed_count": output.get("failed_count"),
            "skipped_count": output.get("skipped_count"),
            "dry_run": bool(args.dry_run),
            "job_run": job_run,
        })
        if args.print_each_run:
            print(json.dumps(output, ensure_ascii=False, indent=2), flush=True)

    summary = {
        "ok": True,
        "db_path": args.db_path,
        "project_id": args.project_id,
        "interval_seconds": interval,
        "max_runs": max_runs,
        "dry_run": bool(args.dry_run),
        "run_count": len(run_results),
        "total_due_count": sum(int(item.get("due_count") or 0) for item in run_results),
        "total_executed_count": sum(int(item.get("executed_count") or 0) for item in run_results),
        "total_completed_count": sum(int(item.get("completed_count") or 0) for item in run_results),
        "total_failed_count": sum(int(item.get("failed_count") or 0) for item in run_results),
        "runs": run_results,
    }
    if args.output:
        output_path = Path(args.output).resolve()
        _write_json(output_path, summary)
    else:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def _bootstrap_sync_from_feishu_record(args: argparse.Namespace) -> int:
    from .services.feishu import build_bootstrap_payload_document, write_bootstrap_bundle

    settings, client, intake_payload = _fetch_intake_payload_from_feishu_record(args.record_id)
    bundle = bootstrap_from_intake(intake_payload)

    if args.dry_run:
        output = {
            "source": {
                "table_id": settings.table_ids["intake"],
                "record_id": args.record_id,
            },
            "intake": intake_payload.to_dict(),
            "payload": build_bootstrap_payload_document(
                bundle=bundle,
                settings=settings,
                include_intake=args.include_intake,
                field_key_mode=args.field_key_mode,
            ),
        }
    else:
        output = write_bootstrap_bundle(
            client=client,
            bundle=bundle,
            include_intake=args.include_intake,
            field_key_mode=args.field_key_mode,
            mark_intake_converted=args.mark_intake_converted,
        )
        output["source"] = {
            "table_id": settings.table_ids["intake"],
            "record_id": args.record_id,
        }
        output["intake"] = intake_payload.to_dict()

    if args.output:
        output_path = Path(args.output).resolve()
        _write_json(output_path, output)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def _serve_local_api(args: argparse.Namespace) -> int:
    from .local_api import serve

    serve(args.host, args.port)
    return 0


def _serve_fastapi(args: argparse.Namespace) -> int:
    try:
        import uvicorn
    except ImportError as error:  # pragma: no cover - depends on runtime installation
        raise RuntimeError("FastAPI 运行依赖未安装，请执行 pip install -r requirements.txt") from error

    uvicorn.run(
        "geo_mvp.api.app:app",
        host=args.host,
        port=args.port,
        log_level="info",
    )
    return 0


def _serve_publish_bridge(args: argparse.Namespace) -> int:
    from .publish_bridge import serve

    serve(args.host, args.port)
    return 0


def _serve_publish_vendor_simulator(args: argparse.Namespace) -> int:
    from .publish_vendor_simulator import serve

    serve(args.host, args.port)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="GEO MVP local CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    preview = subparsers.add_parser("bootstrap-preview", help="预览 intake -> 项目骨架生成结果")
    preview.add_argument("--input", required=True, help="客户导入 JSON 文件路径")
    preview.add_argument("--output", help="可选，输出 JSON 文件路径")
    preview.set_defaults(func=_bootstrap_preview)

    payload = subparsers.add_parser("bootstrap-feishu-payload", help="输出写回飞书的 payload 预览")
    payload.add_argument("--input", required=True, help="客户导入 JSON 文件路径")
    payload.add_argument("--output", help="可选，输出 JSON 文件路径")
    payload.add_argument("--field-key-mode", choices=["id", "name"], help="字段键使用 field id 或显示名")
    payload.add_argument("--skip-intake", action="store_true", help="如果 intake 已经在飞书存在，可跳过导入表 payload")
    payload.set_defaults(func=_bootstrap_feishu_payload)

    sync = subparsers.add_parser("bootstrap-sync-feishu", help="将 bootstrap 结果直接写入飞书")
    sync.add_argument("--input", required=True, help="客户导入 JSON 文件路径")
    sync.add_argument("--output", help="可选，输出执行结果 JSON")
    sync.add_argument("--field-key-mode", choices=["id", "name"], help="字段键使用 field id 或显示名")
    sync.add_argument("--skip-intake", action="store_true", help="如果 intake 已经在飞书存在，可跳过导入表写入")
    sync.add_argument("--dry-run", action="store_true", help="不调用飞书 API，只输出待写入 payload")
    sync.set_defaults(func=_bootstrap_sync_feishu)

    intake_list = subparsers.add_parser("list-intake-records", help="列出飞书客户导入总表中的记录摘要")
    intake_list.add_argument("--limit", type=int, default=20, help="最多拉取多少条记录")
    intake_list.add_argument("--pending-only", action="store_true", help="只显示未转项目的记录")
    intake_list.add_argument("--output", help="可选，输出 JSON 文件路径")
    intake_list.set_defaults(func=_list_intake_records)

    preview_from_record = subparsers.add_parser(
        "bootstrap-preview-from-feishu-record",
        help="从飞书客户导入总表读取一条记录并预览 bootstrap 结果",
    )
    preview_from_record.add_argument("--record-id", required=True, help="客户导入总表 record_id")
    preview_from_record.add_argument("--output", help="可选，输出 JSON 文件路径")
    preview_from_record.set_defaults(func=_bootstrap_preview_from_feishu_record)

    sync_from_record = subparsers.add_parser(
        "bootstrap-sync-from-feishu-record",
        help="从飞书客户导入总表读取一条记录并写回项目骨架",
    )
    sync_from_record.add_argument("--record-id", required=True, help="客户导入总表 record_id")
    sync_from_record.add_argument("--output", help="可选，输出 JSON 文件路径")
    sync_from_record.add_argument("--field-key-mode", choices=["id", "name"], help="字段键使用 field id 或显示名")
    sync_from_record.add_argument("--include-intake", action="store_true", help="如果需要额外复制写入 intake 表，可显式开启")
    sync_from_record.add_argument("--dry-run", action="store_true", help="不调用飞书 API，只输出待写入 payload")
    sync_from_record.add_argument(
        "--mark-intake-converted",
        action="store_true",
        help="写回成功后，将客户导入总表中的该记录标记为已转项目",
    )
    sync_from_record.set_defaults(func=_bootstrap_sync_from_feishu_record)

    ollama_health = subparsers.add_parser("ollama-health", help="检查本地 Ollama 服务和模型")
    ollama_health.add_argument("--timeout", type=int, default=30, help="请求超时时间（秒）")
    ollama_health.add_argument("--output", help="可选，输出 JSON 文件路径")
    ollama_health.set_defaults(func=_ollama_health)

    local_campaign = subparsers.add_parser(
        "run-local-campaign",
        help="从本地 intake JSON 生成 GEO 本地执行包（渠道规划、草稿、发布队列、检测队列）",
    )
    local_campaign.add_argument("--input", required=True, help="客户导入 JSON 文件路径")
    local_campaign.add_argument("--output-dir", required=True, help="输出目录")
    local_campaign.add_argument("--output", help="可选，输出执行摘要 JSON")
    local_campaign.add_argument("--max-article-tasks", type=int, help="限制本轮最多生成多少篇文章任务")
    local_campaign.add_argument("--channels-per-keyword", type=int, help="覆盖默认值，指定每个核心词生成多少个发文位/文章版本")
    local_campaign.add_argument("--max-rewrite-rounds", type=int, default=1, help="审稿失败时最多自动重写几轮")
    local_campaign.add_argument("--disable-keyword-expansion", action="store_true", help="只使用输入中的核心词，不自动扩展品牌词和地域词")
    local_campaign.add_argument("--provider-id", help="文章生成使用的线上模型接口 ID；不填则按系统默认线上接口选择")
    local_campaign.add_argument("--skip-ollama", action="store_true", help="跳过 Ollama，直接生成占位草稿")
    local_campaign.add_argument("--template-only", dest="skip_ollama", action="store_true", help="只验证流程，不调用线上模型")
    local_campaign.add_argument("--fail-on-ollama-error", action="store_true", help="Ollama 出错时直接失败，而不是退回占位草稿")
    local_campaign.add_argument("--db-path", help="SQLite 本地真数据路径，默认 output/geo_mvp.sqlite")
    local_campaign.add_argument("--skip-db", action="store_true", help="只输出文件，不落本地 SQLite")
    local_campaign.set_defaults(func=_run_local_campaign)

    local_campaign_from_record = subparsers.add_parser(
        "run-local-campaign-from-feishu-record",
        help="从飞书客户导入记录直接生成 GEO 本地执行包",
    )
    local_campaign_from_record.add_argument("--record-id", required=True, help="客户导入总表 record_id")
    local_campaign_from_record.add_argument("--output-dir", required=True, help="输出目录")
    local_campaign_from_record.add_argument("--output", help="可选，输出执行摘要 JSON")
    local_campaign_from_record.add_argument("--max-article-tasks", type=int, help="限制本轮最多生成多少篇文章任务")
    local_campaign_from_record.add_argument("--channels-per-keyword", type=int, help="覆盖默认值，指定每个核心词生成多少个发文位/文章版本")
    local_campaign_from_record.add_argument("--max-rewrite-rounds", type=int, default=1, help="审稿失败时最多自动重写几轮")
    local_campaign_from_record.add_argument("--disable-keyword-expansion", action="store_true", help="只使用输入中的核心词，不自动扩展品牌词和地域词")
    local_campaign_from_record.add_argument("--provider-id", help="文章生成使用的线上模型接口 ID；不填则按系统默认线上接口选择")
    local_campaign_from_record.add_argument("--skip-ollama", action="store_true", help="跳过 Ollama，直接生成占位草稿")
    local_campaign_from_record.add_argument("--template-only", dest="skip_ollama", action="store_true", help="只验证流程，不调用线上模型")
    local_campaign_from_record.add_argument("--fail-on-ollama-error", action="store_true", help="Ollama 出错时直接失败，而不是退回占位草稿")
    local_campaign_from_record.add_argument("--db-path", help="SQLite 本地真数据路径，默认 output/geo_mvp.sqlite")
    local_campaign_from_record.add_argument("--skip-db", action="store_true", help="只输出文件，不落本地 SQLite")
    local_campaign_from_record.set_defaults(func=_run_local_campaign_from_feishu_record)

    sync_campaign_drafts = subparsers.add_parser(
        "sync-campaign-drafts-to-feishu",
        help="把本地 campaign_package 中的草稿结果回填到飞书文章任务表",
    )
    sync_campaign_drafts.add_argument("--campaign", required=True, help="campaign_package.json 路径")
    sync_campaign_drafts.add_argument("--output", help="可选，输出执行结果 JSON")
    sync_campaign_drafts.add_argument("--dry-run", action="store_true", help="只生成待更新字段，不真正调用飞书更新")
    sync_campaign_drafts.add_argument("--page-size", type=int, default=500, help="扫描文章任务表时单次读取记录数")
    sync_campaign_drafts.set_defaults(func=_sync_campaign_drafts_to_feishu)

    sync_campaign_package = subparsers.add_parser(
        "sync-campaign-package-to-feishu",
        help="把本地 campaign_package 的文章任务、发布任务、检测任务、交付记录整体回填到飞书",
    )
    sync_campaign_package.add_argument("--campaign", required=True, help="campaign_package.json 路径")
    sync_campaign_package.add_argument("--output", help="可选，输出执行结果 JSON")
    sync_campaign_package.add_argument("--dry-run", action="store_true", help="只生成待更新字段，不真正调用飞书更新")
    sync_campaign_package.add_argument("--page-size", type=int, default=500, help="扫描相关表时单次读取记录数")
    sync_campaign_package.set_defaults(func=_sync_campaign_package_to_feishu)

    publish_pending = subparsers.add_parser(
        "publish-pending-tasks",
        help="执行本地待发布/待补发任务，并回写 SQLite 状态",
    )
    publish_pending.add_argument("--project-id", required=True, help="项目 ID")
    publish_pending.add_argument("--db-path", help="SQLite 本地真数据路径，默认 output/geo_mvp.sqlite")
    publish_pending.add_argument("--limit", type=int, help="可选，限制本轮最多发布多少条")
    publish_pending.add_argument("--output", help="可选，输出执行结果 JSON")
    publish_pending.set_defaults(func=_publish_pending_tasks)

    baseline_session = subparsers.add_parser(
        "create-baseline-session",
        help="基于本地项目快照创建投放前 GEO 基线问题批次",
    )
    baseline_session.add_argument("--project-id", required=True, help="项目 ID")
    baseline_session.add_argument("--db-path", help="SQLite 本地真数据路径，默认 output/geo_mvp.sqlite")
    baseline_session.add_argument("--question-count", type=int, default=8, help="生成多少个基线问题")
    baseline_session.add_argument("--output", help="可选，输出执行结果 JSON")
    baseline_session.set_defaults(func=_create_baseline_session)

    stealth_verify = subparsers.add_parser(
        "verify-stealth-environment",
        help="写入无痕采集环境验证记录，作为检测和交付门禁证据",
    )
    stealth_verify.add_argument("--db-path", help="SQLite 本地真数据路径，默认 output/geo_mvp.sqlite")
    stealth_verify.add_argument("--project-id", default="", help="可选，关联项目 ID")
    stealth_verify.add_argument("--mode", choices=["manual", "mock"], default="manual", help="验证模式：manual 为人工验收，mock 用于本地 smoke")
    stealth_verify.add_argument("--proxy-profile", default="", help="可选，代理/通道配置名称")
    stealth_verify.add_argument("--fingerprint-profile", default="", help="可选，指纹隔离配置名称")
    stealth_verify.add_argument("--note", default="", help="可选，验证说明")
    stealth_verify.add_argument("--output", help="可选，输出执行结果 JSON")
    stealth_verify.set_defaults(func=_verify_stealth_environment)

    detection_cycle = subparsers.add_parser(
        "run-detection-cycle",
        help="执行本地检测任务，写入 detection_results 并按阈值生成补发任务",
    )
    detection_cycle.add_argument("--project-id", required=True, help="项目 ID")
    detection_cycle.add_argument("--checkpoint", help="只执行指定检测批次，例如 T+1 / T+3 / T+7")
    detection_cycle.add_argument("--force", action="store_true", help="忽略 scheduled_at，立即执行匹配到的检测任务")
    detection_cycle.add_argument("--limit", type=int, help="可选，限制本轮最多执行多少条检测任务")
    detection_cycle.add_argument("--db-path", help="SQLite 本地真数据路径，默认 output/geo_mvp.sqlite")
    detection_cycle.add_argument("--allow-manual-login", action="store_true", help="检测到豆包登录失效或人机验证时，拉起浏览器等待人工扫码/处理")
    detection_cycle.add_argument("--manual-login-timeout-seconds", type=int, default=180, help="人工扫码登录或处理验证的最长等待秒数")
    detection_cycle.add_argument("--output", help="可选，输出执行结果 JSON")
    detection_cycle.set_defaults(func=_run_detection_cycle)

    prepare_doubao_session = subparsers.add_parser(
        "prepare-doubao-session",
        help="拉起豆包浏览器登录窗口，等待扫码完成并复用持久会话",
    )
    prepare_doubao_session.add_argument("--platform", default="豆包", help="平台名称，默认豆包")
    prepare_doubao_session.add_argument("--timeout-seconds", type=int, default=180, help="等待扫码完成的最长秒数")
    prepare_doubao_session.add_argument("--user-data-dir", help="可选，覆盖浏览器持久化目录")
    prepare_doubao_session.add_argument("--output", help="可选，输出执行结果 JSON")
    prepare_doubao_session.set_defaults(func=_prepare_doubao_session)

    sync_project_snapshot = subparsers.add_parser(
        "sync-project-snapshot-to-feishu",
        help="基于本地 SQLite 项目快照，同步客户/发文/数据三入口镜像到飞书",
    )
    sync_project_snapshot.add_argument("--project-id", required=True, help="项目 ID")
    sync_project_snapshot.add_argument("--db-path", help="SQLite 本地真数据路径，默认 output/geo_mvp.sqlite")
    sync_project_snapshot.add_argument("--dry-run", action="store_true", help="只生成待更新字段，不真正调用飞书更新")
    sync_project_snapshot.add_argument("--page-size", type=int, default=500, help="扫描相关表时单次读取记录数")
    sync_project_snapshot.add_argument("--sync-scope", choices=["overview", "full"], default="full", help="同步范围：overview 只刷三入口总览，full 刷总览和细表")
    sync_project_snapshot.add_argument("--output", help="可选，输出执行结果 JSON")
    sync_project_snapshot.set_defaults(func=_sync_project_snapshot_to_feishu)

    branch_decision = subparsers.add_parser(
        "build-branch-decision",
        help="基于 SQLite 项目快照判断进入交付、补发还是人工复核",
    )
    branch_decision.add_argument("--project-id", required=True, help="项目 ID")
    branch_decision.add_argument("--db-path", help="SQLite 本地真数据路径，默认 output/geo_mvp.sqlite")
    branch_decision.add_argument("--output-dir", required=True, help="输出目录")
    branch_decision.add_argument("--max-retry-rounds", type=int, default=2, help="最多允许自动补发几轮")
    branch_decision.add_argument("--output", help="可选，输出执行结果 JSON")
    branch_decision.set_defaults(func=_build_branch_decision)

    regeneration = subparsers.add_parser(
        "prepare-regeneration-bootstrap",
        help="基于未达标关键词生成下一轮补发 bootstrap",
    )
    regeneration.add_argument("--project-id", required=True, help="项目 ID")
    regeneration.add_argument("--db-path", help="SQLite 本地真数据路径，默认 output/geo_mvp.sqlite")
    regeneration.add_argument("--output-dir", required=True, help="输出目录")
    regeneration.add_argument("--max-retry-rounds", type=int, default=2, help="最多允许自动补发几轮")
    regeneration.add_argument("--keyword-limit", type=int, help="可选，限制本轮最多补多少个关键词")
    regeneration.add_argument("--channels-per-keyword", type=int, default=1, help="补发时每个关键词的默认渠道数")
    regeneration.add_argument("--checkpoint", help="当前检测批次名称，例如 T+1")
    regeneration.add_argument("--output", help="可选，输出执行结果 JSON")
    regeneration.set_defaults(func=_prepare_regeneration_bootstrap)

    delivery_report = subparsers.add_parser(
        "build-delivery-report",
        help="基于 SQLite 项目快照生成交付或人工复核报告，并回写交付状态",
    )
    delivery_report.add_argument("--project-id", required=True, help="项目 ID")
    delivery_report.add_argument("--db-path", help="SQLite 本地真数据路径，默认 output/geo_mvp.sqlite")
    delivery_report.add_argument("--output-dir", required=True, help="输出目录")
    delivery_report.add_argument("--report-mode", choices=["delivery", "manual_review"], default="delivery", help="报告模式")
    delivery_report.add_argument("--output", help="可选，输出执行结果 JSON")
    delivery_report.set_defaults(func=_build_delivery_report)

    due_schedule = subparsers.add_parser(
        "run-due-schedule-items",
        help="执行所有到期的检测、巡检、报告和补发计划",
    )
    due_schedule.add_argument("--db-path", help="SQLite 本地真数据路径，默认 output/geo_mvp.sqlite")
    due_schedule.add_argument("--project-id", default="", help="可选，仅执行某个项目的到期计划")
    due_schedule.add_argument("--limit", type=int, default=12, help="最多执行多少条到期计划")
    due_schedule.add_argument("--output-dir", help="可选，给报告/补发动作指定输出目录")
    due_schedule.add_argument("--force", action="store_true", default=True, help="强制执行到期计划")
    due_schedule.add_argument("--dry-run", action="store_true", help="只列出将执行的计划，不真正写回")
    due_schedule.add_argument("--force-fail-action", default="", help="测试用：强制指定动作失败，逗号分隔或 *")
    due_schedule.add_argument("--output", help="可选，输出执行结果 JSON")
    due_schedule.set_defaults(func=_run_due_schedule_items)

    due_schedule_runner = subparsers.add_parser(
        "serve-due-schedule-runner",
        help="按固定间隔可控执行到期计划，用于本地计划任务或 n8n 编排",
    )
    due_schedule_runner.add_argument("--db-path", help="SQLite 本地真数据路径，默认 output/geo_mvp.sqlite")
    due_schedule_runner.add_argument("--project-id", default="", help="可选，仅执行某个项目的到期计划")
    due_schedule_runner.add_argument("--limit", type=int, default=12, help="每轮最多执行多少条到期计划")
    due_schedule_runner.add_argument("--interval-seconds", type=int, default=300, help="两轮执行之间的间隔秒数，最小 5 秒")
    due_schedule_runner.add_argument("--max-runs", type=int, default=1, help="最多运行多少轮，默认 1 轮后退出")
    due_schedule_runner.add_argument("--run-immediately", action="store_true", help="启动后立即执行第一轮")
    due_schedule_runner.add_argument("--output-dir", help="可选，给报告/补发动作指定输出目录")
    due_schedule_runner.add_argument("--force", action="store_true", default=True, help="强制执行到期计划")
    due_schedule_runner.add_argument("--dry-run", action="store_true", help="只列出将执行的计划，不真正写回")
    due_schedule_runner.add_argument("--print-each-run", action="store_true", help="每轮都打印完整执行结果")
    due_schedule_runner.add_argument("--force-fail-action", default="", help="测试用：强制指定动作失败，逗号分隔或 *")
    due_schedule_runner.add_argument("--output", help="可选，输出汇总结果 JSON")
    due_schedule_runner.set_defaults(func=_serve_due_schedule_runner)

    local_api = subparsers.add_parser(
        "serve-local-api",
        help="启动 GEO 本地 HTTP API，供 n8n 或其他本地工具调用",
    )
    local_api.add_argument("--host", default="127.0.0.1", help="绑定地址")
    local_api.add_argument("--port", type=int, default=8789, help="监听端口")
    local_api.set_defaults(func=_serve_local_api)

    fastapi_api = subparsers.add_parser(
        "serve-fastapi",
        help="启动 GEO FastAPI 模块化单体 API（默认 8788，供新工作台并行接入）",
    )
    fastapi_api.add_argument("--host", default="127.0.0.1", help="绑定地址")
    fastapi_api.add_argument("--port", type=int, default=8788, help="监听端口")
    fastapi_api.set_defaults(func=_serve_fastapi)

    publish_bridge = subparsers.add_parser(
        "serve-publish-bridge",
        help="启动 GEO 本地发布桥，接住统一发文请求并按规则路由",
    )
    publish_bridge.add_argument("--host", default="127.0.0.1", help="绑定地址")
    publish_bridge.add_argument("--port", type=int, default=8797, help="监听端口")
    publish_bridge.set_defaults(func=_serve_publish_bridge)

    publish_vendor_simulator = subparsers.add_parser(
        "serve-publish-vendor-simulator",
        help="启动本地供应商模拟器，用于验证发布桥 forward 路由",
    )
    publish_vendor_simulator.add_argument("--host", default="127.0.0.1", help="绑定地址")
    publish_vendor_simulator.add_argument("--port", type=int, default=8807, help="监听端口")
    publish_vendor_simulator.set_defaults(func=_serve_publish_vendor_simulator)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    started_at = now_text()
    try:
        return args.func(args)
    except Exception as exc:
        try:
            from .storage import GeoMvpStore

            store = GeoMvpStore(getattr(args, "db_path", None))
            command_name = str(getattr(args, "command", "") or getattr(args.func, "__name__", "unknown"))
            project_id = str(getattr(args, "project_id", "") or "")
            input_payload = {
                key: value
                for key, value in vars(args).items()
                if key not in {"func"} and isinstance(value, (str, int, float, bool, type(None)))
            }
            job_run = store.log_job_run(
                job_name=command_name,
                project_id=project_id,
                status="failed",
                started_at=started_at,
                input_payload=input_payload,
                output_payload={},
                idempotency_key=f"{command_name}:{project_id}:{json.dumps(input_payload, ensure_ascii=False, sort_keys=True)}",
                error_code="cli_command_failed",
                error_text=str(exc),
                error_payload={
                    "error_type": exc.__class__.__name__,
                    "error_message": str(exc),
                    "retryable": True,
                    "next_action": "检查命令参数、外部平台配置或运行日志后重试。",
                },
            )
            store.record_task_error(
                job_name=command_name,
                project_id=project_id,
                job_run_id=job_run["job_run_id"],
                entity_type="project" if project_id else "command",
                entity_id=project_id or command_name,
                severity="error",
                error=exc,
                error_code="cli_command_failed",
                retryable=True,
                next_action="检查命令参数、外部平台配置或运行日志后重试。",
                context=input_payload,
            )
        except Exception as log_exc:
            print(f"failed to record command error: {log_exc}", file=sys.stderr)
        print(f"{exc.__class__.__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
