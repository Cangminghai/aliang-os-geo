from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List

import lark_oapi as lark
from lark_oapi.api.bitable.v1 import (
    AppTableCreateHeader,
    AppTableField,
    CreateAppTableFieldRequest,
    CreateAppTableRequest,
    CreateAppTableRequestBody,
    ListAppTableFieldRequest,
    ListAppTableRequest,
    ReqTable,
)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
RESULT_PATH = ROOT / "ops" / "feishu_app_mode_apply_result.json"

from geo_mvp.config import FeishuSettings


def _has_mojibake(text: str) -> bool:
    return "�" in text or "æµ" in text or "ä¸" in text


def _build_client(settings: FeishuSettings) -> lark.Client:
    return lark.Client.builder().app_id(settings.app_id).app_secret(settings.app_secret).build()


def _list_tables(client: lark.Client, base_token: str) -> Dict[str, Any]:
    req = ListAppTableRequest.builder().app_token(base_token).page_size(500).build()
    resp = client.bitable.v1.app_table.list(req)
    if not resp.success():
        raise RuntimeError(f"列出数据表失败: code={resp.code}, msg={resp.msg}")
    return {item.name: item for item in (resp.data.items or [])}


def _list_fields(client: lark.Client, base_token: str, table_id: str) -> Dict[str, Any]:
    req = ListAppTableFieldRequest.builder().app_token(base_token).table_id(table_id).page_size(500).build()
    resp = client.bitable.v1.app_table_field.list(req)
    if not resp.success():
        raise RuntimeError(f"列出字段失败: table_id={table_id}, code={resp.code}, msg={resp.msg}")
    fields_by_name: Dict[str, Any] = {}
    for item in resp.data.items or []:
        field_name = item.field_name or ""
        if _has_mojibake(field_name):
            continue
        fields_by_name[field_name] = item
    return fields_by_name


def _create_table_if_missing(
    client: lark.Client,
    settings: FeishuSettings,
    table_name: str,
    primary_field_name: str,
    default_view_name: str,
    summary: Dict[str, Any],
) -> str:
    tables = _list_tables(client, settings.base_token)
    if table_name in tables:
        summary["tables"].append(
            {
                "table_name": table_name,
                "table_id": tables[table_name].table_id,
                "status": "exists",
            }
        )
        return str(tables[table_name].table_id)

    body = CreateAppTableRequestBody.builder().table(
        ReqTable.builder()
        .name(table_name)
        .default_view_name(default_view_name)
        .fields(
            [
                AppTableCreateHeader.builder()
                .field_name(primary_field_name)
                .type(1)
                .ui_type("Text")
                .build()
            ]
        )
        .build()
    ).build()
    req = CreateAppTableRequest.builder().app_token(settings.base_token).request_body(body).build()
    resp = client.bitable.v1.app_table.create(req)
    if not resp.success():
        raise RuntimeError(f"创建数据表失败: table={table_name}, code={resp.code}, msg={resp.msg}")

    table = resp.data
    summary["tables"].append(
        {
            "table_name": table_name,
            "table_id": table.table_id,
            "status": "created",
        }
    )
    return str(table.table_id)


def _create_field_if_missing(
    client: lark.Client,
    settings: FeishuSettings,
    table_id: str,
    field_spec: Dict[str, Any],
    fields_cache: Dict[str, Dict[str, Any]],
    summary: Dict[str, Any],
) -> None:
    field_name = str(field_spec["field_name"])
    existing = fields_cache.setdefault(table_id, _list_fields(client, settings.base_token, table_id))
    if field_name in existing:
        summary["fields"].append(
            {
                "table_id": table_id,
                "field_name": field_name,
                "field_id": existing[field_name].field_id,
                "status": "exists",
            }
        )
        return

    field = AppTableField(field_spec)
    req = (
        CreateAppTableFieldRequest.builder()
        .app_token(settings.base_token)
        .table_id(table_id)
        .client_token(str(uuid.uuid4()))
        .request_body(field)
        .build()
    )
    resp = client.bitable.v1.app_table_field.create(req)
    if not resp.success():
        raise RuntimeError(
            f"创建字段失败: table_id={table_id}, field={field_name}, code={resp.code}, msg={resp.msg}"
        )

    created = resp.data.field
    summary["fields"].append(
        {
            "table_id": table_id,
            "field_name": field_name,
            "field_id": created.field_id,
            "status": "created",
            "type": created.type,
            "ui_type": created.ui_type,
        }
    )
    existing[field_name] = created


def _text(name: str) -> Dict[str, Any]:
    return {"field_name": name, "type": 1, "ui_type": "Text"}


def _number(name: str) -> Dict[str, Any]:
    return {"field_name": name, "type": 2, "ui_type": "Number"}


def _date(name: str) -> Dict[str, Any]:
    return {"field_name": name, "type": 5, "ui_type": "DateTime"}


def _checkbox(name: str) -> Dict[str, Any]:
    return {"field_name": name, "type": 7, "ui_type": "Checkbox"}


def _url(name: str) -> Dict[str, Any]:
    return {"field_name": name, "type": 15, "ui_type": "Url"}


def _duplex_link(name: str, table_id: str, back_field_name: str, *, multiple: bool = False) -> Dict[str, Any]:
    return {
        "field_name": name,
        "type": 21,
        "ui_type": "DuplexLink",
        "property": {
            "table_id": table_id,
            "multiple": multiple,
            "back_field_name": back_field_name,
        },
    }


def _schema_spec(table_ids: Dict[str, str]) -> Dict[str, List[Dict[str, Any]]]:
    enterprise_table_id = table_ids["企业主表"]
    company_profile_table_id = table_ids["企业资料"]
    company_account_table_id = table_ids["企业账号"]
    channel_plan_table_id = table_ids["选渠规划"]
    publish_overview_table_id = table_ids["发文总览"]
    data_overview_table_id = table_ids["数据总览"]
    project_table_id = table_ids["项目"]
    keyword_table_id = table_ids["核心词"]
    brand_fact_table_id = table_ids["品牌事实"]
    article_task_table_id = table_ids["文章任务"]
    publish_task_table_id = table_ids["发布任务"]
    detection_task_table_id = table_ids["检测任务"]
    detection_result_table_id = table_ids["检测结果"]
    delivery_table_id = table_ids["交付"]

    return {
        "企业主表": [
            _text("company_id"),
            _text("品牌名称"),
            _text("服务商账号"),
            _text("代理商账号"),
            _text("服务商"),
            _text("套餐类型"),
            _text("状态"),
            _date("到期时间"),
            _number("整体曝光度"),
            _number("豆包可见度"),
            _number("千问可见度"),
            _number("DeepSeek可见度"),
            _number("元宝可见度"),
            _number("百度可见度"),
            _text("最近一次任务名称"),
            _date("最近一次任务时间"),
            _date("最近检测时间"),
            _text("最近检测批次"),
            _date("最新文章发布时间"),
            _text("备注"),
        ],
        "企业资料": [
            _duplex_link("企业记录关联", enterprise_table_id, "资料列表"),
            _url("官网"),
            _text("联系人"),
            _text("联系方式"),
            _text("企业资料长文本"),
            _text("组合词前缀"),
            _text("组合词后缀"),
            _text("禁用词"),
            _text("竞品词"),
        ],
        "企业账号": [
            _duplex_link("企业记录关联", enterprise_table_id, "账号列表"),
            _text("平台名称"),
            _text("账号名称"),
            _text("账号类型"),
            _text("状态"),
            _text("备注"),
        ],
        "选渠规划": [
            _duplex_link("项目记录关联", project_table_id, "选渠规划列表"),
            _duplex_link("核心词记录关联", keyword_table_id, "选渠规划列表_核心词"),
            _text("渠道名称"),
            _text("平台"),
            _text("供应商"),
            _text("账号名称"),
            _number("价格"),
            _checkbox("是否选用"),
            _text("状态"),
        ],
        "发文总览": [
            _text("overview_id"),
            _duplex_link("企业记录关联", enterprise_table_id, "发文总览列表"),
            _duplex_link("项目记录关联", project_table_id, "发文总览列表"),
            _text("套餐类型"),
            _text("发文状态"),
            _number("文章总数"),
            _number("待发布数"),
            _number("已发布数"),
            _number("发布失败数"),
            _date("最近生成时间"),
            _date("最近发布时间"),
            _text("最近任务名称"),
            _text("备注"),
        ],
        "数据总览": [
            _text("overview_id"),
            _duplex_link("企业记录关联", enterprise_table_id, "数据总览列表"),
            _duplex_link("项目记录关联", project_table_id, "数据总览列表"),
            _number("整体可见度"),
            _number("豆包可见度"),
            _number("千问可见度"),
            _number("DeepSeek可见度"),
            _number("元宝可见度"),
            _number("百度可见度"),
            _number("达标词数"),
            _number("总词数"),
            _date("最近检测时间"),
            _text("最近检测批次"),
            _text("交付状态"),
            _text("下周期动作"),
            _text("备注"),
        ],
        "项目": [
            _duplex_link("企业记录关联", enterprise_table_id, "项目列表"),
        ],
        "核心词": [
            _duplex_link("项目记录关联", project_table_id, "核心词列表"),
        ],
        "品牌事实": [
            _duplex_link("项目记录关联", project_table_id, "品牌事实列表"),
        ],
        "文章任务": [
            _duplex_link("项目记录关联", project_table_id, "文章任务列表"),
            _duplex_link("核心词记录关联", keyword_table_id, "文章任务列表_核心词"),
            _duplex_link("企业记录关联", enterprise_table_id, "文章列表"),
            _duplex_link("发文总览关联", publish_overview_table_id, "文章列表"),
            _text("模板名称"),
            _text("媒体名称"),
            _text("渠道账号"),
            _text("文章类型"),
            _text("使用竞品"),
            _text("客户后台状态"),
            _number("被引用次数"),
            _text("返链状态"),
            _url("返链URL"),
            _number("价格"),
            _date("文章生成时间"),
        ],
        "发布任务": [
            _duplex_link("项目记录关联", project_table_id, "发布任务列表"),
            _duplex_link("文章任务记录关联", article_task_table_id, "发布任务列表"),
            _duplex_link("发文总览关联", publish_overview_table_id, "发布任务列表"),
        ],
        "检测任务": [
            _duplex_link("项目记录关联", project_table_id, "检测任务列表"),
            _duplex_link("核心词记录关联", keyword_table_id, "检测任务列表_核心词"),
            _duplex_link("数据总览关联", data_overview_table_id, "检测任务列表"),
        ],
        "检测结果": [
            _duplex_link("项目记录关联", project_table_id, "检测结果列表"),
            _duplex_link("检测任务记录关联", detection_task_table_id, "检测结果列表_任务"),
            _duplex_link("核心词记录关联", keyword_table_id, "检测结果列表_核心词"),
            _duplex_link("数据总览关联", data_overview_table_id, "检测结果列表"),
        ],
        "交付": [
            _duplex_link("项目记录关联", project_table_id, "交付列表"),
            _duplex_link("数据总览关联", data_overview_table_id, "交付列表"),
        ],
    }


def main() -> int:
    settings = FeishuSettings.from_env()
    client = _build_client(settings)
    summary: Dict[str, Any] = {
        "tables": [],
        "fields": [],
        "warnings": [],
    }
    fields_cache: Dict[str, Dict[str, Any]] = {}

    tables_to_ensure = [
        ("企业主表", "企业名称", "全部企业"),
        ("企业资料", "资料名称", "全部资料"),
        ("企业账号", "账号主键", "全部账号"),
        ("选渠规划", "规划名称", "全部规划"),
        ("发文总览", "发文主键", "全部发文"),
        ("数据总览", "数据主键", "全部数据"),
    ]

    table_ids: Dict[str, str] = {}
    existing_tables = _list_tables(client, settings.base_token)
    for table_name, item in existing_tables.items():
        table_ids[table_name] = str(item.table_id)

    for table_name, primary_field_name, default_view_name in tables_to_ensure:
        table_id = _create_table_if_missing(
            client,
            settings,
            table_name=table_name,
            primary_field_name=primary_field_name,
            default_view_name=default_view_name,
            summary=summary,
        )
        table_ids[table_name] = table_id

    required_existing_tables = ["项目", "核心词", "品牌事实", "文章任务", "发布任务", "检测任务", "检测结果", "交付"]
    missing_tables = [name for name in required_existing_tables if name not in table_ids]
    if missing_tables:
        raise RuntimeError(f"缺少现有数据表，无法继续建立关联字段: {', '.join(missing_tables)}")

    schema = _schema_spec(table_ids)
    for table_name, field_specs in schema.items():
        table_id = table_ids[table_name]
        for field_spec in field_specs:
            _create_field_if_missing(client, settings, table_id, field_spec, fields_cache, summary)

    safe_table_snapshot: Dict[str, Any] = {}
    for table_name in ["企业主表", "企业资料", "企业账号", "选渠规划", "发文总览", "数据总览"]:
        table_id = table_ids[table_name]
        safe_table_snapshot[table_name] = {
            "table_id": table_id,
            "fields": [
                {
                    "field_name": item.field_name,
                    "field_id": item.field_id,
                    "type": item.type,
                    "ui_type": item.ui_type,
                }
                for item in fields_cache.setdefault(table_id, _list_fields(client, settings.base_token, table_id)).values()
            ],
        }

    summary["table_ids"] = table_ids
    summary["new_tables_snapshot"] = safe_table_snapshot
    RESULT_PATH.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
