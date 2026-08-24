from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List


KNOWLEDGE_FILES = {
    "company": "company.md",
    "brand_facts": "brand-facts.md",
    "optimization_directions": "optimization-directions.md",
    "competitors": "competitors.md",
}


def _text(value: Any) -> str:
    return str(value or "").strip()


def _list(value: Any) -> List[str]:
    if isinstance(value, list):
        return [_text(item) for item in value if _text(item)]
    return [item.strip() for item in _text(value).splitlines() if item.strip()]


def _slug(value: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9_-]+", "-", _text(value)).strip("-")
    return normalized.lower() or "company"


def knowledge_dir(db_path: str | Path, company_id: str) -> Path:
    db = Path(db_path).resolve()
    return db.parent / "company_knowledge" / _slug(company_id)


def _json_block(payload: Dict[str, Any]) -> str:
    return "<!-- GEO_DATA_START -->\n" + json.dumps(payload, ensure_ascii=False, indent=2) + "\n<!-- GEO_DATA_END -->\n"


def _read_json_block(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    content = path.read_text(encoding="utf-8")
    match = re.search(r"<!-- GEO_DATA_START -->\s*(\{.*?\})\s*<!-- GEO_DATA_END -->", content, re.S)
    if not match:
        return {}
    try:
        value = json.loads(match.group(1))
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def _write_document(path: Path, title: str, intro: str, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# {title}\n\n{intro}\n\n{_json_block(payload)}", encoding="utf-8")


def _company_payload(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    project = dict(snapshot.get("project") or {})
    company = dict(snapshot.get("company") or {})
    profile = (snapshot.get("company_profiles") or [{}])[0]
    return {
        "company_name": _text(company.get("company_name") or project.get("customer_name")),
        "brand_name": _text(project.get("brand_name") or company.get("brand_name")),
        "company_entity": _text(project.get("company_entity")),
        "product_or_service": _text(project.get("product_or_service")),
        "website": _text(project.get("website") or profile.get("website")),
        "contact_name": _text(project.get("contact_name") or profile.get("contact_name")),
        "contact_phone": _text(project.get("contact_phone") or profile.get("contact_phone")),
        "regions": _list(_json_value(project.get("regions_json"))),
        "core_keywords": [
            _text(item.get("keyword"))
            for item in snapshot.get("keywords", [])
            if _text(item.get("keyword"))
        ],
        "target_platforms": _list(_json_value(project.get("target_platforms_json"))),
        "banned_terms": _list(_json_value(profile.get("banned_terms_json"))),
        "notes": _text(project.get("notes") or company.get("notes") or profile.get("notes")),
    }


def _json_value(value: Any) -> Any:
    if isinstance(value, (list, dict)):
        return value
    text = _text(value)
    if not text:
        return []
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return _list(text)


def _facts_payload(snapshot: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    for item in snapshot.get("brand_facts", []):
        statement = _text(item.get("statement") or item.get("fact"))
        if not statement:
            continue
        rows.append(
            {
                "fact_id": _text(item.get("fact_id")),
                "fact_type": _text(item.get("fact_type")) or "核心卖点",
                "statement": statement,
                "source": _text(item.get("source")) or "公司资料",
                "status": _text(item.get("status")) or "启用",
                "priority": int(item.get("priority") or len(rows) + 1),
            }
        )
    return rows


def _competitors_payload(snapshot: Dict[str, Any]) -> List[Dict[str, Any]]:
    profile = (snapshot.get("company_profiles") or [{}])[0]
    return [
        {"name": name, "type": "正向竞品", "dimensions": [], "notes": ""}
        for name in _list(_json_value(profile.get("competitor_terms_json")))
    ]


def load_company_knowledge(*, db_path: str | Path, company_id: str, snapshot: Dict[str, Any]) -> Dict[str, Any]:
    folder = knowledge_dir(db_path, company_id)
    defaults: Dict[str, Any] = {
        "company": _company_payload(snapshot),
        "brand_facts": _facts_payload(snapshot),
        "optimization_directions": [],
        "competitors": _competitors_payload(snapshot),
    }
    documents: Dict[str, Any] = {}
    for key, filename in KNOWLEDGE_FILES.items():
        path = folder / filename
        payload = _read_json_block(path)
        documents[key] = payload.get("data", defaults[key]) if payload else defaults[key]
    return {
        "schema_version": 1,
        "company_id": company_id,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        **documents,
    }


def save_company_knowledge(*, db_path: str | Path, company_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    folder = knowledge_dir(db_path, company_id)
    payloads = {
        "company": data.get("company") or {},
        "brand_facts": data.get("brand_facts") or [],
        "optimization_directions": data.get("optimization_directions") or [],
        "competitors": data.get("competitors") or [],
    }
    titles = {
        "company": ("公司档案", "公司基础信息和业务上下文。"),
        "brand_facts": ("品牌事实", "可被引用的事实、证明材料和审核状态。"),
        "optimization_directions": ("优化方向", "GEO 优化对象、问题和目标指标。"),
        "competitors": ("竞品配置", "竞品、替代方案和对比维度。"),
    }
    for key, filename in KNOWLEDGE_FILES.items():
        title, intro = titles[key]
        _write_document(folder / filename, title, intro, {"schema_version": 1, "data": payloads[key]})
    return {
        "company_id": company_id,
        "folder": str(folder),
        "files": [filename for filename in KNOWLEDGE_FILES.values()],
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
