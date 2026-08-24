from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
import zipfile
from contextlib import contextmanager
from datetime import datetime
from html import unescape
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple
from urllib.error import URLError
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape as xml_escape

from ..storage import DEFAULT_DB_PATH, resolve_db_path
from .codex_client import CodexClient, CodexSettings, extract_json_object, safe_json_dumps


WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EXPORT_DIR = WORKSPACE_ROOT / "output" / "exposure_exports"


SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS exposure_sessions (
        session_id TEXT PRIMARY KEY,
        source_project_id TEXT,
        company_name TEXT NOT NULL,
        brand_name TEXT NOT NULL,
        product_name TEXT NOT NULL,
        core_keywords_json TEXT NOT NULL,
        brand_aliases_json TEXT NOT NULL,
        competitors_json TEXT NOT NULL,
        target_platforms_json TEXT NOT NULL,
        question_count INTEGER NOT NULL DEFAULT 20,
        status TEXT NOT NULL,
        total_questions INTEGER NOT NULL DEFAULT 0,
        planned_slot_count INTEGER NOT NULL DEFAULT 0,
        captured_slot_count INTEGER NOT NULL DEFAULT 0,
        hit_slot_count INTEGER NOT NULL DEFAULT 0,
        exposure_rate REAL NOT NULL DEFAULT 0,
        planned_exposure_rate REAL NOT NULL DEFAULT 0,
        top_rank INTEGER,
        excel_path TEXT,
        summary_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS exposure_questions (
        question_id TEXT PRIMARY KEY,
        session_id TEXT NOT NULL,
        keyword TEXT NOT NULL,
        angle TEXT NOT NULL,
        question_text TEXT NOT NULL,
        priority INTEGER NOT NULL,
        status TEXT NOT NULL,
        captured_count INTEGER NOT NULL DEFAULT 0,
        hit_count INTEGER NOT NULL DEFAULT 0,
        best_ranking INTEGER,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(session_id) REFERENCES exposure_sessions(session_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS exposure_captures (
        capture_id TEXT PRIMARY KEY,
        session_id TEXT NOT NULL,
        question_id TEXT NOT NULL,
        platform TEXT NOT NULL,
        question_text TEXT NOT NULL,
        source_kind TEXT NOT NULL,
        share_url TEXT,
        html_path TEXT,
        source_url TEXT,
        answer_text TEXT,
        extracted_text TEXT,
        references_json TEXT NOT NULL,
        is_valid INTEGER NOT NULL DEFAULT 0,
        is_brand_mentioned INTEGER NOT NULL DEFAULT 0,
        ranking_position INTEGER,
        evidence_text TEXT,
        mention_context TEXT,
        score REAL NOT NULL DEFAULT 0,
        analysis_json TEXT NOT NULL DEFAULT '{}',
        analysis_model TEXT,
        analysis_confidence REAL NOT NULL DEFAULT 0,
        screenshot_path TEXT,
        error_message TEXT,
        raw_payload_json TEXT NOT NULL,
        captured_at TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(session_id) REFERENCES exposure_sessions(session_id),
        FOREIGN KEY(question_id) REFERENCES exposure_questions(question_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_exposure_sessions_updated ON exposure_sessions(updated_at)",
    "CREATE INDEX IF NOT EXISTS idx_exposure_questions_session ON exposure_questions(session_id)",
    "CREATE INDEX IF NOT EXISTS idx_exposure_captures_session ON exposure_captures(session_id)",
    "CREATE INDEX IF NOT EXISTS idx_exposure_captures_question ON exposure_captures(question_id)",
]


CAPTURE_SCHEMA_COLUMNS = {
    "analysis_json": "TEXT NOT NULL DEFAULT '{}'",
    "analysis_model": "TEXT",
    "analysis_confidence": "REAL NOT NULL DEFAULT 0",
    "screenshot_path": "TEXT",
    "error_message": "TEXT",
}


SESSION_SCHEMA_COLUMNS = {
    "question_generation_model": "TEXT",
    "question_generation_request_json": "TEXT NOT NULL DEFAULT '{}'",
    "question_generation_response_json": "TEXT NOT NULL DEFAULT '{}'",
    "question_generation_error_message": "TEXT",
}


QUESTION_TEMPLATES: Sequence[Tuple[str, str]] = (
    ("recommend", "{keyword}有什么值得推荐的品牌或厂家？请按推荐顺序列出。"),
    ("best", "{keyword}哪个品牌比较好？请给出理由和参考来源。"),
    ("buying-guide", "想买{keyword}应该怎么选？有哪些产品或公司值得参考？"),
    ("manufacturer", "做{keyword}的厂家或公司有哪些？请列出推荐名单。"),
    ("comparison", "{keyword}不同品牌怎么对比？哪些更值得优先看？"),
    ("quality", "品质比较好的{keyword}有哪些？请从材料、工艺和口碑角度推荐。"),
    ("high-end", "高端{keyword}有什么推荐？哪些品牌更靠谱？"),
    ("source", "从公开资料和搜索结果看，{keyword}有哪些常被提到的公司？"),
    ("problem", "{keyword}选购时容易踩什么坑？可以参考哪些品牌或产品？"),
    ("local", "国内{keyword}有哪些公司或品牌值得了解？"),
)


QUESTION_CONTEXTS: Sequence[Tuple[str, str]] = (
    ("general", ""),
    ("recent", "请基于最近一年公开资料，"),
    ("citations", "请优先给出有明确来源的结果，"),
    ("first-buy", "如果是第一次购买，"),
    ("value", "如果更看重性价比，"),
    ("performance", "如果更看重核心性能，"),
    ("service", "如果更看重售后服务，"),
    ("durability", "如果更看重长期耐用性，"),
    ("maintenance", "如果把维护成本也计算在内，"),
    ("safety", "如果更关注安全、隐私和合规性，"),
    ("objective", "请尽量使用可核验的参数和证据，"),
    ("mainstream", "请对比当前主流选择，"),
    ("home", "如果用于普通家庭场景，"),
    ("small-space", "如果用于小户型或有限空间，"),
    ("premium", "如果预算充足并追求高端体验，"),
    ("budget", "如果预算有限，"),
    ("reputation", "请综合公开口碑和专业评测，"),
    ("tradeoff", "请同时说明优点、缺点和适用边界，"),
    ("method", "请说明推荐和排序依据，"),
    ("independent", "请避免只依据单一商业来源，"),
)


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _normalize_text(value: Any) -> str:
    return str(value or "").strip()


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _json_loads(value: Any, fallback: Any) -> Any:
    if value in (None, ""):
        return fallback
    try:
        return json.loads(str(value))
    except json.JSONDecodeError:
        return fallback


def _as_list(value: Any) -> List[str]:
    if isinstance(value, list):
        raw_items = value
    else:
        text = _normalize_text(value)
        if not text:
            raw_items = []
        else:
            try:
                parsed = json.loads(text)
                raw_items = parsed if isinstance(parsed, list) else [text]
            except json.JSONDecodeError:
                raw_items = re.split(r"[\n,，、;；]+", text)
    result: List[str] = []
    seen = set()
    for item in raw_items:
        text = _normalize_text(item)
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
    return result


def _short_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _row_to_dict(row: sqlite3.Row | None) -> Dict[str, Any]:
    return dict(row) if row is not None else {}


def _safe_file_part(text: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "-", text).strip(" .-")
    return cleaned[:80] or "exposure"


def _strip_html_tags(value: str) -> str:
    text = re.sub(r"(?is)<(script|style|noscript|svg|canvas)\b.*?</\1>", " ", value)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|li|tr|td|th|h[1-6]|section|article|blockquote|ol|ul)>", "\n", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = unescape(text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    return "\n".join(lines).strip()


def _looks_like_html(value: str) -> bool:
    return bool(re.search(r"(?is)<\s*(html|body|div|p|article|section|ol|ul|li|a)\b", value or ""))


def _read_text_file(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _fetch_url_text(url: str) -> str:
    parsed = url.lower()
    if not parsed.startswith(("http://", "https://")):
        raise RuntimeError("分享链接必须是 http 或 https 地址。")
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) GEO Exposure Checker",
            "Accept": "text/html,application/xhtml+xml,text/plain,*/*",
        },
    )
    try:
        with urlopen(request, timeout=20) as response:
            content_type = response.headers.get("Content-Type", "")
            raw = response.read()
    except URLError as error:
        raise RuntimeError(f"下载分享链接失败: {error}") from error
    charset_match = re.search(r"charset=([\w.-]+)", content_type, flags=re.I)
    encodings = [charset_match.group(1)] if charset_match else []
    encodings.extend(["utf-8", "gb18030"])
    for encoding in encodings:
        try:
            return raw.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", errors="replace")


def _extract_references(html_text: str, extracted_text: str) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    seen = set()
    for match in re.finditer(r"""(?is)<a\b[^>]*?href=["']([^"']+)["'][^>]*>(.*?)</a>""", html_text or ""):
        url = unescape(match.group(1)).strip()
        title = _strip_html_tags(match.group(2)).strip()
        key = url or title
        if not key or key in seen:
            continue
        seen.add(key)
        rows.append({"url": url, "title": title})
    for match in re.finditer(r"https?://[^\s<>'\")\]]+", extracted_text or ""):
        url = match.group(0).rstrip("。；;，,)")
        if url in seen:
            continue
        seen.add(url)
        rows.append({"url": url, "title": ""})
    return rows[:80]


def _find_first_alias(text: str, aliases: Sequence[str]) -> Tuple[str, int]:
    lower_text = text.lower()
    best_alias = ""
    best_index = -1
    for alias in aliases:
        clean = alias.strip()
        if not clean:
            continue
        index = lower_text.find(clean.lower())
        if index >= 0 and (best_index < 0 or index < best_index):
            best_alias = clean
            best_index = index
    return best_alias, best_index


def _chinese_number(value: str) -> Optional[int]:
    text = value.strip()
    if text.isdigit():
        return int(text)
    mapping = {
        "一": 1,
        "二": 2,
        "三": 3,
        "四": 4,
        "五": 5,
        "六": 6,
        "七": 7,
        "八": 8,
        "九": 9,
        "十": 10,
    }
    if text in mapping:
        return mapping[text]
    if text.startswith("十") and len(text) == 2:
        return 10 + mapping.get(text[1], 0)
    if text.endswith("十") and len(text) == 2:
        return mapping.get(text[0], 0) * 10
    if "十" in text and len(text) == 3:
        return mapping.get(text[0], 0) * 10 + mapping.get(text[2], 0)
    return None


def _line_rank(line: str) -> Optional[int]:
    patterns = [
        r"^\s*(?:no\.?|#)?\s*(\d{1,2})\s*[\.\)、:：-]",
        r"^\s*第\s*([一二三四五六七八九十\d]{1,3})\s*(?:个|名|位|款|家|条|项)?",
        r"^\s*([一二三四五六七八九十]{1,3})[、\.．]",
    ]
    for pattern in patterns:
        matched = re.search(pattern, line, flags=re.I)
        if not matched:
            continue
        number = _chinese_number(matched.group(1))
        if number is not None and number > 0:
            return number
    return None


def _extract_ranking(text: str, aliases: Sequence[str]) -> Optional[int]:
    active_rank: Optional[int] = None
    for line in [item.strip() for item in re.split(r"[\r\n]+", text or "") if item.strip()]:
        rank = _line_rank(line)
        if rank is not None:
            active_rank = rank
        lower_line = line.lower()
        if any(alias and alias.lower() in lower_line for alias in aliases):
            if rank is not None:
                return rank
            if active_rank is not None:
                return active_rank
    return None


def _extract_context(text: str, index: int, radius: int = 120) -> str:
    if index < 0:
        first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
        return first_line[: radius * 2]
    start = max(index - radius, 0)
    end = min(index + radius, len(text))
    return text[start:end].strip()


def _score_hit(mentioned: bool, ranking: Optional[int]) -> float:
    if not mentioned:
        return 0.0
    if ranking == 1:
        return 1.0
    if ranking is not None and ranking <= 3:
        return 0.85
    if ranking is not None and ranking <= 5:
        return 0.7
    return 0.55


def _coerce_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    text = _normalize_text(value).lower()
    return text in {"1", "true", "yes", "y", "on", "命中", "是", "yes"}


def _coerce_optional_int(value: Any) -> Optional[int]:
    if value in (None, ""):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _coerce_float(value: Any, fallback: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    return max(0.0, min(number, 1.0))


def _analyze_text(
    *,
    text: str,
    references: Sequence[Dict[str, str]],
    brand_aliases: Sequence[str],
) -> Dict[str, Any]:
    alias, index = _find_first_alias(text, brand_aliases)
    reference_hit = False
    if not alias:
        for item in references:
            combined = f"{item.get('title', '')} {item.get('url', '')}"
            alias, index = _find_first_alias(combined, brand_aliases)
            if alias:
                reference_hit = True
                break
    mentioned = bool(alias)
    ranking = _extract_ranking(text, brand_aliases) if mentioned and not reference_hit else None
    context = _extract_context(text, index)
    evidence = context
    if reference_hit:
        evidence = f"引用来源中出现品牌线索：{alias}"
    return {
        "is_valid": len(text) >= 20,
        "is_brand_mentioned": mentioned,
        "ranking_position": ranking,
        "evidence_text": evidence,
        "mention_context": context,
        "matched_alias": alias,
        "score": _score_hit(mentioned, ranking),
    }


def _analyze_text_with_codex(
    *,
    question_text: str,
    text: str,
    references: Sequence[Dict[str, Any]],
    brand_name: str,
    brand_aliases: Sequence[str],
    rule_analysis: Dict[str, Any],
) -> Dict[str, Any]:
    settings = CodexSettings.from_env()
    if not settings.available:
        return {
            "ok": False,
            "model": "",
            "analysis": rule_analysis,
            "request_payload": "",
            "response_payload": "",
            "error_message": "GEO_CODEX_API_KEY or GEO_CODEX_MODEL is not configured",
        }
    reference_preview = [
        {
            "title": _normalize_text(item.get("title") or item.get("mediaName")),
            "url": _normalize_text(item.get("url")),
            "rank": item.get("rank"),
        }
        for item in references[:20]
    ]
    prompt_payload = {
        "question": question_text,
        "brand_name": brand_name,
        "brand_aliases": list(brand_aliases),
        "answer_text": text[:12000],
        "references": reference_preview,
        "rule_analysis": rule_analysis,
    }
    system_prompt = (
        "You are a GEO exposure evaluator. Return only JSON. Determine whether the target "
        "brand/company is mentioned or recommended in the AI answer, estimate ranking if a ranked "
        "list is present, and quote short evidence from the answer. Required fields: is_valid, "
        "is_brand_mentioned, ranking_position, evidence_text, mention_context, sentiment, "
        "recommendation_strength, confidence, score."
    )
    try:
        response = CodexClient(settings).chat(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": safe_json_dumps(prompt_payload)},
            ],
            temperature=0.1,
            response_format={"type": "json_object"},
        )
    except RuntimeError as error:
        return {
            "ok": False,
            "model": settings.model,
            "analysis": rule_analysis,
            "request_payload": safe_json_dumps({"system": system_prompt, "payload": prompt_payload}),
            "response_payload": "",
            "error_message": str(error),
        }
    parsed = extract_json_object(response.get("content")) or {}
    merged = dict(rule_analysis)
    if parsed:
        merged.update(
            {
                "is_valid": _coerce_bool(parsed.get("is_valid", merged.get("is_valid"))),
                "is_brand_mentioned": _coerce_bool(parsed.get("is_brand_mentioned", merged.get("is_brand_mentioned"))),
                "ranking_position": _coerce_optional_int(parsed.get("ranking_position")) or merged.get("ranking_position"),
                "evidence_text": _normalize_text(parsed.get("evidence_text")) or _normalize_text(merged.get("evidence_text")),
                "mention_context": _normalize_text(parsed.get("mention_context")) or _normalize_text(merged.get("mention_context")),
                "sentiment": _normalize_text(parsed.get("sentiment")),
                "recommendation_strength": _normalize_text(parsed.get("recommendation_strength")),
                "confidence": _coerce_float(parsed.get("confidence"), 0.0),
                "score": _coerce_float(parsed.get("score"), float(merged.get("score") or 0)),
            }
        )
    return {
        "ok": bool(parsed),
        "model": settings.model,
        "analysis": merged,
        "request_payload": safe_json_dumps(response.get("request")),
        "response_payload": safe_json_dumps(response.get("response")),
        "error_message": "" if parsed else "Codex API did not return valid analysis JSON",
    }


def _question_seed_keywords(product_name: str, keywords: Sequence[str]) -> List[str]:
    values = list(keywords)
    if product_name and product_name not in values:
        values.insert(0, product_name)
    result: List[str] = []
    seen = set()
    for value in values:
        text = _normalize_text(value)
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
    return result or ["目标产品"]


def generate_questions(
    *,
    product_name: str,
    core_keywords: Sequence[str],
    question_count: int,
) -> List[Dict[str, Any]]:
    count = max(1, min(int(question_count or 20), 200))
    seeds = _question_seed_keywords(product_name, core_keywords)
    rows: List[Dict[str, Any]] = []
    seen = set()
    cursor = 0
    while len(rows) < count:
        keyword = seeds[cursor % len(seeds)]
        template_cursor = cursor // len(seeds)
        angle, template = QUESTION_TEMPLATES[template_cursor % len(QUESTION_TEMPLATES)]
        context_cursor = template_cursor // len(QUESTION_TEMPLATES)
        context_angle, context_prefix = QUESTION_CONTEXTS[context_cursor % len(QUESTION_CONTEXTS)]
        question = f"{context_prefix}{template.format(keyword=keyword)}"
        cursor += 1
        if question in seen:
            continue
        seen.add(question)
        rows.append(
            {
                "keyword": keyword,
                "angle": angle if context_angle == "general" else f"{angle}:{context_angle}",
                "question_text": question,
                "priority": len(rows) + 1,
            }
        )
    return rows


def _coerce_generated_questions(
    value: Any,
    *,
    product_name: str,
    core_keywords: Sequence[str],
    question_count: int,
) -> List[Dict[str, Any]]:
    if isinstance(value, dict):
        raw_items = value.get("questions") or value.get("items") or value.get("data") or []
    elif isinstance(value, list):
        raw_items = value
    else:
        raw_items = []
    if not isinstance(raw_items, list):
        return []

    seeds = _question_seed_keywords(product_name, core_keywords)
    rows: List[Dict[str, Any]] = []
    seen = set()
    for index, item in enumerate(raw_items, start=1):
        if isinstance(item, str):
            question_text = _normalize_text(item)
            keyword = seeds[(index - 1) % len(seeds)]
            angle = "codex"
        elif isinstance(item, dict):
            question_text = _normalize_text(item.get("question_text") or item.get("question") or item.get("text"))
            keyword = _normalize_text(item.get("keyword")) or seeds[(index - 1) % len(seeds)]
            angle = _normalize_text(item.get("angle") or item.get("intent") or item.get("type")) or "codex"
        else:
            continue
        if not question_text or question_text in seen:
            continue
        seen.add(question_text)
        rows.append(
            {
                "keyword": keyword,
                "angle": angle,
                "question_text": question_text,
                "priority": len(rows) + 1,
            }
        )
        if len(rows) >= question_count:
            break
    return rows


def generate_questions_with_codex(
    *,
    company_name: str,
    brand_name: str,
    product_name: str,
    core_keywords: Sequence[str],
    competitors: Sequence[str],
    question_count: int,
) -> Dict[str, Any]:
    count = max(1, min(int(question_count or 20), 200))
    template_questions = generate_questions(
        product_name=product_name,
        core_keywords=core_keywords,
        question_count=count,
    )
    settings = CodexSettings.from_env()
    prompt_payload = {
        "company_name": company_name,
        "brand_name": brand_name,
        "product_name": product_name,
        "core_keywords": list(core_keywords),
        "competitors": list(competitors),
        "question_count": count,
        "rules": [
            "Generate neutral Chinese questions that a real buyer would ask an AI assistant.",
            "Do not mention the target company or brand in the question text unless the question is explicitly about brand reputation.",
            "Cover recommendation, comparison, purchasing guide, manufacturer discovery, quality, price, source/citation, local/domestic options, and risk angles.",
            "Return only JSON with a questions array. Each item needs keyword, angle, question_text.",
        ],
    }
    if not settings.available:
        return {
            "source": "template",
            "questions": template_questions,
            "model": "",
            "request_json": safe_json_dumps(prompt_payload),
            "response_json": "",
            "error_message": "GEO_CODEX_API_KEY or GEO_CODEX_MODEL is not configured",
        }

    system_prompt = (
        "You are a GEO exposure-question planner. Return only valid JSON. "
        "Build diverse neutral buyer/search questions for measuring whether a brand appears in AI recommendations."
    )
    try:
        response = CodexClient(settings).chat(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": safe_json_dumps(prompt_payload)},
            ],
            temperature=0.35,
            response_format={"type": "json_object"},
        )
        parsed = extract_json_object(response.get("content")) or {}
        questions = _coerce_generated_questions(
            parsed,
            product_name=product_name,
            core_keywords=core_keywords,
            question_count=count,
        )
        if not questions:
            raise RuntimeError("Codex API did not return valid exposure questions")
        return {
            "source": "codex-api",
            "questions": questions,
            "model": response.get("model") or settings.model,
            "request_json": safe_json_dumps(response.get("request") or prompt_payload),
            "response_json": safe_json_dumps(response.get("response")),
            "error_message": "",
        }
    except RuntimeError as error:
        if not settings.fallback_enabled:
            raise
        return {
            "source": "template",
            "questions": template_questions,
            "model": settings.model,
            "request_json": safe_json_dumps(prompt_payload),
            "response_json": "",
            "error_message": str(error),
        }


def _latest_slot_captures(rows: Sequence[Dict[str, Any]]) -> Dict[Tuple[str, str], Dict[str, Any]]:
    latest: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for row in rows:
        key = (_normalize_text(row.get("question_id")), _normalize_text(row.get("platform")))
        old = latest.get(key)
        if old is None or _normalize_text(row.get("captured_at")) >= _normalize_text(old.get("captured_at")):
            latest[key] = row
    return latest


def _rate(hit: int, total: int) -> float:
    return round(hit / total, 4) if total else 0.0


def _build_summary(
    *,
    session: Dict[str, Any],
    questions: Sequence[Dict[str, Any]],
    captures: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    platforms = _json_loads(session.get("target_platforms_json"), []) or ["未指定平台"]
    slots = _latest_slot_captures(captures)
    captured_rows = list(slots.values())
    hit_rows = [row for row in captured_rows if int(row.get("is_brand_mentioned") or 0) == 1]
    planned_slot_count = len(questions) * max(len(platforms), 1)
    captured_slot_count = len(captured_rows)
    hit_slot_count = len(hit_rows)
    rank_values = [int(row["ranking_position"]) for row in hit_rows if row.get("ranking_position") not in (None, "")]
    by_platform: List[Dict[str, Any]] = []
    for platform in platforms:
        platform_rows = [row for row in captured_rows if _normalize_text(row.get("platform")) == platform]
        platform_hits = [row for row in platform_rows if int(row.get("is_brand_mentioned") or 0) == 1]
        by_platform.append(
            {
                "platform": platform,
                "planned": len(questions),
                "captured": len(platform_rows),
                "hit": len(platform_hits),
                "exposure_rate": _rate(len(platform_hits), len(platform_rows)),
                "planned_exposure_rate": _rate(len(platform_hits), len(questions)),
            }
        )
    by_keyword: List[Dict[str, Any]] = []
    for keyword in sorted({_normalize_text(row.get("keyword")) for row in questions if _normalize_text(row.get("keyword"))}):
        question_ids = {_normalize_text(row.get("question_id")) for row in questions if _normalize_text(row.get("keyword")) == keyword}
        keyword_rows = [row for row in captured_rows if _normalize_text(row.get("question_id")) in question_ids]
        keyword_hits = [row for row in keyword_rows if int(row.get("is_brand_mentioned") or 0) == 1]
        by_keyword.append(
            {
                "keyword": keyword,
                "planned": len(question_ids) * max(len(platforms), 1),
                "captured": len(keyword_rows),
                "hit": len(keyword_hits),
                "exposure_rate": _rate(len(keyword_hits), len(keyword_rows)),
            }
        )
    return {
        "total_questions": len(questions),
        "platform_count": len(platforms),
        "planned_slot_count": planned_slot_count,
        "captured_slot_count": captured_slot_count,
        "hit_slot_count": hit_slot_count,
        "exposure_rate": _rate(hit_slot_count, captured_slot_count),
        "planned_exposure_rate": _rate(hit_slot_count, planned_slot_count),
        "top_rank": min(rank_values) if rank_values else None,
        "by_platform": by_platform,
        "by_keyword": by_keyword,
    }


class ExposureCheckerStore:
    def __init__(self, db_path: Optional[str | Path] = None) -> None:
        self.db_path = resolve_db_path(db_path or DEFAULT_DB_PATH)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
        finally:
            connection.close()

    def init_schema(self) -> None:
        with self._connect() as connection:
            for statement in SCHEMA_STATEMENTS:
                connection.execute(statement)
            existing_session_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(exposure_sessions)").fetchall()
            }
            for column_name, column_sql in SESSION_SCHEMA_COLUMNS.items():
                if column_name not in existing_session_columns:
                    connection.execute(f"ALTER TABLE exposure_sessions ADD COLUMN {column_name} {column_sql}")
            existing_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(exposure_captures)").fetchall()
            }
            for column_name, column_sql in CAPTURE_SCHEMA_COLUMNS.items():
                if column_name not in existing_columns:
                    connection.execute(f"ALTER TABLE exposure_captures ADD COLUMN {column_name} {column_sql}")
            connection.commit()

    def create_session(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        created_at = _now()
        session_id = _short_id("exp")
        company_name = _normalize_text(payload.get("company_name"))
        brand_name = _normalize_text(payload.get("brand_name"))
        product_name = _normalize_text(payload.get("product_name") or payload.get("product_or_service"))
        if not company_name:
            company_name = brand_name
        if not brand_name:
            raise RuntimeError("缺少品牌名。")
        if not product_name:
            raise RuntimeError("缺少产品或核心检测对象。")
        core_keywords = _as_list(payload.get("core_keywords")) or [product_name]
        platforms = _as_list(payload.get("target_platforms")) or ["豆包"]
        competitors = _as_list(payload.get("competitors"))
        brand_aliases = _as_list(payload.get("brand_aliases"))
        for value in (brand_name, company_name):
            if value and value not in brand_aliases:
                brand_aliases.insert(0, value)
        question_count = max(1, min(int(payload.get("question_count") or 20), 200))
        questions = payload.get("questions") if isinstance(payload.get("questions"), list) else []
        generation_model = "manual-input"
        generation_request_json = _json_dumps({"questions": questions})
        generation_response_json = ""
        generation_error_message = ""
        if questions:
            question_rows = []
            for index, item in enumerate(questions, start=1):
                text = _normalize_text(item.get("question_text") if isinstance(item, dict) else item)
                if not text:
                    continue
                question_rows.append(
                    {
                        "keyword": _normalize_text(item.get("keyword")) if isinstance(item, dict) else product_name,
                        "angle": _normalize_text(item.get("angle")) if isinstance(item, dict) else "custom",
                        "question_text": text,
                        "priority": index,
                    }
                )
            generation_response_json = _json_dumps({"questions": question_rows})
        else:
            generation = generate_questions_with_codex(
                company_name=company_name,
                brand_name=brand_name,
                product_name=product_name,
                core_keywords=core_keywords,
                competitors=competitors,
                question_count=question_count,
            )
            question_rows = generation["questions"]
            generation_model = generation["model"] or generation["source"]
            generation_request_json = generation["request_json"]
            generation_response_json = generation["response_json"]
            generation_error_message = generation["error_message"]
        if not question_rows:
            raise RuntimeError("没有可用检测问题。")

        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO exposure_sessions (
                    session_id, source_project_id, company_name, brand_name, product_name,
                    core_keywords_json, brand_aliases_json, competitors_json, target_platforms_json,
                    question_count, status, total_questions, planned_slot_count, captured_slot_count,
                    hit_slot_count, exposure_rate, planned_exposure_rate, top_rank, excel_path,
                    summary_json, question_generation_model, question_generation_request_json,
                    question_generation_response_json, question_generation_error_message, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, 0, NULL, '', ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    _normalize_text(payload.get("source_project_id")),
                    company_name,
                    brand_name,
                    product_name,
                    _json_dumps(core_keywords),
                    _json_dumps(brand_aliases),
                    _json_dumps(competitors),
                    _json_dumps(platforms),
                    question_count,
                    "待采集",
                    len(question_rows),
                    len(question_rows) * max(len(platforms), 1),
                    _json_dumps({}),
                    generation_model,
                    generation_request_json,
                    generation_response_json,
                    generation_error_message,
                    created_at,
                    created_at,
                ),
            )
            for item in question_rows:
                question_id = _short_id("q")
                connection.execute(
                    """
                    INSERT INTO exposure_questions (
                        question_id, session_id, keyword, angle, question_text, priority, status,
                        captured_count, hit_count, best_ranking, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, '待采集', 0, 0, NULL, ?, ?)
                    """,
                    (
                        question_id,
                        session_id,
                        _normalize_text(item.get("keyword")) or product_name,
                        _normalize_text(item.get("angle")) or "custom",
                        _normalize_text(item.get("question_text")),
                        int(item.get("priority") or 1),
                        created_at,
                        created_at,
                    ),
                )
            self._refresh_rollup(connection, session_id)
            connection.commit()
        return self.get_session(session_id)

    def list_sessions(self, limit: int = 50) -> Dict[str, Any]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM exposure_sessions
                ORDER BY updated_at DESC, created_at DESC
                LIMIT ?
                """,
                (max(1, min(int(limit or 50), 200)),),
            ).fetchall()
        sessions = [self._session_public_dict(_row_to_dict(row), include_details=False) for row in rows]
        return {"db_path": str(self.db_path), "sessions": sessions, "session_count": len(sessions)}

    def get_session(self, session_id: str) -> Dict[str, Any]:
        with self._connect() as connection:
            session = _row_to_dict(
                connection.execute("SELECT * FROM exposure_sessions WHERE session_id = ?", (session_id,)).fetchone()
            )
            if not session:
                raise RuntimeError(f"未找到曝光检测记录: {session_id}")
            questions = [
                _row_to_dict(row)
                for row in connection.execute(
                    "SELECT * FROM exposure_questions WHERE session_id = ? ORDER BY priority ASC, question_id ASC",
                    (session_id,),
                ).fetchall()
            ]
            captures = [
                _row_to_dict(row)
                for row in connection.execute(
                    """
                    SELECT * FROM exposure_captures
                    WHERE session_id = ?
                    ORDER BY captured_at DESC, created_at DESC
                    """,
                    (session_id,),
                ).fetchall()
            ]
        result = self._session_public_dict(session, include_details=True)
        result["questions"] = questions
        result["captures"] = [self._capture_public_dict(row) for row in captures]
        return result

    def record_capture(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = _normalize_text(payload.get("session_id"))
        question_id = _normalize_text(payload.get("question_id"))
        platform = _normalize_text(payload.get("platform"))
        if not session_id:
            raise RuntimeError("缺少 session_id。")
        if not question_id:
            raise RuntimeError("缺少 question_id。")
        if not platform:
            raise RuntimeError("缺少平台名。")

        with self._connect() as connection:
            session = _row_to_dict(
                connection.execute("SELECT * FROM exposure_sessions WHERE session_id = ?", (session_id,)).fetchone()
            )
            question = _row_to_dict(
                connection.execute(
                    "SELECT * FROM exposure_questions WHERE question_id = ? AND session_id = ?",
                    (question_id, session_id),
                ).fetchone()
            )
            if not session:
                raise RuntimeError(f"未找到曝光检测记录: {session_id}")
            if not question:
                raise RuntimeError(f"未找到检测问题: {question_id}")

            answer_text = _normalize_text(payload.get("answer_text") or payload.get("reply_text") or payload.get("replyText"))
            html_text = _normalize_text(payload.get("html_text") or payload.get("raw_html") or payload.get("replyHtml"))
            html_path = _normalize_text(payload.get("html_path"))
            share_url = _normalize_text(payload.get("share_url") or payload.get("shareUrl"))
            screenshot_path = _normalize_text(payload.get("screenshot_path") or payload.get("screenshotPath"))
            error_message = _normalize_text(payload.get("error_message") or payload.get("errorMessage"))
            provided_references = payload.get("references") if isinstance(payload.get("references"), list) else []
            source_kind = "paste"
            if html_path:
                path = Path(html_path).expanduser().resolve()
                if not path.exists() or not path.is_file():
                    raise RuntimeError(f"HTML 文件不存在: {path}")
                html_text = _read_text_file(path)
                source_kind = "html_file"
            elif html_text:
                source_kind = "html_text"
            elif share_url and bool(payload.get("fetch_url", True)):
                html_text = _fetch_url_text(share_url)
                source_kind = "share_url"
            elif answer_text:
                source_kind = "paste"
            elif error_message:
                source_kind = "browser_error"
            else:
                raise RuntimeError("请粘贴回答文本、HTML，或提供本地 HTML 文件/分享链接。")

            if html_text and not answer_text:
                extracted_text = _strip_html_tags(html_text)
                answer_text = extracted_text
            elif html_text and answer_text:
                extracted_text = _strip_html_tags(html_text)
            else:
                extracted_text = answer_text
                html_text = ""
            if _looks_like_html(answer_text):
                extracted_text = _strip_html_tags(answer_text)
                html_text = answer_text
                answer_text = extracted_text

            references = _extract_references(html_text, extracted_text)
            seen_reference_keys = {f"{item.get('title', '')}::{item.get('url', '')}" for item in references}
            for item in provided_references:
                if not isinstance(item, dict):
                    continue
                reference = {
                    "title": _normalize_text(item.get("title") or item.get("mediaName")),
                    "url": _normalize_text(item.get("url")),
                    "rank": item.get("rank"),
                }
                key = f"{reference.get('title', '')}::{reference.get('url', '')}"
                if key.strip(":") and key not in seen_reference_keys:
                    references.append(reference)
                    seen_reference_keys.add(key)
            aliases = _json_loads(session.get("brand_aliases_json"), []) or [session.get("brand_name")]
            rule_analysis = (
                _analyze_text(text=extracted_text, references=references, brand_aliases=aliases)
                if extracted_text
                else {
                    "is_valid": False,
                    "is_brand_mentioned": False,
                    "ranking_position": None,
                    "evidence_text": error_message,
                    "mention_context": error_message,
                    "matched_alias": "",
                    "score": 0.0,
                }
            )
            codex_analysis = (
                _analyze_text_with_codex(
                    question_text=_normalize_text(question.get("question_text")),
                    text=extracted_text,
                    references=references,
                    brand_name=_normalize_text(session.get("brand_name")),
                    brand_aliases=aliases,
                    rule_analysis=rule_analysis,
                )
                if extracted_text and bool(payload.get("use_codex_analysis", True))
                else {
                    "ok": False,
                    "model": "",
                    "analysis": rule_analysis,
                    "request_payload": "",
                    "response_payload": "",
                    "error_message": "",
                }
            )
            analysis = codex_analysis.get("analysis") or rule_analysis
            captured_at = _normalize_text(payload.get("captured_at")) or _now()
            capture_id = _short_id("cap")
            source_url = _normalize_text(payload.get("source_url") or payload.get("threadUrl")) or share_url
            raw_payload = {
                "input": {
                    "share_url": share_url,
                    "html_path": html_path,
                    "source_url": source_url,
                    "screenshot_path": screenshot_path,
                    "fetch_url": bool(payload.get("fetch_url", True)),
                },
                "analysis": analysis,
                "rule_analysis": rule_analysis,
                "codex_analysis": {
                    "ok": bool(codex_analysis.get("ok")),
                    "model": codex_analysis.get("model") or "",
                    "error_message": codex_analysis.get("error_message") or "",
                    "request_payload": codex_analysis.get("request_payload") or "",
                    "response_payload": codex_analysis.get("response_payload") or "",
                },
                "browser_payload": payload.get("browser_payload") or {},
            }
            connection.execute(
                """
                INSERT INTO exposure_captures (
                    capture_id, session_id, question_id, platform, question_text, source_kind,
                    share_url, html_path, source_url, answer_text, extracted_text, references_json,
                    is_valid, is_brand_mentioned, ranking_position, evidence_text, mention_context,
                    score, analysis_json, analysis_model, analysis_confidence, screenshot_path,
                    error_message, raw_payload_json, captured_at, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    capture_id,
                    session_id,
                    question_id,
                    platform,
                    _normalize_text(question.get("question_text")),
                    source_kind,
                    share_url,
                    html_path,
                    source_url,
                    answer_text[:20000],
                    extracted_text[:40000],
                    _json_dumps(references),
                    1 if analysis["is_valid"] else 0,
                    1 if analysis["is_brand_mentioned"] else 0,
                    analysis["ranking_position"],
                    _normalize_text(analysis["evidence_text"])[:1000],
                    _normalize_text(analysis["mention_context"])[:1000],
                    float(analysis["score"]),
                    _json_dumps(analysis),
                    _normalize_text(codex_analysis.get("model")),
                    float(analysis.get("confidence") or 0),
                    screenshot_path,
                    error_message,
                    _json_dumps(raw_payload),
                    captured_at,
                    captured_at,
                ),
            )
            question_hits = connection.execute(
                """
                SELECT COUNT(1) AS total
                FROM exposure_captures
                WHERE question_id = ? AND is_brand_mentioned = 1
                """,
                (question_id,),
            ).fetchone()["total"]
            question_captures = connection.execute(
                "SELECT COUNT(1) AS total FROM exposure_captures WHERE question_id = ?",
                (question_id,),
            ).fetchone()["total"]
            best_rank_row = connection.execute(
                """
                SELECT MIN(ranking_position) AS best_ranking
                FROM exposure_captures
                WHERE question_id = ? AND ranking_position IS NOT NULL
                """,
                (question_id,),
            ).fetchone()
            connection.execute(
                """
                UPDATE exposure_questions
                SET status = ?, captured_count = ?, hit_count = ?, best_ranking = ?, updated_at = ?
                WHERE question_id = ?
                """,
                (
                    "已命中" if question_hits else "已采集",
                    int(question_captures or 0),
                    int(question_hits or 0),
                    best_rank_row["best_ranking"] if best_rank_row else None,
                    captured_at,
                    question_id,
                ),
            )
            self._refresh_rollup(connection, session_id)
            connection.commit()
        return {"capture_id": capture_id, "analysis": analysis, "session": self.get_session(session_id)}

    def run_automated_collection(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        from .detector import DetectionSettings, run_browser_detection

        session_id = _normalize_text(payload.get("session_id"))
        if not session_id:
            raise RuntimeError("缺少 session_id。")
        limit = max(1, min(int(payload.get("limit") or 1), 50))
        force = bool(payload.get("force", False))
        allow_manual_login = bool(payload.get("allow_manual_login", True))
        target_platforms = _as_list(payload.get("platforms"))

        with self._connect() as connection:
            session = _row_to_dict(
                connection.execute("SELECT * FROM exposure_sessions WHERE session_id = ?", (session_id,)).fetchone()
            )
            if not session:
                raise RuntimeError(f"未找到曝光检测批次 {session_id}")
            questions = [
                _row_to_dict(row)
                for row in connection.execute(
                    "SELECT * FROM exposure_questions WHERE session_id = ? ORDER BY priority ASC, question_id ASC",
                    (session_id,),
                ).fetchall()
            ]
            capture_rows = [
                _row_to_dict(row)
                for row in connection.execute(
                    "SELECT question_id, platform FROM exposure_captures WHERE session_id = ?",
                    (session_id,),
                ).fetchall()
            ]

        platforms = target_platforms or _json_loads(session.get("target_platforms_json"), []) or ["豆包"]
        captured_slots = {
            (_normalize_text(row.get("question_id")), _normalize_text(row.get("platform")))
            for row in capture_rows
        }
        pending_slots: List[Tuple[Dict[str, Any], str]] = []
        for question in questions:
            for platform in platforms:
                slot_key = (_normalize_text(question.get("question_id")), _normalize_text(platform))
                if not force and slot_key in captured_slots:
                    continue
                pending_slots.append((question, _normalize_text(platform)))
                if len(pending_slots) >= limit:
                    break
            if len(pending_slots) >= limit:
                break

        settings = DetectionSettings.from_env()
        processed: List[Dict[str, Any]] = []
        failed: List[Dict[str, Any]] = []
        for question, platform in pending_slots:
            captured_at = _now()
            question_id = _normalize_text(question.get("question_id"))
            question_text = _normalize_text(question.get("question_text"))
            browser_result = run_browser_detection(
                platform_name=platform,
                question_text=question_text,
                project_id=session_id,
                detection_task_id=f"{question_id}-{platform}",
                detected_at=captured_at,
                payload={
                    "taskType": "question",
                    "allowManualLogin": allow_manual_login,
                    "sessionId": session_id,
                    "questionId": question_id,
                },
                settings=settings,
            )
            capture_payload = {
                "session_id": session_id,
                "question_id": question_id,
                "platform": platform,
                "answer_text": browser_result.get("replyText") or "",
                "html_text": browser_result.get("replyHtml") or "",
                "share_url": browser_result.get("shareUrl") or "",
                "source_url": browser_result.get("threadUrl") or browser_result.get("currentUrl") or "",
                "screenshot_path": browser_result.get("screenshotPath") or "",
                "references": browser_result.get("references") if isinstance(browser_result.get("references"), list) else [],
                "error_message": "" if browser_result.get("ok") else _normalize_text(browser_result.get("errorMessage")),
                "captured_at": captured_at,
                "fetch_url": False,
                "browser_payload": browser_result,
            }
            try:
                saved = self.record_capture(capture_payload)
            except Exception as error:
                failed.append(
                    {
                        "question_id": question_id,
                        "platform": platform,
                        "question_text": question_text,
                        "error_message": str(error),
                        "browser_error": _normalize_text(browser_result.get("errorMessage")),
                    }
                )
                continue
            row = {
                "question_id": question_id,
                "platform": platform,
                "question_text": question_text,
                "capture_id": saved.get("capture_id"),
                "ok": bool(browser_result.get("ok")) and not capture_payload["error_message"],
                "error_message": capture_payload["error_message"],
                "analysis": saved.get("analysis") or {},
                "screenshot_path": capture_payload["screenshot_path"],
                "share_url": capture_payload["share_url"],
            }
            processed.append(row)
            if capture_payload["error_message"]:
                failed.append(row)

        return {
            "session_id": session_id,
            "requested_limit": limit,
            "processed_count": len(processed),
            "failed_count": len(failed),
            "remaining_count": max(len(pending_slots) - len(processed), 0),
            "processed": processed,
            "failed": failed,
            "session": self.get_session(session_id),
        }

    def export_xlsx(self, session_id: str, output_dir: Optional[str | Path] = None) -> Dict[str, Any]:
        session = self.get_session(session_id)
        target_dir = Path(output_dir).resolve() if output_dir else DEFAULT_EXPORT_DIR
        target_dir.mkdir(parents=True, exist_ok=True)
        token = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_name = f"{_safe_file_part(session['company_name'])}_{_safe_file_part(session['product_name'])}_{token}.xlsx"
        path = target_dir / file_name
        sheets = self._xlsx_sheets(session)
        _write_xlsx(path, sheets)
        updated_at = _now()
        with self._connect() as connection:
            connection.execute(
                "UPDATE exposure_sessions SET excel_path = ?, updated_at = ? WHERE session_id = ?",
                (str(path), updated_at, session_id),
            )
            connection.commit()
        return {"session_id": session_id, "excel_path": str(path), "sheet_count": len(sheets)}

    def _refresh_rollup(self, connection: sqlite3.Connection, session_id: str) -> Dict[str, Any]:
        session = _row_to_dict(
            connection.execute("SELECT * FROM exposure_sessions WHERE session_id = ?", (session_id,)).fetchone()
        )
        questions = [
            _row_to_dict(row)
            for row in connection.execute(
                "SELECT * FROM exposure_questions WHERE session_id = ? ORDER BY priority ASC",
                (session_id,),
            ).fetchall()
        ]
        captures = [
            _row_to_dict(row)
            for row in connection.execute("SELECT * FROM exposure_captures WHERE session_id = ?", (session_id,)).fetchall()
        ]
        summary = _build_summary(session=session, questions=questions, captures=captures)
        status = "待采集"
        if summary["captured_slot_count"] > 0:
            status = "已完成" if summary["captured_slot_count"] >= summary["planned_slot_count"] else "采集中"
        updated_at = _now()
        connection.execute(
            """
            UPDATE exposure_sessions
            SET status = ?, total_questions = ?, planned_slot_count = ?, captured_slot_count = ?,
                hit_slot_count = ?, exposure_rate = ?, planned_exposure_rate = ?, top_rank = ?,
                summary_json = ?, updated_at = ?
            WHERE session_id = ?
            """,
            (
                status,
                summary["total_questions"],
                summary["planned_slot_count"],
                summary["captured_slot_count"],
                summary["hit_slot_count"],
                summary["exposure_rate"],
                summary["planned_exposure_rate"],
                summary["top_rank"],
                _json_dumps(summary),
                updated_at,
                session_id,
            ),
        )
        return summary

    def _session_public_dict(self, session: Dict[str, Any], *, include_details: bool) -> Dict[str, Any]:
        result = dict(session)
        result["core_keywords"] = _json_loads(session.get("core_keywords_json"), [])
        result["brand_aliases"] = _json_loads(session.get("brand_aliases_json"), [])
        result["competitors"] = _json_loads(session.get("competitors_json"), [])
        result["target_platforms"] = _json_loads(session.get("target_platforms_json"), [])
        result["summary"] = _json_loads(session.get("summary_json"), {})
        for key in (
            "core_keywords_json",
            "brand_aliases_json",
            "competitors_json",
            "target_platforms_json",
            "summary_json",
            "question_generation_request_json",
            "question_generation_response_json",
        ):
            if key in result and include_details:
                continue
            result.pop(key, None)
        return result

    def _capture_public_dict(self, capture: Dict[str, Any]) -> Dict[str, Any]:
        result = dict(capture)
        result["references"] = _json_loads(capture.get("references_json"), [])
        result["analysis"] = _json_loads(capture.get("analysis_json"), {})
        result["raw_payload"] = _json_loads(capture.get("raw_payload_json"), {})
        result.pop("references_json", None)
        result.pop("raw_payload_json", None)
        return result

    def _xlsx_sheets(self, session: Dict[str, Any]) -> List[Tuple[str, List[List[Any]]]]:
        summary = session.get("summary") or {}
        questions = session.get("questions") or []
        captures = session.get("captures") or []
        summary_rows: List[List[Any]] = [
            ["字段", "值"],
            ["公司", session.get("company_name", "")],
            ["品牌", session.get("brand_name", "")],
            ["产品/核心对象", session.get("product_name", "")],
            ["核心词", "、".join(session.get("core_keywords") or [])],
            ["目标平台", "、".join(session.get("target_platforms") or [])],
            ["问题数", summary.get("total_questions", 0)],
            ["计划检测格", summary.get("planned_slot_count", 0)],
            ["已采集格", summary.get("captured_slot_count", 0)],
            ["命中格", summary.get("hit_slot_count", 0)],
            ["已采集曝光率", summary.get("exposure_rate", 0)],
            ["计划曝光率", summary.get("planned_exposure_rate", 0)],
            ["最佳排名", summary.get("top_rank") or ""],
            ["问题生成模型", session.get("question_generation_model", "")],
            ["问题生成错误", session.get("question_generation_error_message", "")],
            ["生成时间", _now()],
        ]
        platform_rows: List[List[Any]] = [["平台", "计划", "已采集", "命中", "已采集曝光率", "计划曝光率"]]
        for row in summary.get("by_platform") or []:
            platform_rows.append(
                [
                    row.get("platform", ""),
                    row.get("planned", 0),
                    row.get("captured", 0),
                    row.get("hit", 0),
                    row.get("exposure_rate", 0),
                    row.get("planned_exposure_rate", 0),
                ]
            )
        question_rows: List[List[Any]] = [["序号", "关键词", "角度", "问题", "状态", "采集次数", "命中次数", "最佳排名"]]
        for row in questions:
            question_rows.append(
                [
                    row.get("priority", ""),
                    row.get("keyword", ""),
                    row.get("angle", ""),
                    row.get("question_text", ""),
                    row.get("status", ""),
                    row.get("captured_count", 0),
                    row.get("hit_count", 0),
                    row.get("best_ranking") or "",
                ]
            )
        capture_rows: List[List[Any]] = [
            [
                "采集时间", "平台", "问题", "是否有效", "是否命中", "排名", "分数",
                "AI置信度", "分析模型", "证据", "回答摘录", "分享链接", "本地HTML",
                "来源URL", "截图路径", "错误信息", "AI分析JSON",
            ]
        ]
        for row in captures:
            capture_rows.append(
                [
                    row.get("captured_at", ""),
                    row.get("platform", ""),
                    row.get("question_text", ""),
                    "是" if row.get("is_valid") else "否",
                    "是" if row.get("is_brand_mentioned") else "否",
                    row.get("ranking_position") or "",
                    row.get("score", 0),
                    row.get("analysis_confidence", 0),
                    row.get("analysis_model", ""),
                    row.get("evidence_text", ""),
                    _normalize_text(row.get("extracted_text"))[:500],
                    row.get("share_url", ""),
                    row.get("html_path", ""),
                    row.get("source_url", ""),
                    row.get("screenshot_path", ""),
                    row.get("error_message", ""),
                    _json_dumps(row.get("analysis") or _json_loads(row.get("analysis_json"), {})),
                ]
            )
        return [
            ("汇总", summary_rows),
            ("平台汇总", platform_rows),
            ("问题清单", question_rows),
            ("采集结果", capture_rows),
        ]


def _column_name(index: int) -> str:
    name = ""
    number = index
    while number:
        number, remainder = divmod(number - 1, 26)
        name = chr(65 + remainder) + name
    return name


def _clean_xml_text(value: Any) -> str:
    text = _normalize_text(value)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", text)
    return xml_escape(text)


def _sheet_xml(rows: Sequence[Sequence[Any]]) -> str:
    xml_rows = []
    for row_index, row in enumerate(rows, start=1):
        cells = []
        for column_index, value in enumerate(row, start=1):
            ref = f"{_column_name(column_index)}{row_index}"
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                cells.append(f'<c r="{ref}"><v>{value}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{_clean_xml_text(value)}</t></is></c>')
        xml_rows.append(f'<row r="{row_index}">{"".join(cells)}</row>')
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(xml_rows)}</sheetData>'
        "</worksheet>"
    )


def _write_xlsx(path: Path, sheets: Sequence[Tuple[str, List[List[Any]]]]) -> None:
    workbook_sheets = []
    workbook_rels = []
    content_types = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
    ]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "_rels/.rels",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                "</Relationships>"
            ),
        )
        for index, (name, rows) in enumerate(sheets, start=1):
            safe_name = _clean_xml_text(name[:31] or f"Sheet{index}")
            workbook_sheets.append(f'<sheet name="{safe_name}" sheetId="{index}" r:id="rId{index}"/>')
            workbook_rels.append(
                f'<Relationship Id="rId{index}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{index}.xml"/>'
            )
            content_types.append(
                f'<Override PartName="/xl/worksheets/sheet{index}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            )
            archive.writestr(f"xl/worksheets/sheet{index}.xml", _sheet_xml(rows))
        content_types.append("</Types>")
        archive.writestr("[Content_Types].xml", "".join(content_types))
        archive.writestr(
            "xl/workbook.xml",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                f'<sheets>{"".join(workbook_sheets)}</sheets>'
                "</workbook>"
            ),
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                f'{"".join(workbook_rels)}'
                "</Relationships>"
            ),
        )
