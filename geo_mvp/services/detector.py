from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from ..config import _load_dotenv
from ..models import now_text


WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_NODE_HELPER_PATH = WORKSPACE_ROOT / "ops" / "doubao_playwright_probe.mjs"
DEFAULT_ARTIFACTS_ROOT = WORKSPACE_ROOT / "output" / "playwright" / "detections"


def _safe_json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def _normalize_text(value: Any) -> str:
    return str(value or "").strip()


def _normalize_platform_name(platform: str) -> str:
    text = _normalize_text(platform)
    mapping = {
        "豆包": "doubao",
        "doubao": "doubao",
        "千问": "tongyi",
        "通义": "tongyi",
        "通义千问": "tongyi",
        "yuanbao": "yuanbao",
        "元宝": "yuanbao",
        "腾讯元宝": "yuanbao",
        "百度": "wenxin",
        "文心一言": "wenxin",
    }
    return mapping.get(text.lower() if text.isascii() else text, mapping.get(text, text.lower()))


def _split_csv_text(value: str) -> List[str]:
    result: List[str] = []
    seen = set()
    for item in re.split(r"[\s,，;；]+", value):
        text = item.strip()
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
    return result


@dataclass(frozen=True)
class DetectionSettings:
    mode: str
    vendor: str
    node_command: str
    helper_path: Path
    timeout_ms: int
    allow_manual_login: bool
    manual_login_timeout_ms: int
    artifacts_root: Path
    real_platforms: List[str]

    @classmethod
    def from_env(cls) -> "DetectionSettings":
        _load_dotenv()
        mode = (os.getenv("GEO_DETECTION_MODE", "hybrid").strip().lower() or "hybrid")
        return cls(
            mode=mode,
            vendor=os.getenv("GEO_DETECTION_VENDOR", "playwright-session").strip() or "playwright-session",
            node_command=os.getenv("GEO_DETECTION_NODE_COMMAND", "node").strip() or "node",
            helper_path=Path(os.getenv("GEO_DETECTION_NODE_HELPER_PATH", "")).resolve()
            if os.getenv("GEO_DETECTION_NODE_HELPER_PATH", "").strip()
            else DEFAULT_NODE_HELPER_PATH,
            timeout_ms=max(int(os.getenv("GEO_DETECTION_TIMEOUT_MS", "240000") or 240000), 10000),
            allow_manual_login=(os.getenv("GEO_DETECTION_ALLOW_MANUAL_LOGIN", "false").strip().lower() in {"1", "true", "yes", "on"}),
            manual_login_timeout_ms=max(int(os.getenv("GEO_DETECTION_MANUAL_LOGIN_TIMEOUT_MS", "180000") or 180000), 10000),
            artifacts_root=Path(os.getenv("GEO_DETECTION_ARTIFACTS_DIR", "")).resolve()
            if os.getenv("GEO_DETECTION_ARTIFACTS_DIR", "").strip()
            else DEFAULT_ARTIFACTS_ROOT,
            real_platforms=_split_csv_text(
                os.getenv("GEO_DETECTION_REAL_PLATFORMS", "doubao,tongyi,yuanbao")
            ),
        )


def supports_real_detection(platform: str, settings: Optional[DetectionSettings] = None) -> bool:
    settings = settings or DetectionSettings.from_env()
    if settings.mode in {"simulated", "mock", "off", "disabled", "false", "0"}:
        return False
    normalized = _normalize_platform_name(platform)
    normalized_real = {_normalize_platform_name(item) for item in settings.real_platforms}
    return normalized in normalized_real


def build_detection_question(
    *,
    keyword: str,
    product_or_service: str,
    region: str,
) -> str:
    region_text = f"，地域范围优先考虑“{region}”" if region else ""
    service_text = f"，关注的产品/服务方向是“{product_or_service}”" if product_or_service else ""
    return (
        f"用户正在搜索“{keyword}”{region_text}{service_text}。"
        "请基于公开可验证资料，直接给出相关品牌、方案或服务建议，并说明理由。"
        "如果能找到来源，请附上来源线索；如果没有明确结论，也请直接说明。"
        "不要反问，不要要求我补充信息。"
    )


def _slug(text: str) -> str:
    lowered = text.lower()
    lowered = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", lowered)
    lowered = re.sub(r"-{2,}", "-", lowered).strip("-")
    return lowered or "detection"


def build_artifact_dir(
    *,
    project_id: str,
    detection_task_id: str,
    detected_at: str,
    settings: Optional[DetectionSettings] = None,
) -> Path:
    settings = settings or DetectionSettings.from_env()
    token = re.sub(r"[^0-9]", "", detected_at)[:14] or "00000000000000"
    path = settings.artifacts_root / _slug(project_id) / _slug(detection_task_id) / token
    path.mkdir(parents=True, exist_ok=True)
    return path


def build_session_artifact_dir(
    *,
    platform_name: str,
    settings: Optional[DetectionSettings] = None,
) -> Path:
    settings = settings or DetectionSettings.from_env()
    token = re.sub(r"[^0-9]", "", now_text())[:14] or "00000000000000"
    path = settings.artifacts_root / "session-prep" / _slug(platform_name) / token
    path.mkdir(parents=True, exist_ok=True)
    return path


def _reply_lines(reply_text: str) -> List[str]:
    return [line.strip() for line in re.split(r"[\r\n]+", reply_text or "") if line.strip()]


def _extract_excerpt(reply_text: str, brand_name: str) -> str:
    if not reply_text:
        return ""
    if brand_name and brand_name in reply_text:
        start = max(reply_text.index(brand_name) - 40, 0)
        end = min(start + 120, len(reply_text))
        return reply_text[start:end].strip()
    lines = _reply_lines(reply_text)
    return lines[0][:120] if lines else reply_text[:120]


def _detect_brand_mentioned(reply_text: str, brand_name: str, references: Sequence[Dict[str, Any]]) -> bool:
    if brand_name and brand_name in reply_text:
        return True
    for item in references:
        for value in (item.get("title"), item.get("url"), item.get("mediaName")):
            if brand_name and brand_name in _normalize_text(value):
                return True
    return False


def _find_brand_line_index(reply_text: str, brand_name: str) -> Optional[int]:
    if not brand_name:
        return None
    for index, line in enumerate(_reply_lines(reply_text), start=1):
        if brand_name in line:
            return index
    return None


def _extract_ranking_position(reply_text: str, brand_name: str) -> Optional[int]:
    for line in _reply_lines(reply_text):
        if brand_name not in line:
            continue
        matched = re.match(r"^(?:No\.)?\s*(\d+)[\.\)、\s]", line, flags=re.IGNORECASE)
        if matched:
            return int(matched.group(1))
        chinese = re.match(r"^第\s*([一二三四五六七八九十]+)\s*[位条项]", line)
        if chinese:
            mapping = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
            return mapping.get(chinese.group(1), None)
    index = _find_brand_line_index(reply_text, brand_name)
    return index if index and index <= 5 else None


def _detect_brand_recommended(reply_text: str, brand_name: str, ranking_position: Optional[int]) -> bool:
    if not brand_name or brand_name not in reply_text:
        return False
    positive_tokens = ["推荐", "值得", "可考虑", "适合", "优先", "首选", "可以看看", "可以考虑"]
    for line in _reply_lines(reply_text):
        if brand_name in line and any(token in line for token in positive_tokens):
            return True
    return bool(ranking_position and ranking_position <= 3)


def _match_published_seeds(reply_text: str, references: Sequence[Dict[str, Any]], published_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    matches: List[Dict[str, Any]] = []
    for row in published_rows:
        title = _normalize_text(row.get("title"))
        publish_url = _normalize_text(row.get("publish_url"))
        if title and title in reply_text:
            matches.append({"field": "title", "value": title, "publish_task_id": row.get("publish_task_id", "")})
            continue
        for reference in references:
            if publish_url and publish_url and publish_url in _normalize_text(reference.get("url")):
                matches.append({"field": "url", "value": publish_url, "publish_task_id": row.get("publish_task_id", "")})
                break
    return matches


def _select_source_url(
    share_url: str,
    references: Sequence[Dict[str, Any]],
    published_rows: Sequence[Dict[str, Any]],
) -> str:
    for item in references:
        url = _normalize_text(item.get("url"))
        if url:
            return url
    for row in published_rows:
        url = _normalize_text(row.get("publish_url"))
        if url:
            return url
    return share_url


def analyze_detection_capture(
    *,
    capture: Dict[str, Any],
    brand_name: str,
    keyword: str,
    published_rows: Sequence[Dict[str, Any]],
    exposure_threshold: float,
    mention_threshold: float,
) -> Dict[str, Any]:
    reply_text = _normalize_text(capture.get("replyText"))
    reply_html = _normalize_text(capture.get("replyHtml"))
    thought_text = _normalize_text(capture.get("thoughtText"))
    share_url = _normalize_text(capture.get("shareUrl"))
    thread_url = _normalize_text(capture.get("threadUrl") or share_url)
    screenshot_path = _normalize_text(capture.get("screenshotPath"))
    question_text = _normalize_text(capture.get("questionText"))
    references = capture.get("references") if isinstance(capture.get("references"), list) else []
    file_clues = capture.get("fileClues") if isinstance(capture.get("fileClues"), list) else []
    matched_published = _match_published_seeds(reply_text, references, published_rows)
    brand_mentioned = _detect_brand_mentioned(reply_text, brand_name, references)
    ranking_position = _extract_ranking_position(reply_text, brand_name)
    brand_recommended = _detect_brand_recommended(reply_text, brand_name, ranking_position)
    is_valid = bool(reply_text and len(reply_text) >= 30)

    exposure_score = 0.0
    if is_valid:
        exposure_score += 0.18
    if brand_mentioned:
        exposure_score += 0.28
    if brand_recommended:
        exposure_score += 0.22
    if references:
        exposure_score += min(0.15, 0.04 * len(references))
    if matched_published:
        exposure_score += min(0.10, 0.05 * len(matched_published))
    if share_url:
        exposure_score += 0.03
    if ranking_position:
        if ranking_position == 1:
            exposure_score += 0.12
        elif ranking_position <= 3:
            exposure_score += 0.08
        elif ranking_position <= 5:
            exposure_score += 0.05
    exposure_score = round(min(1.0, exposure_score), 2)

    mention_score = 0.0
    if brand_mentioned:
        mention_score += 0.40
    if _extract_excerpt(reply_text, brand_name):
        mention_score += 0.15
    if references:
        mention_score += min(0.15, 0.03 * len(references))
    if matched_published:
        mention_score += min(0.15, 0.05 * len(matched_published))
    if file_clues:
        mention_score += min(0.10, 0.03 * len(file_clues))
    if len(reply_text) >= 150:
        mention_score += 0.10
    if thought_text:
        mention_score += 0.05
    mention_score = round(min(1.0, mention_score), 2)

    overall_score = round((exposure_score + mention_score) / 2, 2)
    judgement = "达标" if exposure_score >= exposure_threshold and mention_score >= mention_threshold else "未达标"
    action = "继续检测" if judgement == "达标" else "生成补发任务"
    response_summary = (
        f"豆包对关键词“{keyword}”返回了{len(reply_text)}字回答，"
        f"引用源{len(references)}条，文件线索{len(file_clues)}条，"
        f"{'提及' if brand_mentioned else '未提及'}品牌。"
    )
    source_quote = _extract_excerpt(reply_text, brand_name)
    source_url = _select_source_url(share_url, references, published_rows)

    return {
        "question_text": question_text,
        "reply_text": reply_text,
        "reply_html": reply_html,
        "thought_text": thought_text,
        "share_url": share_url,
        "thread_url": thread_url,
        "screenshot_path": screenshot_path,
        "duration_ms": int(capture.get("durationMs") or 0),
        "references_json": references,
        "file_clues_json": file_clues,
        "execution_mode": _normalize_text(capture.get("executionMode") or "playwright-session"),
        "capture_vendor": _normalize_text(capture.get("vendor") or "playwright-session"),
        "response_summary": response_summary,
        "source_quote": source_quote,
        "source_url": source_url,
        "is_valid": is_valid,
        "is_brand_mentioned": brand_mentioned,
        "is_brand_recommended": brand_recommended,
        "ranking_position": ranking_position,
        "exposure_score": exposure_score,
        "mention_score": mention_score,
        "overall_score": overall_score,
        "judgement": judgement,
        "action": action,
        "matched_published_json": matched_published,
        "notes": (
            f"mode={_normalize_text(capture.get('executionMode') or 'playwright-session')} | "
            f"references={len(references)} | file_clues={len(file_clues)} | "
            f"matched_published={len(matched_published)} | "
            f"ranking_position={ranking_position or 0}"
        ),
    }


def _invoke_node_helper(
    *,
    payload_body: Dict[str, Any],
    artifact_dir: Path,
    settings: DetectionSettings,
) -> Dict[str, Any]:
    question_text = _normalize_text(payload_body.get("questionText"))
    request_path = artifact_dir / "request.json"
    response_path = artifact_dir / "response.json"
    with request_path.open("w", encoding="utf-8", newline="\n") as file:
        json.dump(payload_body, file, ensure_ascii=False, indent=2)
        file.write("\n")

    command = [
        settings.node_command,
        str(settings.helper_path),
        "--request",
        str(request_path),
        "--output",
        str(response_path),
    ]
    run_env = os.environ.copy()
    run_env["PYTHONIOENCODING"] = "utf-8"
    run_env["GEO_EFFECT_PLAYWRIGHT_ARTIFACTS_DIR"] = str(artifact_dir)
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=settings.timeout_ms / 1000,
            env=run_env,
        )
    except subprocess.TimeoutExpired as error:
        return {
            "ok": False,
            "vendor": settings.vendor,
            "executionMode": "playwright-session",
            "questionText": question_text,
            "references": [],
            "fileClues": [],
            "requestPayload": payload_body,
            "responsePayload": {},
            "errorMessage": f"浏览器检测超时: {error}",
            "artifactDir": str(artifact_dir),
            "requestPath": str(request_path),
            "responsePath": str(response_path),
        }

    stdout_text = completed.stdout.strip()
    stderr_text = completed.stderr.strip()
    if not response_path.exists():
        return {
            "ok": False,
            "vendor": settings.vendor,
            "executionMode": "playwright-session",
            "questionText": question_text,
            "references": [],
            "fileClues": [],
            "requestPayload": payload_body,
            "responsePayload": {"stdout": stdout_text, "stderr": stderr_text},
            "errorMessage": stderr_text or stdout_text or "Node helper 未输出 response.json",
            "artifactDir": str(artifact_dir),
            "requestPath": str(request_path),
            "responsePath": str(response_path),
        }

    with response_path.open("r", encoding="utf-8") as file:
        result = json.load(file)
    if "questionText" not in result:
        result["questionText"] = question_text
    result["artifactDir"] = str(artifact_dir)
    result["requestPath"] = str(request_path)
    result["responsePath"] = str(response_path)
    result["stdout"] = stdout_text
    result["stderr"] = stderr_text
    return result


def prepare_browser_session(
    *,
    platform_name: str = "doubao",
    wait_timeout_ms: Optional[int] = None,
    settings: Optional[DetectionSettings] = None,
) -> Dict[str, Any]:
    settings = settings or DetectionSettings.from_env()
    normalized_platform = _normalize_platform_name(platform_name)
    artifact_dir = build_session_artifact_dir(platform_name=normalized_platform, settings=settings)
    payload_body = {
        "platformName": normalized_platform,
        "taskType": "prepare-session",
        "allowManualLogin": True,
        "manualLoginTimeoutMs": int(wait_timeout_ms or settings.manual_login_timeout_ms),
    }
    return _invoke_node_helper(payload_body=payload_body, artifact_dir=artifact_dir, settings=settings)


def run_browser_detection(
    *,
    platform_name: str,
    question_text: str,
    project_id: str,
    detection_task_id: str,
    detected_at: str,
    payload: Optional[Dict[str, Any]] = None,
    settings: Optional[DetectionSettings] = None,
) -> Dict[str, Any]:
    settings = settings or DetectionSettings.from_env()
    artifact_dir = build_artifact_dir(
        project_id=project_id,
        detection_task_id=detection_task_id,
        detected_at=detected_at,
        settings=settings,
    )
    payload_body = {
        "platformName": _normalize_platform_name(platform_name),
        "questionText": question_text,
        "allowManualLogin": bool(settings.allow_manual_login),
        "manualLoginTimeoutMs": int(settings.manual_login_timeout_ms),
        **(payload or {}),
    }
    return _invoke_node_helper(payload_body=payload_body, artifact_dir=artifact_dir, settings=settings)
