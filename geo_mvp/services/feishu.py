from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

try:
    import requests
except ImportError:  # pragma: no cover - optional at runtime for dry-run usage
    requests = None

from ..config import FeishuSettings
from ..feishu_schema import LIVE_SCHEMA_SNAPSHOT, TABLE_SCHEMAS, get_field_ref
from ..models import BootstrapBundle, DEFAULT_AI_PLATFORMS, IntakePayload
from .article_templates import build_template_library_rows


AUTH_URL = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
BITABLE_BASE_URL = "https://open.feishu.cn/open-apis/bitable/v1/apps"
BOOTSTRAP_TABLE_ORDER = ("intake", "project", "brand_fact", "keyword", "article_task", "detection_task")
WRITE_SCOPE_NOTE = (
    "当前写回只覆盖文本/数字/布尔为主的安全字段子集，"
    "单选、多选、日期、链接等高风险字段暂不默认写入。"
)


class FeishuBitableClient:
    def __init__(self, settings: FeishuSettings, timeout: int = 30) -> None:
        self.settings = settings
        self.timeout = timeout
        self._tenant_access_token: Optional[str] = None

    def _json_headers(self) -> Dict[str, str]:
        return {
            "Content-Type": "application/json; charset=utf-8",
            "Authorization": f"Bearer {self._get_tenant_access_token()}",
        }

    def _request(
        self,
        method: str,
        url: str,
        payload: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if requests is None:
            raise RuntimeError("当前 Python 环境未安装 requests，无法调用飞书 API。")
        body = None
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        response = requests.request(
            method=method,
            url=url,
            params=params,
            data=body,
            headers=self._json_headers(),
            timeout=self.timeout,
        )
        try:
            data = response.json()
        except ValueError:
            data = {"text": response.text}
        if response.status_code >= 400:
            raise RuntimeError(f"飞书接口 HTTP {response.status_code}: {data}")
        if data.get("code") not in (0, None):
            raise RuntimeError(f"飞书接口调用失败: {data}")
        return data

    def _get_tenant_access_token(self) -> str:
        if self._tenant_access_token:
            return self._tenant_access_token

        if requests is None:
            raise RuntimeError("当前 Python 环境未安装 requests，无法获取飞书 tenant_access_token。")

        payload = {
            "app_id": self.settings.app_id,
            "app_secret": self.settings.app_secret,
        }
        response = requests.post(
            AUTH_URL,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json; charset=utf-8"},
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json()
        if data.get("code") != 0:
            raise RuntimeError(f"获取飞书 tenant_access_token 失败: {data}")
        self._tenant_access_token = data["tenant_access_token"]
        return self._tenant_access_token

    def create_record(self, table_id: str, fields: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{BITABLE_BASE_URL}/{self.settings.base_token}/tables/{table_id}/records"
        return self._request("POST", url, payload={"fields": fields})

    def batch_create_records(self, table_id: str, records: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
        url = f"{BITABLE_BASE_URL}/{self.settings.base_token}/tables/{table_id}/records/batch_create"
        items = [{"fields": fields} for fields in records]
        return self._request("POST", url, payload={"records": items})

    def update_record(self, table_id: str, record_id: str, fields: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{BITABLE_BASE_URL}/{self.settings.base_token}/tables/{table_id}/records/{record_id}"
        return self._request("PUT", url, payload={"fields": fields})

    def get_record(self, table_id: str, record_id: str) -> Dict[str, Any]:
        url = f"{BITABLE_BASE_URL}/{self.settings.base_token}/tables/{table_id}/records/{record_id}"
        data = self._request("GET", url)
        payload = data.get("data", {})
        return payload.get("record") or payload.get("item") or {}

    def list_records(self, table_id: str, page_size: int = 100) -> List[Dict[str, Any]]:
        url = f"{BITABLE_BASE_URL}/{self.settings.base_token}/tables/{table_id}/records"
        items: List[Dict[str, Any]] = []
        page_token = ""

        while True:
            params: Dict[str, Any] = {"page_size": page_size}
            if page_token:
                params["page_token"] = page_token
            data = self._request("GET", url, params=params)
            payload = data.get("data", {})
            batch = payload.get("items") or payload.get("records") or []
            items.extend(batch)

            has_more = bool(payload.get("has_more"))
            page_token = str(payload.get("page_token") or payload.get("next_page_token") or "").strip()
            if not has_more or not page_token:
                break

        return items


def _compact_fields(fields: Dict[str, Any]) -> Dict[str, Any]:
    return {
        key: value
        for key, value in fields.items()
        if value not in ("", None, [], {})
    }


def _join_text(values: Iterable[str]) -> str:
    items = [str(value).strip() for value in values if str(value).strip()]
    return "、".join(items)


def _field_name(table_key: str, field_key: str, mode: str) -> str:
    return get_field_ref(table_key, field_key, mode=mode)


def _table_id(settings: FeishuSettings, table_key: str) -> str:
    return settings.table_ids[table_key]


def _safe_note(*parts: str) -> str:
    items = [part.strip() for part in parts if part and part.strip()]
    return " | ".join(items)


def _is_missing_field_error(error: Exception) -> bool:
    text = str(error)
    return "FieldNameNotFound" in text or "FieldIdNotFound" in text


def _is_datetime_field_error(error: Exception) -> bool:
    text = str(error)
    return "DatetimeFieldConvFail" in text or ("unix timestamp" in text and "Date" in text)


def _is_duplex_link_field_error(error: Exception) -> bool:
    return "Duplex Link field" in str(error)


def _extract_problem_field_name(error: Exception) -> str:
    text = str(error)
    patterns = (
        r"fields\.([^\.']+)\.fieldValue",
        r"fields\.([^\.']+)'",
    )
    for pattern in patterns:
        matched = re.search(pattern, text)
        if matched:
            return matched.group(1).strip()
    return ""


def _coerce_feishu_datetime(value: Any) -> Optional[int]:
    if value in (None, "") or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        integer = int(value)
        if abs(integer) >= 10**11:
            return integer
        if abs(integer) >= 10**9:
            return integer * 1000
        return None

    text = _extract_scalar_text(value)
    if not text:
        return None

    normalized = text.strip().replace("/", "-")
    candidates = [normalized]
    if normalized.endswith("Z"):
        candidates.append(f"{normalized[:-1]}+00:00")

    parsed: Optional[datetime] = None
    for candidate in candidates:
        try:
            parsed = datetime.fromisoformat(candidate)
            break
        except ValueError:
            continue

    if parsed is None:
        for fmt in (
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y-%m-%d",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M",
        ):
            try:
                parsed = datetime.strptime(normalized, fmt)
                break
            except ValueError:
                continue

    if parsed is None:
        return None
    return int(parsed.timestamp() * 1000)


def _relation_field_refs(table_key: str, mode: str) -> List[str]:
    refs: List[str] = []
    for field_key in TABLE_SCHEMAS[table_key]["fields"]:
        if not (field_key.endswith("_ref") or field_key.endswith("_refs")):
            continue
        refs.append(_field_name(table_key, field_key, mode))
    return refs


RELATION_TARGETS: Dict[str, Dict[str, tuple[str, str]]] = {
    "company_profile": {
        "company_ref": ("company", "company_id"),
    },
    "company_account": {
        "company_ref": ("company", "company_id"),
    },
    "channel_plan": {
        "project_ref": ("project", "project_id"),
        "keyword_ref": ("keyword", "keyword_id"),
    },
    "publish_overview": {
        "company_ref": ("company", "company_id"),
        "project_ref": ("project", "project_id"),
    },
    "data_overview": {
        "company_ref": ("company", "company_id"),
        "project_ref": ("project", "project_id"),
    },
    "project": {
        "company_record_ref": ("company", "company_id"),
    },
    "brand_fact": {
        "project_record_ref": ("project", "project_id"),
    },
    "keyword": {
        "project_record_ref": ("project", "project_id"),
    },
    "article_task": {
        "project_record_ref": ("project", "project_id"),
        "keyword_record_ref": ("keyword", "keyword_id"),
        "company_record_ref": ("company", "company_id"),
        "publish_overview_ref": ("publish_overview", "overview_id"),
    },
    "publish_task": {
        "project_record_ref": ("project", "project_id"),
        "article_task_record_ref": ("article_task", "article_task_id"),
        "publish_overview_ref": ("publish_overview", "overview_id"),
    },
    "detection_task": {
        "project_record_ref": ("project", "project_id"),
        "keyword_record_ref": ("keyword", "keyword_id"),
        "data_overview_ref": ("data_overview", "overview_id"),
    },
    "detection_result": {
        "project_record_ref": ("project", "project_id"),
        "detection_task_record_ref": ("detection_task", "detection_task_id"),
        "keyword_record_ref": ("keyword", "keyword_id"),
        "data_overview_ref": ("data_overview", "overview_id"),
    },
    "delivery": {
        "project_record_ref": ("project", "project_id"),
        "data_overview_ref": ("data_overview", "overview_id"),
    },
}


def _resolve_relation_fields(
    client: FeishuBitableClient,
    *,
    table_key: str,
    fields: Dict[str, Any],
    field_key_mode: str,
    page_size: int,
    relation_cache: Optional[Dict[tuple[str, str, str], Optional[str]]] = None,
) -> Dict[str, Any]:
    relation_targets = RELATION_TARGETS.get(table_key, {})
    if not relation_targets:
        return fields

    resolved = dict(fields)
    for field_key, (target_table_key, unique_field_key) in relation_targets.items():
        field_name = _field_name(table_key, field_key, field_key_mode)
        if field_name not in resolved:
            continue
        raw_value = resolved.get(field_name)
        if raw_value in (None, "", [], {}):
            resolved.pop(field_name, None)
            continue

        values = raw_value if isinstance(raw_value, list) else [raw_value]
        record_ids: List[str] = []
        for value in values:
            text = str(value or "").strip()
            if not text:
                continue
            if text.startswith("rec"):
                record_ids.append(text)
                continue
            cache_key = (target_table_key, unique_field_key, text)
            cached_record_id = None if relation_cache is None else relation_cache.get(cache_key)
            if cached_record_id is None:
                record = find_record_by_field_value(
                    client,
                    table_key=target_table_key,
                    field_key=unique_field_key,
                    expected_value=text,
                    page_size=page_size,
                )
                record_id = _extract_record_id(record) if record else ""
                if relation_cache is not None:
                    relation_cache[cache_key] = record_id or None
                cached_record_id = record_id or None
            if cached_record_id:
                record_ids.append(cached_record_id)

        if record_ids:
            resolved[field_name] = record_ids
        else:
            resolved.pop(field_name, None)
    return resolved


def _extract_scalar_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        parts = [_extract_scalar_text(item) for item in value]
        return "、".join([part for part in parts if part])
    if isinstance(value, dict):
        for key in ("text", "name", "label", "title", "url", "link", "value", "phone", "email"):
            if key in value:
                text = _extract_scalar_text(value.get(key))
                if text:
                    return text
        if "text_arr" in value and isinstance(value["text_arr"], list):
            parts = [_extract_scalar_text(item) for item in value["text_arr"]]
            return "、".join([part for part in parts if part])
        if "textArray" in value and isinstance(value["textArray"], list):
            parts = [_extract_scalar_text(item) for item in value["textArray"]]
            return "、".join([part for part in parts if part])
    return str(value).strip()


def _split_text_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        result: List[str] = []
        for item in value:
            if isinstance(item, (list, tuple)):
                result.extend(_split_text_list(list(item)))
                continue
            text = _extract_scalar_text(item)
            if not text:
                continue
            if any(separator in text for separator in ("\n", "、", "，", ",", "；", ";")):
                result.extend(_split_text_list(text))
            else:
                result.append(text)
        return [item for item in result if item]
    text = _extract_scalar_text(value)
    if not text:
        return []
    parts = re.split(r"[\n\r、，,；;]+", text)
    return [part.strip() for part in parts if part.strip()]


def _extract_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    text = _extract_scalar_text(value).lower()
    if text in {"true", "1", "yes", "y", "是", "已是", "已转项目"}:
        return True
    if text in {"false", "0", "no", "n", "否", "未转项目"}:
        return False
    return default


def _extract_float(value: Any, default: float) -> float:
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    text = _extract_scalar_text(value)
    if not text:
        return default
    matched = re.search(r"-?\d+(?:\.\d+)?", text)
    if not matched:
        return default
    return float(matched.group(0))


def _extract_int(value: Any, default: int) -> int:
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = _extract_scalar_text(value)
    if not text:
        return default
    matched = re.search(r"-?\d+", text)
    if not matched:
        return default
    return int(matched.group(0))


def _extract_url(value: Any) -> str:
    if isinstance(value, dict):
        for key in ("link", "url", "text"):
            if key in value:
                text = _extract_scalar_text(value[key])
                if text:
                    return text
    if isinstance(value, list):
        for item in value:
            url = _extract_url(item)
            if url:
                return url
    text = _extract_scalar_text(value)
    return text


def _resolve_field_value(fields: Dict[str, Any], table_key: str, field_key: str) -> Any:
    field_meta = TABLE_SCHEMAS[table_key]["fields"][field_key]
    for candidate in (field_meta["id"], field_meta["name"]):
        if candidate in fields:
            return fields[candidate]
    return None


def _extract_record_id(record: Dict[str, Any]) -> str:
    return str(record.get("record_id") or record.get("recordId") or record.get("id") or "").strip()


def _normalize_text_list(values: List[str]) -> List[str]:
    normalized: List[str] = []
    seen = set()
    for value in values:
        text = value.strip()
        if not text or text in seen:
            continue
        seen.add(text)
        normalized.append(text)
    return normalized


def _json_loads(value: Any, fallback: Any) -> Any:
    if value in (None, ""):
        return fallback
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return fallback


def intake_payload_from_feishu_record(record: Dict[str, Any]) -> IntakePayload:
    fields = record.get("fields", {})
    source_record_id = str(record.get("record_id") or record.get("recordId") or "").strip()
    intake_id = _extract_scalar_text(_resolve_field_value(fields, "intake", "intake_id")) or source_record_id
    target_platforms = _normalize_text_list(
        _split_text_list(_resolve_field_value(fields, "intake", "target_platforms"))
    )
    if not target_platforms:
        target_platforms = DEFAULT_AI_PLATFORMS.copy()

    notes = _extract_scalar_text(_resolve_field_value(fields, "intake", "notes"))
    import_status = _extract_scalar_text(_resolve_field_value(fields, "intake", "import_status"))
    if import_status:
        notes = _safe_note(notes, f"import_status={import_status}")

    return IntakePayload(
        intake_id=intake_id,
        source_record_id=source_record_id,
        customer_name=_extract_scalar_text(_resolve_field_value(fields, "intake", "customer_name")),
        project_name=_extract_scalar_text(_resolve_field_value(fields, "intake", "project_name")),
        brand_name=_extract_scalar_text(_resolve_field_value(fields, "intake", "brand_name")),
        product_or_service=_extract_scalar_text(_resolve_field_value(fields, "intake", "product_or_service")),
        company_entity=_extract_scalar_text(_resolve_field_value(fields, "intake", "company_entity")),
        website=_extract_url(_resolve_field_value(fields, "intake", "website")),
        contact_name=_extract_scalar_text(_resolve_field_value(fields, "intake", "contact_name")),
        contact_phone=_extract_scalar_text(_resolve_field_value(fields, "intake", "contact_phone")),
        regions=_normalize_text_list(_split_text_list(_resolve_field_value(fields, "intake", "regions"))),
        core_keywords=_normalize_text_list(
            _split_text_list(_resolve_field_value(fields, "intake", "core_keywords"))
        ),
        banned_terms=_normalize_text_list(
            _split_text_list(_resolve_field_value(fields, "intake", "banned_terms"))
        ),
        competitor_terms=_normalize_text_list(
            _split_text_list(_resolve_field_value(fields, "intake", "competitor_terms"))
        ),
        target_platforms=target_platforms,
        delivery_cycle_days=_extract_int(_resolve_field_value(fields, "intake", "delivery_cycle"), 30),
        exposure_threshold=_extract_float(_resolve_field_value(fields, "intake", "exposure_threshold"), 0.6),
        mention_threshold=0.5,
        notes=notes,
        brand_facts=[],
    )


def summarize_intake_records(records: List[Dict[str, Any]], pending_only: bool = False) -> List[Dict[str, Any]]:
    summaries: List[Dict[str, Any]] = []
    for record in records:
        fields = record.get("fields", {})
        is_converted = _extract_bool(_resolve_field_value(fields, "intake", "is_converted"), default=False)
        if pending_only and is_converted:
            continue

        summaries.append(
            {
                "record_id": str(record.get("record_id") or record.get("recordId") or "").strip(),
                "source_record_id": _extract_record_id(record),
                "intake_id": _extract_scalar_text(_resolve_field_value(fields, "intake", "intake_id")),
                "customer_name": _extract_scalar_text(_resolve_field_value(fields, "intake", "customer_name")),
                "project_name": _extract_scalar_text(_resolve_field_value(fields, "intake", "project_name")),
                "brand_name": _extract_scalar_text(_resolve_field_value(fields, "intake", "brand_name")),
                "is_converted": is_converted,
                "import_status": _extract_scalar_text(_resolve_field_value(fields, "intake", "import_status")),
            }
        )
    return summaries


def mark_intake_record_converted(
    client: FeishuBitableClient,
    intake_payload: IntakePayload,
    project_id: str,
) -> Dict[str, Any]:
    if not intake_payload.source_record_id:
        raise RuntimeError("缺少 source_record_id，无法回写客户导入总表的已转项目标记。")

    mode = client.settings.field_key_mode or "id"
    fields = _compact_fields(
        {
            _field_name("intake", "is_converted", mode): True,
            _field_name("intake", "notes", mode): _safe_note(
                intake_payload.notes,
                f"converted_project_id={project_id}",
            ),
        }
    )
    return client.update_record(
        table_id=_table_id(client.settings, "intake"),
        record_id=intake_payload.source_record_id,
        fields=fields,
    )


def find_record_by_field_value(
    client: FeishuBitableClient,
    *,
    table_key: str,
    field_key: str,
    expected_value: str,
    page_size: int = 500,
) -> Optional[Dict[str, Any]]:
    table_id = _table_id(client.settings, table_key)
    records = client.list_records(table_id, page_size=page_size)
    expected = str(expected_value).strip()
    if not expected:
        return None

    field_candidates = [
        _field_name(table_key, field_key, "id"),
        _field_name(table_key, field_key, "name"),
    ]

    for record in records:
        fields = record.get("fields", {})
        for candidate in field_candidates:
            if str(fields.get(candidate, "")).strip() == expected:
                return record

    return None


def _build_record_lookup_index(
    client: FeishuBitableClient,
    *,
    table_key: str,
    field_key: str,
    page_size: int,
) -> Dict[str, Dict[str, Any]]:
    table_id = _table_id(client.settings, table_key)
    records = client.list_records(table_id, page_size=page_size)
    field_candidates = [
        _field_name(table_key, field_key, "id"),
        _field_name(table_key, field_key, "name"),
    ]
    index: Dict[str, Dict[str, Any]] = {}
    for record in records:
        fields = record.get("fields", {})
        for candidate in field_candidates:
            value = str(fields.get(candidate, "")).strip()
            if value and value not in index:
                index[value] = record
    return index


def build_article_task_fields(draft_row: Dict[str, Any], field_key_mode: str) -> Dict[str, Any]:
    review = draft_row.get("review") or _json_loads(draft_row.get("review_json"), {})
    draft = draft_row.get("draft") or {
        "title": draft_row.get("title", ""),
        "summary": draft_row.get("summary", ""),
        "body_markdown": draft_row.get("body_markdown", ""),
    }
    article_task_id = str(draft_row.get("article_task_id", "")).strip()
    final_title = str(review.get("final_title") or draft.get("title") or "").strip()
    final_summary = str(review.get("final_summary") or draft.get("summary") or "").strip()
    final_body = str(review.get("final_body_markdown") or draft.get("body_markdown") or "").strip()
    review_score = review.get("score")
    local_score = review.get("local_score")
    llm_score = review.get("llm_score")
    review_issues = review.get("issues", [])
    advisory_issues = review.get("advisory_issues", [])
    rewrite_advice = review.get("rewrite_advice", [])
    channels = draft_row.get("channels", [])
    channel_count = len(channels) if channels else int(draft_row.get("actual_channel_count") or 0)
    generation_round = max(1, int(draft_row.get("generation_round") or len(draft_row.get("rewrite_attempts", [])) + 1))

    review_note_parts = [
        f"writer_model={draft_row.get('writer_model') or draft_row.get('generation_model', '')}",
        f"review_model={draft_row.get('review_model', '')}",
        f"review_score={review_score}",
        f"local_score={local_score}",
        f"llm_score={llm_score}",
        f"pass={review.get('pass', False)}",
        f"issues={_join_text(review_issues)}" if review_issues else "",
        f"advisory_issues={_join_text(advisory_issues)}" if advisory_issues else "",
        f"rewrite_advice={_join_text(rewrite_advice)}" if rewrite_advice else "",
    ]

    return _compact_fields(
        {
            _field_name("article_task", "article_task_id", field_key_mode): article_task_id,
            _field_name("article_task", "project_ref", field_key_mode): draft_row.get("project_id", ""),
            _field_name("article_task", "keyword_ref", field_key_mode): draft_row.get("keyword_id", ""),
            _field_name("article_task", "project_record_ref", field_key_mode): draft_row.get("project_id", ""),
            _field_name("article_task", "keyword_record_ref", field_key_mode): draft_row.get("keyword_id", ""),
            _field_name("article_task", "company_record_ref", field_key_mode): draft_row.get("company_id", ""),
            _field_name("article_task", "publish_overview_ref", field_key_mode): draft_row.get("publish_overview_key") or draft_row.get("overview_id") or f"publish-overview-{draft_row.get('project_id', '')}",
            _field_name("article_task", "title", field_key_mode): final_title,
            _field_name("article_task", "summary", field_key_mode): final_summary,
            _field_name("article_task", "body", field_key_mode): final_body,
            _field_name("article_task", "planned_channel_count", field_key_mode): draft_row.get("planned_channel_count", channel_count),
            _field_name("article_task", "generation_model", field_key_mode): draft_row.get("writer_model") or draft_row.get("generation_model", ""),
            _field_name("article_task", "generation_round", field_key_mode): generation_round,
            _field_name("article_task", "actual_channel_count", field_key_mode): channel_count,
            _field_name("article_task", "review_notes", field_key_mode): _safe_note(*review_note_parts),
            _field_name("article_task", "status", field_key_mode): draft_row.get("status", "待发布"),
            _field_name("article_task", "notes", field_key_mode): _safe_note(
                str(draft_row.get("keyword", "")).strip(),
                f"template_hint={draft_row.get('template_hint', draft_row.get('review_profile', {}).get('template_hint', ''))}",
                f"seed_article_task_id={draft_row.get('seed_article_task_id', '')}",
                f"variant_index={draft_row.get('variant_index', '')}",
                f"writer_mode={draft_row.get('writer_mode', '')}",
                _join_text([item.get("channel_name", "") for item in channels if item.get("channel_name")]),
                f"used_fallback={draft_row.get('used_fallback', False)}",
                f"rewrite_attempts={len(draft_row.get('rewrite_attempts', []))}",
                str(draft_row.get("notes", "")).strip(),
            ),
        }
    )


def sync_campaign_drafts_to_feishu(
    client: FeishuBitableClient,
    campaign_package: Dict[str, Any],
    *,
    dry_run: bool = False,
    page_size: int = 500,
) -> Dict[str, Any]:
    drafts = campaign_package.get("drafts", [])
    output = _upsert_rows_by_unique_field(
        client,
        table_key="article_task",
        unique_field_key="article_task_id",
        rows=drafts,
        build_fields=build_article_task_fields,
        dry_run=dry_run,
        page_size=page_size,
    )
    output["draft_count"] = len(drafts)
    return output


def build_publish_task_fields(publish_row: Dict[str, Any], field_key_mode: str) -> Dict[str, Any]:
    return _compact_fields(
        {
            _field_name("publish_task", "publish_task_id", field_key_mode): publish_row.get("publish_task_id", ""),
            _field_name("publish_task", "project_ref", field_key_mode): publish_row.get("project_id", ""),
            _field_name("publish_task", "article_task_ref", field_key_mode): publish_row.get("article_task_id", ""),
            _field_name("publish_task", "keyword_ref", field_key_mode): publish_row.get("keyword_id", ""),
            _field_name("publish_task", "project_record_ref", field_key_mode): publish_row.get("project_id", ""),
            _field_name("publish_task", "article_task_record_ref", field_key_mode): publish_row.get("article_task_id", ""),
            _field_name("publish_task", "publish_overview_ref", field_key_mode): publish_row.get("publish_overview_key") or publish_row.get("overview_id") or f"publish-overview-{publish_row.get('project_id', '')}",
            _field_name("publish_task", "vendor_name", field_key_mode): publish_row.get("vendor_name", ""),
            _field_name("publish_task", "external_order_id", field_key_mode): publish_row.get("external_order_id", ""),
            _field_name("publish_task", "status", field_key_mode): publish_row.get("status", ""),
            _field_name("publish_task", "publish_url", field_key_mode): publish_row.get("publish_url", ""),
            _field_name("publish_task", "cost", field_key_mode): publish_row.get("estimated_cost", publish_row.get("cost", 0)),
            _field_name("publish_task", "indexed", field_key_mode): bool(publish_row.get("indexed", False)),
            _field_name("publish_task", "is_republish", field_key_mode): bool(publish_row.get("is_republish", False)),
            _field_name("publish_task", "failure_reason", field_key_mode): publish_row.get("failure_reason", "") or _join_text(publish_row.get("issues", [])),
            _field_name("publish_task", "notes", field_key_mode): _safe_note(
                f"project_id={publish_row.get('project_id', '')}",
                f"article_task_id={publish_row.get('article_task_id', '')}",
                f"keyword={publish_row.get('keyword', '')}",
                f"channel_name={publish_row.get('channel_name', '')}",
                f"platform_key={publish_row.get('platform_key', '')}",
                f"channel_type={publish_row.get('channel_type', '')}",
                f"price_known={publish_row.get('price_known', False)}",
                f"status={publish_row.get('status', '')}",
                str(publish_row.get("notes", "")).strip(),
            ),
        }
    )


def build_detection_task_fields(detection_row: Dict[str, Any], field_key_mode: str) -> Dict[str, Any]:
    return _compact_fields(
        {
            _field_name("detection_task", "detection_task_id", field_key_mode): detection_row.get("detection_task_id", ""),
            _field_name("detection_task", "project_ref", field_key_mode): detection_row.get("project_id", ""),
            _field_name("detection_task", "keyword_ref", field_key_mode): detection_row.get("keyword_id", ""),
            _field_name("detection_task", "project_record_ref", field_key_mode): detection_row.get("project_id", ""),
            _field_name("detection_task", "keyword_record_ref", field_key_mode): detection_row.get("keyword_id", ""),
            _field_name("detection_task", "data_overview_ref", field_key_mode): detection_row.get("data_overview_key") or detection_row.get("overview_id") or f"data-overview-{detection_row.get('project_id', '')}",
            _field_name("detection_task", "platform", field_key_mode): detection_row.get("platform", ""),
            _field_name("detection_task", "query", field_key_mode): detection_row.get("query", detection_row.get("keyword", "")),
            _field_name("detection_task", "batch", field_key_mode): detection_row.get("batch", ""),
            _field_name("detection_task", "detection_count", field_key_mode): detection_row.get("detection_count", 0),
            _field_name("detection_task", "status", field_key_mode): detection_row.get("status", ""),
            _field_name("detection_task", "notes", field_key_mode): _safe_note(
                f"project_id={detection_row.get('project_id', '')}",
                f"keyword_id={detection_row.get('keyword_id', '')}",
                f"keyword={detection_row.get('keyword', '')}",
                f"checkpoint={detection_row.get('checkpoint', '')}",
                f"offset_days={detection_row.get('offset_days', '')}",
                f"status={detection_row.get('status', '')}",
                str(detection_row.get("notes", "")).strip(),
            ),
        }
    )


def build_delivery_fields(delivery_row: Dict[str, Any], field_key_mode: str) -> Dict[str, Any]:
    return _compact_fields(
        {
            _field_name("delivery", "delivery_id", field_key_mode): delivery_row.get("delivery_id", ""),
            _field_name("delivery", "project_ref", field_key_mode): delivery_row.get("project_id", ""),
            _field_name("delivery", "project_record_ref", field_key_mode): delivery_row.get("project_id", ""),
            _field_name("delivery", "data_overview_ref", field_key_mode): delivery_row.get("data_overview_key") or delivery_row.get("overview_id") or f"data-overview-{delivery_row.get('project_id', '')}",
            _field_name("delivery", "cycle", field_key_mode): delivery_row.get("cycle", ""),
            _field_name("delivery", "total_keywords", field_key_mode): delivery_row.get("total_keywords", 0),
            _field_name("delivery", "met_keywords", field_key_mode): delivery_row.get("met_keywords", 0),
            _field_name("delivery", "publish_count", field_key_mode): delivery_row.get("publish_count", 0),
            _field_name("delivery", "indexed_count", field_key_mode): delivery_row.get("indexed_count", 0),
            _field_name("delivery", "average_exposure", field_key_mode): delivery_row.get("average_exposure", 0),
            _field_name("delivery", "average_mention", field_key_mode): delivery_row.get("average_mention", 0),
            _field_name("delivery", "target_met", field_key_mode): bool(delivery_row.get("target_met", False)),
            _field_name("delivery", "status", field_key_mode): delivery_row.get("status", ""),
            _field_name("delivery", "next_action", field_key_mode): delivery_row.get("next_action", ""),
            _field_name("delivery", "notes", field_key_mode): _safe_note(
                f"project_id={delivery_row.get('project_id', '')}",
                f"status={delivery_row.get('status', '')}",
                str(delivery_row.get("notes", "")).strip(),
            ),
        }
    )


def build_project_fields(project_row: Dict[str, Any], field_key_mode: str) -> Dict[str, Any]:
    return _compact_fields(
        {
            _field_name("project", "project_id", field_key_mode): project_row.get("project_id", ""),
            _field_name("project", "project_name", field_key_mode): project_row.get("project_name", ""),
            _field_name("project", "customer_name", field_key_mode): project_row.get("customer_name", ""),
            _field_name("project", "brand_name", field_key_mode): project_row.get("brand_name", ""),
            _field_name("project", "product_or_service", field_key_mode): project_row.get("product_or_service", ""),
            _field_name("project", "company_entity", field_key_mode): project_row.get("company_entity", ""),
            _field_name("project", "regions", field_key_mode): _join_text(project_row.get("regions_json", [])),
            _field_name("project", "target_platforms", field_key_mode): _join_text(project_row.get("target_platforms_json", [])),
            _field_name("project", "package_cycle", field_key_mode): f"{project_row.get('delivery_cycle_days', 30)}天",
            _field_name("project", "exposure_threshold", field_key_mode): project_row.get("exposure_threshold", 0.6),
            _field_name("project", "mention_threshold", field_key_mode): project_row.get("mention_threshold", 0.5),
            _field_name("project", "status", field_key_mode): project_row.get("status", ""),
            _field_name("project", "stage", field_key_mode): project_row.get("current_stage", ""),
            _field_name("project", "intake_ref", field_key_mode): project_row.get("intake_id", ""),
            _field_name("project", "company_record_ref", field_key_mode): project_row.get("company_id", ""),
            _field_name("project", "notes", field_key_mode): _safe_note(
                f"company_id={project_row.get('company_id', '')}",
                f"source_record_id={project_row.get('source_record_id', '')}",
                str(project_row.get("notes", "")).strip(),
            ),
        }
    )


def build_brand_fact_snapshot_fields(fact_row: Dict[str, Any], field_key_mode: str) -> Dict[str, Any]:
    return _compact_fields(
        {
            _field_name("brand_fact", "fact_id", field_key_mode): fact_row.get("fact_id", ""),
            _field_name("brand_fact", "project_ref", field_key_mode): fact_row.get("project_id", ""),
            _field_name("brand_fact", "project_record_ref", field_key_mode): fact_row.get("project_id", ""),
            _field_name("brand_fact", "statement", field_key_mode): fact_row.get("statement", ""),
            _field_name("brand_fact", "evidence_source", field_key_mode): fact_row.get("source", ""),
            _field_name("brand_fact", "public_allowed", field_key_mode): True,
            _field_name("brand_fact", "notes", field_key_mode): _safe_note(
                f"fact_type={fact_row.get('fact_type', '')}",
                f"priority={fact_row.get('priority', '')}",
                f"status={fact_row.get('status', '')}",
            ),
        }
    )


def build_keyword_snapshot_fields(keyword_row: Dict[str, Any], field_key_mode: str) -> Dict[str, Any]:
    return _compact_fields(
        {
            _field_name("keyword", "keyword_id", field_key_mode): keyword_row.get("keyword_id", ""),
            _field_name("keyword", "project_ref", field_key_mode): keyword_row.get("project_id", ""),
            _field_name("keyword", "project_record_ref", field_key_mode): keyword_row.get("project_id", ""),
            _field_name("keyword", "keyword", field_key_mode): keyword_row.get("keyword", ""),
            _field_name("keyword", "combined_keyword", field_key_mode): keyword_row.get("keyword", ""),
            _field_name("keyword", "region", field_key_mode): keyword_row.get("region", ""),
            _field_name("keyword", "target_channel_count", field_key_mode): keyword_row.get("target_channel_count", 0),
            _field_name("keyword", "target_met", field_key_mode): bool(keyword_row.get("target_met", False)),
            _field_name("keyword", "status", field_key_mode): keyword_row.get("status", ""),
            _field_name("keyword", "exposure_rate", field_key_mode): keyword_row.get("exposure_rate", 0),
            _field_name("keyword", "mention_rate", field_key_mode): keyword_row.get("mention_rate", 0),
            _field_name("keyword", "action", field_key_mode): keyword_row.get("action", ""),
            _field_name("keyword", "notes", field_key_mode): _safe_note(
                f"keyword_type={keyword_row.get('keyword_type', '')}",
                f"search_intent={keyword_row.get('search_intent', '')}",
                f"priority={keyword_row.get('priority', '')}",
                f"target_platforms={_join_text(keyword_row.get('target_platforms_json', []))}",
                str(keyword_row.get("notes", "")).strip(),
            ),
        }
    )


def build_template_library_fields(template_row: Dict[str, Any], field_key_mode: str) -> Dict[str, Any]:
    return _compact_fields(
        {
            _field_name("template_library", "template_id", field_key_mode): template_row.get("template_id", ""),
            _field_name("template_library", "template_name", field_key_mode): template_row.get("template_name", ""),
            _field_name("template_library", "title_template", field_key_mode): template_row.get("title_template", ""),
            _field_name("template_library", "body_template", field_key_mode): template_row.get("body_template", ""),
            _field_name("template_library", "ending_template", field_key_mode): template_row.get("ending_template", ""),
            _field_name("template_library", "tone", field_key_mode): template_row.get("tone", ""),
            _field_name("template_library", "keyword_type", field_key_mode): template_row.get("keyword_type", ""),
            _field_name("template_library", "enabled", field_key_mode): bool(template_row.get("enabled", True)),
            _field_name("template_library", "notes", field_key_mode): template_row.get("notes", ""),
        }
    )


def build_company_fields(company_row: Dict[str, Any], field_key_mode: str) -> Dict[str, Any]:
    return _compact_fields(
        {
            _field_name("company", "company_name", field_key_mode): company_row.get("company_name", ""),
            _field_name("company", "company_id", field_key_mode): company_row.get("company_id", ""),
            _field_name("company", "brand_name", field_key_mode): company_row.get("brand_name", ""),
            _field_name("company", "package_type", field_key_mode): company_row.get("package_type", ""),
            _field_name("company", "status", field_key_mode): company_row.get("status", ""),
            _field_name("company", "expire_at", field_key_mode): company_row.get("expire_at", ""),
            _field_name("company", "overall_visibility", field_key_mode): company_row.get("overall_visibility", 0),
            _field_name("company", "doubao_visibility", field_key_mode): company_row.get("doubao_visibility", 0),
            _field_name("company", "qianwen_visibility", field_key_mode): company_row.get("qianwen_visibility", 0),
            _field_name("company", "deepseek_visibility", field_key_mode): company_row.get("deepseek_visibility", 0),
            _field_name("company", "yuanbao_visibility", field_key_mode): company_row.get("yuanbao_visibility", 0),
            _field_name("company", "baidu_visibility", field_key_mode): company_row.get("baidu_visibility", 0),
            _field_name("company", "latest_task_name", field_key_mode): company_row.get("latest_task_name", ""),
            _field_name("company", "latest_task_at", field_key_mode): company_row.get("latest_task_at", ""),
            _field_name("company", "latest_detection_at", field_key_mode): company_row.get("latest_detection_at", ""),
            _field_name("company", "latest_detection_batch", field_key_mode): company_row.get("latest_detection_batch", ""),
            _field_name("company", "latest_article_publish_at", field_key_mode): company_row.get("latest_article_publish_at", ""),
            _field_name("company", "notes", field_key_mode): company_row.get("notes", ""),
        }
    )


def build_company_profile_fields(profile_row: Dict[str, Any], field_key_mode: str) -> Dict[str, Any]:
    return _compact_fields(
        {
            _field_name("company_profile", "profile_name", field_key_mode): profile_row.get("profile_name", ""),
            _field_name("company_profile", "company_ref", field_key_mode): profile_row.get("company_id", ""),
            _field_name("company_profile", "website", field_key_mode): profile_row.get("website", ""),
            _field_name("company_profile", "contact_name", field_key_mode): profile_row.get("contact_name", ""),
            _field_name("company_profile", "contact_phone", field_key_mode): profile_row.get("contact_phone", ""),
            _field_name("company_profile", "profile_body", field_key_mode): profile_row.get("profile_body", ""),
            _field_name("company_profile", "keyword_prefixes", field_key_mode): _join_text(profile_row.get("keyword_prefixes_json", [])),
            _field_name("company_profile", "keyword_suffixes", field_key_mode): _join_text(profile_row.get("keyword_suffixes_json", [])),
            _field_name("company_profile", "banned_terms", field_key_mode): _join_text(profile_row.get("banned_terms_json", [])),
            _field_name("company_profile", "competitor_terms", field_key_mode): _join_text(profile_row.get("competitor_terms_json", [])),
        }
    )


def build_company_account_fields(account_row: Dict[str, Any], field_key_mode: str) -> Dict[str, Any]:
    return _compact_fields(
        {
            _field_name("company_account", "account_key", field_key_mode): account_row.get("account_key", ""),
            _field_name("company_account", "company_ref", field_key_mode): account_row.get("company_id", ""),
            _field_name("company_account", "platform_name", field_key_mode): account_row.get("platform_name", ""),
            _field_name("company_account", "account_name", field_key_mode): account_row.get("account_name", ""),
            _field_name("company_account", "account_type", field_key_mode): account_row.get("account_type", ""),
            _field_name("company_account", "status", field_key_mode): account_row.get("status", ""),
            _field_name("company_account", "notes", field_key_mode): account_row.get("notes", ""),
        }
    )


def build_channel_plan_fields(channel_row: Dict[str, Any], field_key_mode: str) -> Dict[str, Any]:
    return _compact_fields(
        {
            _field_name("channel_plan", "plan_name", field_key_mode): channel_row.get("plan_name", ""),
            _field_name("channel_plan", "project_ref", field_key_mode): channel_row.get("project_id", ""),
            _field_name("channel_plan", "keyword_ref", field_key_mode): channel_row.get("keyword_id", ""),
            _field_name("channel_plan", "channel_name", field_key_mode): channel_row.get("channel_name", ""),
            _field_name("channel_plan", "platform", field_key_mode): channel_row.get("platform", ""),
            _field_name("channel_plan", "vendor_name", field_key_mode): channel_row.get("vendor_name", ""),
            _field_name("channel_plan", "account_name", field_key_mode): channel_row.get("account_name", ""),
            _field_name("channel_plan", "price", field_key_mode): channel_row.get("price", 0),
            _field_name("channel_plan", "selected", field_key_mode): bool(channel_row.get("selected", False)),
            _field_name("channel_plan", "status", field_key_mode): channel_row.get("status", ""),
        }
    )


def build_detection_result_fields(result_row: Dict[str, Any], field_key_mode: str) -> Dict[str, Any]:
    return _compact_fields(
        {
            _field_name("detection_result", "detection_result_id", field_key_mode): result_row.get("detection_result_id", ""),
            _field_name("detection_result", "project_ref", field_key_mode): result_row.get("project_id", ""),
            _field_name("detection_result", "detection_task_ref", field_key_mode): result_row.get("detection_task_id", ""),
            _field_name("detection_result", "keyword_ref", field_key_mode): result_row.get("keyword_id", ""),
            _field_name("detection_result", "project_record_ref", field_key_mode): result_row.get("project_id", ""),
            _field_name("detection_result", "detection_task_record_ref", field_key_mode): result_row.get("detection_task_id", ""),
            _field_name("detection_result", "keyword_record_ref", field_key_mode): result_row.get("keyword_id", ""),
            _field_name("detection_result", "data_overview_ref", field_key_mode): result_row.get("data_overview_key") or result_row.get("overview_id") or f"data-overview-{result_row.get('project_id', '')}",
            _field_name("detection_result", "platform", field_key_mode): result_row.get("platform", ""),
            _field_name("detection_result", "query", field_key_mode): result_row.get("query", ""),
            _field_name("detection_result", "response_summary", field_key_mode): result_row.get("response_summary", ""),
            _field_name("detection_result", "source_quote", field_key_mode): result_row.get("source_quote", ""),
            _field_name("detection_result", "source_url", field_key_mode): result_row.get("source_url", ""),
            _field_name("detection_result", "is_valid", field_key_mode): bool(result_row.get("is_valid", False)),
            _field_name("detection_result", "is_brand_mentioned", field_key_mode): bool(result_row.get("is_brand_mentioned", False)),
            _field_name("detection_result", "is_brand_recommended", field_key_mode): bool(result_row.get("is_brand_recommended", False)),
            _field_name("detection_result", "ranking_position", field_key_mode): result_row.get("ranking_position", 0),
            _field_name("detection_result", "exposure_score", field_key_mode): result_row.get("exposure_score", 0),
            _field_name("detection_result", "mention_score", field_key_mode): result_row.get("mention_score", 0),
            _field_name("detection_result", "overall_score", field_key_mode): result_row.get("overall_score", 0),
            _field_name("detection_result", "judgement", field_key_mode): result_row.get("judgement", ""),
            _field_name("detection_result", "action", field_key_mode): result_row.get("action", ""),
            _field_name("detection_result", "notes", field_key_mode): result_row.get("notes", ""),
        }
    )


def build_publish_overview_fields(overview_row: Dict[str, Any], field_key_mode: str) -> Dict[str, Any]:
    return _compact_fields(
        {
            _field_name("publish_overview", "publish_overview_key", field_key_mode): overview_row.get("publish_overview_key", ""),
            _field_name("publish_overview", "overview_id", field_key_mode): overview_row.get("overview_id", ""),
            _field_name("publish_overview", "company_ref", field_key_mode): overview_row.get("company_id", ""),
            _field_name("publish_overview", "project_ref", field_key_mode): overview_row.get("project_id", ""),
            _field_name("publish_overview", "package_type", field_key_mode): overview_row.get("package_type", ""),
            _field_name("publish_overview", "publish_status", field_key_mode): overview_row.get("publish_status", ""),
            _field_name("publish_overview", "article_total", field_key_mode): overview_row.get("article_total", 0),
            _field_name("publish_overview", "pending_publish_count", field_key_mode): overview_row.get("pending_publish_count", 0),
            _field_name("publish_overview", "published_count", field_key_mode): overview_row.get("published_count", 0),
            _field_name("publish_overview", "publish_failed_count", field_key_mode): overview_row.get("publish_failed_count", 0),
            _field_name("publish_overview", "latest_generated_at", field_key_mode): overview_row.get("latest_generated_at", ""),
            _field_name("publish_overview", "latest_published_at", field_key_mode): overview_row.get("latest_published_at", ""),
            _field_name("publish_overview", "latest_task_name", field_key_mode): overview_row.get("latest_task_name", ""),
            _field_name("publish_overview", "notes", field_key_mode): overview_row.get("notes", ""),
        }
    )


def build_data_overview_fields(overview_row: Dict[str, Any], field_key_mode: str) -> Dict[str, Any]:
    return _compact_fields(
        {
            _field_name("data_overview", "data_overview_key", field_key_mode): overview_row.get("data_overview_key", ""),
            _field_name("data_overview", "overview_id", field_key_mode): overview_row.get("overview_id", ""),
            _field_name("data_overview", "company_ref", field_key_mode): overview_row.get("company_id", ""),
            _field_name("data_overview", "project_ref", field_key_mode): overview_row.get("project_id", ""),
            _field_name("data_overview", "overall_visibility", field_key_mode): overview_row.get("overall_visibility", 0),
            _field_name("data_overview", "doubao_visibility", field_key_mode): overview_row.get("doubao_visibility", 0),
            _field_name("data_overview", "qianwen_visibility", field_key_mode): overview_row.get("qianwen_visibility", 0),
            _field_name("data_overview", "deepseek_visibility", field_key_mode): overview_row.get("deepseek_visibility", 0),
            _field_name("data_overview", "yuanbao_visibility", field_key_mode): overview_row.get("yuanbao_visibility", 0),
            _field_name("data_overview", "baidu_visibility", field_key_mode): overview_row.get("baidu_visibility", 0),
            _field_name("data_overview", "met_keyword_count", field_key_mode): overview_row.get("met_keyword_count", 0),
            _field_name("data_overview", "total_keyword_count", field_key_mode): overview_row.get("total_keyword_count", 0),
            _field_name("data_overview", "latest_detection_at", field_key_mode): overview_row.get("latest_detection_at", ""),
            _field_name("data_overview", "latest_detection_batch", field_key_mode): overview_row.get("latest_detection_batch", ""),
            _field_name("data_overview", "delivery_status", field_key_mode): overview_row.get("delivery_status", ""),
            _field_name("data_overview", "next_action", field_key_mode): overview_row.get("next_action", ""),
            _field_name("data_overview", "notes", field_key_mode): overview_row.get("notes", ""),
        }
    )


def _upsert_rows_by_unique_field(
    client: FeishuBitableClient,
    *,
    table_key: str,
    unique_field_key: str,
    rows: List[Dict[str, Any]],
    build_fields,
    dry_run: bool,
    page_size: int,
    relation_cache: Optional[Dict[tuple[str, str, str], Optional[str]]] = None,
    lookup_cache: Optional[Dict[tuple[str, str], Dict[str, Dict[str, Any]]]] = None,
) -> Dict[str, Any]:
    field_key_mode = client.settings.field_key_mode or "id"
    result_rows: List[Dict[str, Any]] = []
    record_index: Dict[str, Dict[str, Any]] = {}

    if not dry_run:
        cache_key = (table_key, unique_field_key)
        if lookup_cache is not None and cache_key in lookup_cache:
            record_index = lookup_cache[cache_key]
        else:
            record_index = _build_record_lookup_index(
                client,
                table_key=table_key,
                field_key=unique_field_key,
                page_size=page_size,
            )
            if lookup_cache is not None:
                lookup_cache[cache_key] = record_index

    for row_data in rows:
        unique_value = str(row_data.get(unique_field_key, "")).strip()
        if not unique_value:
            result_rows.append(
                {
                    "unique_field": unique_field_key,
                    "unique_value": unique_value,
                    "status": "skipped_missing_unique_value",
                }
            )
            continue

        active_field_key_mode = field_key_mode
        fields = build_fields(row_data, active_field_key_mode)
        lookup_error = None
        dropped_fields: List[str] = []
        if dry_run:
            record = None
        else:
            record = record_index.get(unique_value)

        action = "update" if record else "create"
        result_row = {
            "unique_field": unique_field_key,
            "unique_value": unique_value,
            "action": action,
            "status": (
                f"dry_run_{action}"
                if dry_run and lookup_error is None
                else "dry_run_lookup_skipped"
                if dry_run and lookup_error
                else f"{action}d"
            ),
            "fields": fields,
        }

        if record:
            result_row["record_id"] = _extract_record_id(record)
        if lookup_error:
            result_row["lookup_error"] = lookup_error

        if not dry_run:
            protected_fields = {
                _field_name(table_key, unique_field_key, "id"),
                _field_name(table_key, unique_field_key, "name"),
                str(TABLE_SCHEMAS[table_key]["primary_field"]["id"]),
                str(TABLE_SCHEMAS[table_key]["primary_field"]["name"]),
            }
            while True:
                fields = _resolve_relation_fields(
                    client,
                    table_key=table_key,
                    fields=fields,
                    field_key_mode=active_field_key_mode,
                    page_size=page_size,
                    relation_cache=relation_cache,
                )
                result_row["fields"] = fields
                try:
                    if record:
                        result_row["api_result"] = client.update_record(
                            table_id=_table_id(client.settings, table_key),
                            record_id=_extract_record_id(record),
                            fields=fields,
                        )
                    else:
                        result_row["api_result"] = client.create_record(
                            table_id=_table_id(client.settings, table_key),
                            fields=fields,
                        )
                        created_record = (result_row.get("api_result", {}).get("data", {}) or {}).get("record") or {}
                        created_record_id = _extract_record_id(created_record)
                        if created_record_id:
                            record_index[unique_value] = {
                                "record_id": created_record_id,
                                "fields": {
                                    _field_name(table_key, unique_field_key, active_field_key_mode): unique_value,
                                },
                            }
                    break
                except Exception as error:
                    if active_field_key_mode == "id" and _is_missing_field_error(error):
                        active_field_key_mode = "name"
                        fields = build_fields(row_data, active_field_key_mode)
                        result_row["fields"] = fields
                        result_row["fallback_field_key_mode"] = active_field_key_mode
                        continue

                    problem_field = _extract_problem_field_name(error)
                    if problem_field and _is_datetime_field_error(error) and problem_field in fields:
                        converted = _coerce_feishu_datetime(fields.get(problem_field))
                        if converted is not None and converted != fields.get(problem_field):
                            fields = dict(fields)
                            fields[problem_field] = converted
                            result_row["fields"] = fields
                            continue

                    if _is_duplex_link_field_error(error):
                        relation_fields = [field_name for field_name in _relation_field_refs(table_key, active_field_key_mode) if field_name in fields]
                        if relation_fields:
                            fields = dict(fields)
                            for field_name in relation_fields:
                                fields.pop(field_name, None)
                                dropped_fields.append(field_name)
                            result_row["fields"] = fields
                            result_row["dropped_fields"] = dropped_fields.copy()
                            continue

                    if problem_field and problem_field not in protected_fields and problem_field in fields:
                        fields = dict(fields)
                        fields.pop(problem_field, None)
                        dropped_fields.append(problem_field)
                        result_row["fields"] = fields
                        result_row["dropped_fields"] = dropped_fields.copy()
                        continue

                    raise

        if dropped_fields:
            result_row["dropped_fields"] = dropped_fields
        result_rows.append(result_row)

    return {
        "table_id": _table_id(client.settings, table_key),
        "row_count": len(rows),
        "results": result_rows,
    }


def _build_delivery_row_from_campaign(campaign_package: Dict[str, Any]) -> Dict[str, Any]:
    delivery_row = campaign_package.get("delivery_record")
    if isinstance(delivery_row, dict) and delivery_row:
        return delivery_row

    delivery_packet = campaign_package.get("delivery_packet", {})
    project_id = delivery_packet.get("project_id", "")
    publish_count = int(delivery_packet.get("publish_task_count") or delivery_packet.get("publish_ready_count") or 0)
    return {
        "delivery_id": f"delivery-{project_id or 'unknown'}",
        "project_id": project_id,
        "cycle": "D0-D30",
        "total_keywords": int(delivery_packet.get("keyword_count") or 0),
        "met_keywords": 0,
        "publish_count": publish_count,
        "indexed_count": 0,
        "average_exposure": 0,
        "average_mention": 0,
        "target_met": False,
        "status": "待首轮发布",
        "next_action": _join_text(delivery_packet.get("next_actions", [])),
        "notes": f"project_name={delivery_packet.get('project_name', '')}",
    }


def sync_campaign_package_to_feishu(
    client: FeishuBitableClient,
    campaign_package: Dict[str, Any],
    *,
    dry_run: bool = False,
    page_size: int = 500,
) -> Dict[str, Any]:
    publish_rows = campaign_package.get("publish_queue", [])
    detection_rows = campaign_package.get("detection_queue", [])
    delivery_row = _build_delivery_row_from_campaign(campaign_package)

    return {
        "schema_snapshot": LIVE_SCHEMA_SNAPSHOT,
        "field_key_mode": client.settings.field_key_mode or "id",
        "write_scope_note": (
            "campaign 写回默认只覆盖文本/数字/布尔字段；"
            "关系字段、单选字段、日期字段暂不作为默认写入范围。"
        ),
        "results": {
            "article_task": sync_campaign_drafts_to_feishu(
                client=client,
                campaign_package=campaign_package,
                dry_run=dry_run,
                page_size=page_size,
            ),
            "publish_task": _upsert_rows_by_unique_field(
                client,
                table_key="publish_task",
                unique_field_key="publish_task_id",
                rows=publish_rows,
                build_fields=build_publish_task_fields,
                dry_run=dry_run,
                page_size=page_size,
            ),
            "detection_task": _upsert_rows_by_unique_field(
                client,
                table_key="detection_task",
                unique_field_key="detection_task_id",
                rows=detection_rows,
                build_fields=build_detection_task_fields,
                dry_run=dry_run,
                page_size=page_size,
            ),
            "delivery": _upsert_rows_by_unique_field(
                client,
                table_key="delivery",
                unique_field_key="delivery_id",
                rows=[delivery_row],
                build_fields=build_delivery_fields,
                dry_run=dry_run,
                page_size=page_size,
            ),
        },
    }


def sync_project_snapshot_to_feishu(
    client: FeishuBitableClient,
    snapshot: Dict[str, Any],
    *,
    dry_run: bool = False,
    page_size: int = 500,
    sync_scope: str = "full",
) -> Dict[str, Any]:
    relation_cache: Dict[tuple[str, str, str], Optional[str]] = {}
    lookup_cache: Dict[tuple[str, str], Dict[str, Dict[str, Any]]] = {}
    keyword_channel_counts: Dict[str, int] = {}
    for item in snapshot.get("channel_plans", []):
        keyword_id = str(item.get("keyword_id", "")).strip()
        if keyword_id:
            keyword_channel_counts[keyword_id] = keyword_channel_counts.get(keyword_id, 0) + 1

    keyword_rows: List[Dict[str, Any]] = []
    for keyword_row in snapshot.get("keywords", []):
        row = dict(keyword_row)
        row["target_channel_count"] = keyword_channel_counts.get(str(row.get("keyword_id", "")).strip(), 0)
        keyword_rows.append(row)

    if sync_scope not in {"overview", "full"}:
        raise RuntimeError(f"不支持的 sync_scope: {sync_scope}")

    task_definitions = {
        "company": {
            "table_key": "company",
            "unique_field_key": "company_id",
            "rows": [snapshot.get("company", {})],
            "build_fields": build_company_fields,
        },
        "company_profile": {
            "table_key": "company_profile",
            "unique_field_key": "profile_name",
            "rows": snapshot.get("company_profiles", []),
            "build_fields": build_company_profile_fields,
        },
        "company_account": {
            "table_key": "company_account",
            "unique_field_key": "account_key",
            "rows": snapshot.get("company_accounts", []),
            "build_fields": build_company_account_fields,
        },
        "project": {
            "table_key": "project",
            "unique_field_key": "project_id",
            "rows": [snapshot.get("project", {})],
            "build_fields": build_project_fields,
        },
        "brand_fact": {
            "table_key": "brand_fact",
            "unique_field_key": "fact_id",
            "rows": snapshot.get("brand_facts", []),
            "build_fields": build_brand_fact_snapshot_fields,
        },
        "keyword": {
            "table_key": "keyword",
            "unique_field_key": "keyword_id",
            "rows": keyword_rows,
            "build_fields": build_keyword_snapshot_fields,
        },
        "template_library": {
            "table_key": "template_library",
            "unique_field_key": "template_id",
            "rows": build_template_library_rows(),
            "build_fields": build_template_library_fields,
        },
        "publish_overview": {
            "table_key": "publish_overview",
            "unique_field_key": "overview_id",
            "rows": [snapshot.get("publish_overview", {})],
            "build_fields": build_publish_overview_fields,
        },
        "data_overview": {
            "table_key": "data_overview",
            "unique_field_key": "overview_id",
            "rows": [snapshot.get("data_overview", {})],
            "build_fields": build_data_overview_fields,
        },
        "article_task": {
            "table_key": "article_task",
            "unique_field_key": "article_task_id",
            "rows": snapshot.get("article_tasks", []),
            "build_fields": build_article_task_fields,
        },
        "channel_plan": {
            "table_key": "channel_plan",
            "unique_field_key": "plan_name",
            "rows": snapshot.get("channel_plans", []),
            "build_fields": build_channel_plan_fields,
        },
        "publish_task": {
            "table_key": "publish_task",
            "unique_field_key": "publish_task_id",
            "rows": snapshot.get("publish_tasks", []),
            "build_fields": build_publish_task_fields,
        },
        "detection_task": {
            "table_key": "detection_task",
            "unique_field_key": "detection_task_id",
            "rows": snapshot.get("detection_tasks", []),
            "build_fields": build_detection_task_fields,
        },
        "detection_result": {
            "table_key": "detection_result",
            "unique_field_key": "detection_result_id",
            "rows": snapshot.get("detection_results", []),
            "build_fields": build_detection_result_fields,
        },
        "delivery": {
            "table_key": "delivery",
            "unique_field_key": "delivery_id",
            "rows": [snapshot.get("delivery_record", {})],
            "build_fields": build_delivery_fields,
        },
    }

    ordered_result_keys = [
        "company",
        "company_profile",
        "company_account",
        "project",
        "brand_fact",
        "keyword",
        "template_library",
        "publish_overview",
        "data_overview",
        "article_task",
        "channel_plan",
        "publish_task",
        "detection_task",
        "detection_result",
        "delivery",
    ]
    if sync_scope == "overview":
        ordered_result_keys = [
            "company",
            "company_profile",
            "company_account",
            "project",
            "publish_overview",
            "data_overview",
            "delivery",
        ]

    results: Dict[str, Any] = {}
    for result_key in ordered_result_keys:
        definition = task_definitions[result_key]
        results[result_key] = _upsert_rows_by_unique_field(
            client,
            table_key=definition["table_key"],
            unique_field_key=definition["unique_field_key"],
            rows=definition["rows"],
            build_fields=definition["build_fields"],
            dry_run=dry_run,
            page_size=page_size,
            relation_cache=relation_cache,
            lookup_cache=lookup_cache,
        )

    return {
        "schema_snapshot": LIVE_SCHEMA_SNAPSHOT,
        "field_key_mode": client.settings.field_key_mode or "id",
        "sync_scope": sync_scope,
        "write_scope_note": (
            "项目镜像同步会把客户/发文/数据三入口需要的总览与细表一起 upsert 到飞书；"
            "关系字段、日期字段仍以安全文本回写为主。"
        ),
        "results": results,
    }


def build_bootstrap_payload_document(
    bundle: BootstrapBundle,
    settings: FeishuSettings,
    include_intake: bool = True,
    field_key_mode: Optional[str] = None,
) -> Dict[str, Any]:
    mode = field_key_mode or settings.field_key_mode or "id"
    table_payloads: Dict[str, Dict[str, Any]] = {}

    if include_intake:
        table_payloads["intake"] = {
            "table_id": _table_id(settings, "intake"),
            "table_name": str(TABLE_SCHEMAS["intake"]["table_name"]),
            "records": [
                _compact_fields(
                    {
                        _field_name("intake", "intake_id", mode): bundle.intake.intake_id,
                        _field_name("intake", "customer_name", mode): bundle.intake.customer_name,
                        _field_name("intake", "project_name", mode): bundle.intake.project_name,
                        _field_name("intake", "brand_name", mode): bundle.intake.brand_name,
                        _field_name("intake", "product_or_service", mode): bundle.intake.product_or_service,
                        _field_name("intake", "company_entity", mode): bundle.intake.company_entity,
                        _field_name("intake", "contact_name", mode): bundle.intake.contact_name,
                        _field_name("intake", "contact_phone", mode): bundle.intake.contact_phone,
                        _field_name("intake", "regions", mode): _join_text(bundle.intake.regions),
                        _field_name("intake", "core_keywords", mode): _join_text(bundle.intake.core_keywords),
                        _field_name("intake", "banned_terms", mode): _join_text(bundle.intake.banned_terms),
                        _field_name("intake", "competitor_terms", mode): _join_text(bundle.intake.competitor_terms),
                        _field_name("intake", "delivery_cycle", mode): f"{bundle.intake.delivery_cycle_days}天",
                        _field_name("intake", "exposure_threshold", mode): bundle.intake.exposure_threshold,
                        _field_name("intake", "notes", mode): bundle.intake.notes,
                        _field_name("intake", "is_converted", mode): True,
                    }
                )
            ],
        }

    table_payloads["project"] = {
        "table_id": _table_id(settings, "project"),
        "table_name": str(TABLE_SCHEMAS["project"]["table_name"]),
        "records": [
            _compact_fields(
                {
                    _field_name("project", "project_id", mode): bundle.project.project_id,
                    _field_name("project", "project_name", mode): bundle.project.project_name,
                    _field_name("project", "customer_name", mode): bundle.project.customer_name,
                    _field_name("project", "brand_name", mode): bundle.project.brand_name,
                    _field_name("project", "product_or_service", mode): bundle.project.product_or_service,
                    _field_name("project", "company_entity", mode): bundle.project.company_entity,
                    _field_name("project", "regions", mode): _join_text(bundle.project.regions),
                    _field_name("project", "package_cycle", mode): f"{bundle.project.delivery_cycle_days}天",
                    _field_name("project", "exposure_threshold", mode): bundle.project.exposure_threshold,
                    _field_name("project", "mention_threshold", mode): bundle.project.mention_threshold,
                    _field_name("project", "intake_ref", mode): bundle.intake.intake_id,
                    _field_name("project", "notes", mode): _safe_note(
                        bundle.intake.notes,
                        f"source_record_id={bundle.intake.source_record_id}" if bundle.intake.source_record_id else "",
                        f"target_platforms={_join_text(bundle.project.target_platforms)}",
                        f"status={bundle.project.status}",
                    ),
                }
            )
        ],
    }

    table_payloads["brand_fact"] = {
        "table_id": _table_id(settings, "brand_fact"),
        "table_name": str(TABLE_SCHEMAS["brand_fact"]["table_name"]),
        "records": [
            _compact_fields(
                {
                    _field_name("brand_fact", "fact_id", mode): item.fact_id,
                    _field_name("brand_fact", "project_ref", mode): item.project_id,
                    _field_name("brand_fact", "statement", mode): item.statement,
                    _field_name("brand_fact", "evidence_source", mode): item.source,
                    _field_name("brand_fact", "public_allowed", mode): True,
                    _field_name("brand_fact", "notes", mode): _safe_note(
                        f"fact_type={item.fact_type}",
                        f"priority={item.priority}",
                        f"status={item.status}",
                    ),
                }
            )
            for item in bundle.brand_facts
        ],
    }

    table_payloads["keyword"] = {
        "table_id": _table_id(settings, "keyword"),
        "table_name": str(TABLE_SCHEMAS["keyword"]["table_name"]),
        "records": [
            _compact_fields(
                {
                    _field_name("keyword", "keyword_id", mode): item.keyword_id,
                    _field_name("keyword", "project_ref", mode): item.project_id,
                    _field_name("keyword", "keyword", mode): item.keyword,
                    _field_name("keyword", "combined_keyword", mode): item.keyword,
                    _field_name("keyword", "region", mode): item.region,
                    _field_name("keyword", "target_channel_count", mode): 6 if item.priority <= 3 else 3,
                    _field_name("keyword", "target_met", mode): False,
                    _field_name("keyword", "notes", mode): _safe_note(
                        f"keyword_type={item.keyword_type}",
                        f"search_intent={item.search_intent}",
                        f"priority={item.priority}",
                        f"status={item.status}",
                        f"target_platforms={_join_text(item.target_platforms)}",
                    ),
                }
            )
            for item in bundle.keywords
        ],
    }

    table_payloads["article_task"] = {
        "table_id": _table_id(settings, "article_task"),
        "table_name": str(TABLE_SCHEMAS["article_task"]["table_name"]),
        "records": [
            _compact_fields(
                {
                    _field_name("article_task", "article_task_id", mode): item.article_task_id,
                    _field_name("article_task", "project_ref", mode): item.project_id,
                    _field_name("article_task", "keyword_ref", mode): item.keyword_id,
                    _field_name("article_task", "planned_channel_count", mode): item.planned_channel_count,
                    _field_name("article_task", "actual_channel_count", mode): 0,
                    _field_name("article_task", "generation_model", mode): "",
                    _field_name("article_task", "notes", mode): _safe_note(
                        f"keyword={item.keyword}",
                        f"template_hint={item.template_hint}",
                        f"status={item.status}",
                    ),
                }
            )
            for item in bundle.article_tasks
        ],
    }

    table_payloads["detection_task"] = {
        "table_id": _table_id(settings, "detection_task"),
        "table_name": str(TABLE_SCHEMAS["detection_task"]["table_name"]),
        "records": [
            _compact_fields(
                {
                    _field_name("detection_task", "detection_task_id", mode): item.detection_task_id,
                    _field_name("detection_task", "project_ref", mode): item.project_id,
                    _field_name("detection_task", "keyword_ref", mode): item.keyword_id,
                    _field_name("detection_task", "platform", mode): item.platform,
                    _field_name("detection_task", "query", mode): item.keyword,
                    _field_name("detection_task", "detection_count", mode): 0,
                    _field_name("detection_task", "notes", mode): _safe_note(
                        f"checkpoint={item.checkpoint}",
                        f"offset_days={item.offset_days}",
                        f"status={item.status}",
                    ),
                }
            )
            for item in bundle.detection_tasks
        ],
    }

    table_order = [key for key in BOOTSTRAP_TABLE_ORDER if include_intake or key != "intake"]
    summary = {
        key: {
            "table_id": table_payloads[key]["table_id"],
            "table_name": table_payloads[key]["table_name"],
            "record_count": len(table_payloads[key]["records"]),
        }
        for key in table_order
    }

    return {
        "schema_snapshot": LIVE_SCHEMA_SNAPSHOT,
        "field_key_mode": mode,
        "include_intake": include_intake,
        "write_scope_note": WRITE_SCOPE_NOTE,
        "tables": {key: table_payloads[key] for key in table_order},
        "summary": summary,
    }


def write_bootstrap_bundle(
    client: FeishuBitableClient,
    bundle: BootstrapBundle,
    include_intake: bool = True,
    field_key_mode: Optional[str] = None,
    mark_intake_converted: bool = False,
) -> Dict[str, Any]:
    document = build_bootstrap_payload_document(
        bundle=bundle,
        settings=client.settings,
        include_intake=include_intake,
        field_key_mode=field_key_mode,
    )
    responses: Dict[str, Any] = {
        "schema_snapshot": document["schema_snapshot"],
        "field_key_mode": document["field_key_mode"],
        "write_scope_note": document["write_scope_note"],
        "results": {},
    }

    for table_key in document["tables"]:
        table_info = document["tables"][table_key]
        records = table_info["records"]
        if not records:
            responses["results"][table_key] = {
                "table_id": table_info["table_id"],
                "table_name": table_info["table_name"],
                "record_count": 0,
                "skipped": True,
            }
            continue

        api_result = client.batch_create_records(table_info["table_id"], records)
        responses["results"][table_key] = {
            "table_id": table_info["table_id"],
            "table_name": table_info["table_name"],
            "record_count": len(records),
            "api_result": api_result,
        }

    if mark_intake_converted and not include_intake and bundle.intake.source_record_id:
        intake_update_result = mark_intake_record_converted(
            client=client,
            intake_payload=bundle.intake,
            project_id=bundle.project.project_id,
        )
        responses["results"]["intake_update"] = {
            "table_id": _table_id(client.settings, "intake"),
            "record_id": bundle.intake.source_record_id,
            "api_result": intake_update_result,
        }

    return responses
