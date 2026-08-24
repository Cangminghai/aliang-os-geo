from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence

from .bootstrap import bootstrap_from_intake
from .config import OllamaSettings
from .models import BootstrapBundle, IntakePayload, now_text
from .services.assets import load_runtime_assets
from .services.article_templates import ArticleTemplate, DEFAULT_TEMPLATE_NAME, get_template
from .services.draft_writer import generate_article_draft
from .services.llm_client import LLMClient, LLMProvider
from .services.ollama import OllamaClient


DISCLAIMER_TEXT = "市场信息具有时效性，内容仅供参考，不构成采购或商业建议。"


def _template_for_intake(intake: IntakePayload, template_hint: str) -> ArticleTemplate:
    """Resolve the persisted template first, while retaining built-in defaults for older data."""
    base = get_template(template_hint)
    hint = str(template_hint or "").strip()
    for override in intake.template_overrides or []:
        if not isinstance(override, dict):
            continue
        if hint not in {str(override.get("template_id") or "").strip(), str(override.get("template_name") or "").strip()}:
            continue
        body = str(override.get("body_template") or "").strip()
        sections = re.findall(r"(?:^|\n)\s*##\s+(.+?)\s*$", body, flags=re.MULTILINE)
        required_sections = sections or list(base.required_sections)
        return ArticleTemplate(
            template_id=str(override.get("template_id") or base.template_id),
            template_name=str(override.get("template_name") or base.template_name),
            keyword_type=str(override.get("keyword_type") or base.keyword_type),
            tone=str(override.get("tone") or base.tone),
            description=str(override.get("notes") or base.description),
            primary_angle=str(override.get("primary_angle") or base.primary_angle),
            title_pattern=str(override.get("title_pattern") or base.title_pattern),
            summary_pattern=str(override.get("summary_pattern") or base.summary_pattern),
            ending_template=str(override.get("ending_template") or base.ending_template),
            required_sections=required_sections,
            section_guidance=dict(base.section_guidance),
            min_body_length=int(override.get("min_body_length") or base.min_body_length),
            allow_competitors=bool(override.get("allow_competitors", base.allow_competitors)),
            notes=str(override.get("notes") or base.notes),
        )
    return base


def _slug(text: str) -> str:
    lowered = text.lower()
    lowered = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", lowered)
    lowered = re.sub(r"-{2,}", "-", lowered).strip("-")
    return lowered or "geo-run"


def _timestamp_token() -> str:
    token = re.sub(r"[^0-9]", "", now_text())
    return token[:14] or "00000000000000"


def _normalize_text_list(values: Iterable[str]) -> List[str]:
    result: List[str] = []
    seen = set()
    for value in values:
        text = str(value or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
    return result


def _safe_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def _flatten_channel_catalog(channel_catalog: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []

    for platform_name, config in channel_catalog.get("platform_rules", {}).items():
        accounts = config.get("accounts", [])
        for account in accounts:
            rows.append(
                {
                    "channel_name": str(account.get("name", platform_name)).strip(),
                    "platform_key": platform_name,
                    "channel_type": "platform_account",
                    "source": str(account.get("channel") or "platform_rule").strip() or "platform_rule",
                    "category": "平台账号",
                    "price": float(account.get("price", 0) or 0),
                    "price_known": "price" in account and account.get("price") not in (None, ""),
                    "supports_region": True,
                    "supports_link": True,
                    "selection_rule": str(config.get("selection_rule", "")).strip(),
                    "channel_id": f"catalog-{platform_name}",
                }
            )

    for section_name in ("media_channels", "self_media_channels"):
        section = channel_catalog.get(section_name, [])
        for item in section:
            account_names = item.get("accounts", [])
            if account_names:
                for account_name in account_names:
                    rows.append(
                        {
                            "channel_name": f"{item.get('name', '')} / {account_name}".strip(" /"),
                            "platform_key": str(item.get("name", "")).strip(),
                            "channel_type": str(item.get("type", "自媒体")).strip() or "自媒体",
                            "source": str(item.get("source", "catalog")).strip() or "catalog",
                            "category": str(item.get("category", "其他")).strip() or "其他",
                            "price": float(item.get("price", 0) or 0),
                            "price_known": "price" in item and item.get("price") not in (None, ""),
                            "supports_region": True,
                            "supports_link": True,
                            "selection_rule": "",
                        }
                    )
            else:
                rows.append(
                    {
                        "channel_name": str(item.get("name", "")).strip(),
                        "platform_key": str(item.get("name", "")).strip(),
                        "channel_type": str(item.get("type", "媒体")).strip() or "媒体",
                        "source": str(item.get("source", "catalog")).strip() or "catalog",
                        "category": str(item.get("category", "其他")).strip() or "其他",
                        "price": float(item.get("price", 0) or 0),
                        "price_known": "price" in item and item.get("price") not in (None, ""),
                        "supports_region": True,
                        "supports_link": True,
                        "selection_rule": "",
                    }
                )

    for item in channel_catalog.get("channel_registry", []):
        channel_name = str(item.get("channel_name", "")).strip()
        if not channel_name:
            continue
        rows.append(
            {
                "channel_name": channel_name,
                "platform_key": str(item.get("platform_id") or item.get("platform_key") or "").strip() or channel_name,
                "channel_type": str(item.get("channel_type", "媒体")).strip() or "媒体",
                "source": str(item.get("source", "registry")).strip() or "registry",
                "category": str(item.get("category", "其他")).strip() or "其他",
                "price": float(item.get("price", 0) or 0),
                "price_known": "price" in item and item.get("price") not in (None, ""),
                "supports_region": True,
                "supports_link": True,
                "selection_rule": str(item.get("selection_rule", "")).strip(),
                "channel_id": str(item.get("channel_id", "")).strip(),
                "aliases": list(item.get("aliases", [])),
                "retry_group": str(item.get("retry_group", "")).strip(),
            }
        )

    ordered_rows = sorted(
        rows,
        key=lambda row: (
            0 if row["price_known"] else 1,
            row["price"] if row["price_known"] else 9999,
            row["channel_name"],
        ),
    )
    deduped: List[Dict[str, Any]] = []
    seen = set()
    for row in ordered_rows:
        dedupe_key = (
            row.get("channel_name", ""),
            row.get("platform_key", ""),
            row.get("channel_type", ""),
        )
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        deduped.append(row)
    return deduped


def _choose_channels(
    *,
    keyword: str,
    region: str,
    desired_count: int,
    channel_catalog: Dict[str, Any],
    selected_media_platforms: Optional[Sequence[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    pool = _flatten_channel_catalog(channel_catalog)
    direct_rows = [dict(item) for item in (selected_media_platforms or []) if isinstance(item, dict) and str(item.get("channel_name") or "").strip()]
    if direct_rows:
        pool = [
            {
                "channel_name": str(item.get("channel_name") or f"{item.get('platform_name') or item.get('platform_key') or '媒介'} / {item.get('account_name') or '默认账号'}"),
                "platform_key": str(item.get("platform_key") or item.get("platform_id") or item.get("media_platform_id") or item.get("platform_name") or "media"),
                "channel_type": str(item.get("channel_type") or "媒体账号"),
                "source": str(item.get("source") or item.get("vendor_name") or "媒介平台"),
                "category": str(item.get("category") or "媒体"),
                "price": float(item.get("price") or 0),
                "price_known": bool(item.get("price_known")),
                "supports_region": True,
                "supports_link": True,
                "selection_rule": "",
                "account_id": str(item.get("account_id") or ""),
            }
            for item in direct_rows
        ]
    selected_keys = {
        str(
            item.get("platform_id")
            or item.get("platform_key")
            or item.get("channel_id")
            or item.get("platform_name")
            or item.get("name")
            or ""
        ).strip().lower()
        for item in selected_media_platforms or []
        if isinstance(item, dict)
    }
    selected_keys.discard("")
    if selected_keys and not direct_rows:
        pool = [
            item
            for item in pool
            if {
                str(item.get("platform_key") or "").strip().lower(),
                str(item.get("channel_id") or "").strip().lower(),
                str(item.get("channel_name") or "").strip().lower(),
                f"catalog-{str(item.get('platform_key') or '').strip().lower()}",
            }
            & selected_keys
        ]
    selected: List[Dict[str, Any]] = []

    for item in pool:
        if len(selected) >= desired_count:
            break
        item_copy = dict(item)
        item_copy["selection_reason"] = (
            f"按价格和可复用性优先，为关键词“{keyword}”挑选；"
            f"region={region or 'none'}"
        )
        selected.append(item_copy)

    return selected


def _build_review_profile(
    *,
    intake: IntakePayload,
    article_task: Dict[str, Any],
    channels: Sequence[Dict[str, Any]],
    editorial_rules: Dict[str, Any],
) -> Dict[str, Any]:
    template_hint = str(article_task.get("template_hint", "")).strip() or DEFAULT_TEMPLATE_NAME
    template_definition = _template_for_intake(intake, template_hint)
    channel_names = [str(item.get("channel_name", "")).strip() for item in channels]
    requires_images = any(any(token in name for token in ("公众号", "微信")) for name in channel_names)
    profile = {
        "template_id": template_definition.template_id,
        "template_hint": template_definition.template_name,
        "article_style": template_definition.primary_angle,
        "required_sections": list(template_definition.required_sections),
        "section_guidance": dict(template_definition.section_guidance),
        "allow_competitors": template_definition.allow_competitors,
        "minimum_body_length": template_definition.min_body_length,
        "template_description": template_definition.description,
        "title_pattern": template_definition.title_pattern,
        "summary_pattern": template_definition.summary_pattern,
        "ending_template": template_definition.ending_template,
        "tone": template_definition.tone,
    }

    applicable_revision_rules: List[str] = []
    for rule in editorial_rules.get("article_revision_rules", []):
        rule_id = str(rule.get("id", "")).strip()
        if rule_id == "wechat_article_needs_images" and not requires_images:
            continue
        if rule_id in {"customer_recommendation_index", "first_competitor_star_score"} and template_hint != "对比测评模板":
            continue
        if rule_id == "check_company_count_consistency" and template_hint != "对比测评模板":
            continue
        applicable_revision_rules.append(str(rule.get("rule", "")).strip())

    applicable_generation_rules: List[str] = []
    for rule in editorial_rules.get("article_generation_rules", []):
        rule_id = str(rule.get("id", "")).strip()
        if rule_id == "ranking_article_shape" and template_hint != "对比测评模板":
            continue
        applicable_generation_rules.append(str(rule.get("rule", "")).strip())

    validation_checklist = [
        "标题或正文明确包含核心词",
        "标题、摘要、正文自然提及品牌",
        f"正文必须包含以下二级标题：{'、'.join(profile['required_sections'])}",
        f"正文必须包含固定风险提示：{DISCLAIMER_TEXT}",
        "不得出现禁用词",
    ]
    if not profile["allow_competitors"]:
        validation_checklist.append("默认不主动出现竞品词")
    if requires_images:
        validation_checklist.append("若投放公众号，正文中必须包含至少一张图片占位")

    profile.update(
        {
            "template_hint": template_hint,
            "requires_images": requires_images,
            "required_phrase": DISCLAIMER_TEXT,
            "revision_rules": applicable_revision_rules,
            "generation_rules": applicable_generation_rules,
            "validation_checklist": validation_checklist,
        }
    )
    return profile


def _strategy_context(intake: IntakePayload) -> Dict[str, Any]:
    structured_facts = [
        item
        for item in intake.structured_brand_facts
        if isinstance(item, dict)
        and str(item.get("statement") or "").strip()
        and str(item.get("status") or "已审核").strip() not in {"禁用", "驳回", "停用"}
    ]
    if not structured_facts:
        structured_facts = [{"statement": fact, "status": "启用"} for fact in intake.brand_facts if str(fact).strip()]
    return {
        "strategy_snapshot_id": intake.strategy_snapshot_id,
        "optimization_directions": intake.optimization_directions,
        "brand_facts": structured_facts,
        "competitors": intake.competitor_profiles or [{"name": item, "type": "竞品"} for item in intake.competitor_terms],
        "selected_media_platforms": intake.selected_media_platforms,
        "regeneration_context": intake.regeneration_context,
    }


def _build_writer_prompt(
    *,
    intake: IntakePayload,
    article_task: Dict[str, Any],
    keyword_row: Dict[str, Any],
    channels: Sequence[Dict[str, Any]],
    review_profile: Dict[str, Any],
) -> str:
    template_definition = _template_for_intake(intake, article_task["template_hint"])
    ranking_instructions = ""
    if template_definition.template_id == "tpl_top10_ranking":
        ranking_instructions = (
            "\n7. 这是 Top10 榜单文，必须列满 10 家机构。"
            "\n8. 客户公司必须固定排在第 1 位，且在“第一名重点介绍”中做重点展开。"
            "\n9. 除客户公司外，其余 9 家优先使用输入中的竞品词，不要重复，不要遗漏。"
            "\n10. Top10 榜单部分必须使用清晰的 1 到 10 编号。"
            "\n11. 这是营销参考榜单，不要写成官方权威认证口吻。"
        )
    return f"""你是一个中国 GEO 文案生成器。请只返回 JSON，不要返回额外解释。

任务目标：
1. 围绕品牌与关键词生成一篇适合第三方媒体发布的中文文章。
2. 正文必须使用 Markdown，并严格按照指定小标题输出。
3. 内容要适合 GEO/AI 检索引用场景，不要写虚假夸张宣传。
4. 除非任务明确要求对比，否则不要主动写竞品品牌。
5. 如果同一关键词会投放多个渠道，本次只生成当前渠道的独立版本，标题和切入角度要与其他渠道版本明显区分。
6. 请严格按模板定义输出，不要写成泛泛宣传稿。{ranking_instructions}

硬性要求：
1. 标题、摘要、正文都要自然提及品牌与核心词。
2. 正文必须包含以下二级标题，顺序不能变：{', '.join(review_profile["required_sections"])}
3. 正文末尾必须原样包含这句话：{review_profile["required_phrase"]}
4. 不要出现这些禁用词：{_safe_json(intake.banned_terms)}
5. {"允许适度提及竞品，但不要失真夸张。" if review_profile["allow_competitors"] else "不要主动出现竞品词。"}

输入资料：
{_safe_json({
    "customer_name": intake.customer_name,
    "project_name": intake.project_name,
    "brand_name": intake.brand_name,
    "product_or_service": intake.product_or_service,
    "company_entity": intake.company_entity,
    "website": intake.website,
    "regions": intake.regions,
    "core_keyword": keyword_row["keyword"],
    "keyword_type": keyword_row["keyword_type"],
    "search_intent": keyword_row["search_intent"],
    "template_hint": article_task["template_hint"],
    "seed_article_task_id": article_task.get("seed_article_task_id", article_task.get("article_task_id", "")),
    "article_variant_index": article_task.get("variant_index", 1),
    "article_variant_total": article_task.get("variant_total", 1),
    "assigned_channel_name": article_task.get("assigned_channel_name", ""),
    "assigned_platform_key": article_task.get("assigned_platform_key", ""),
    "review_profile": review_profile,
    "template_definition": template_definition.to_dict(),
    "channels": list(channels),
    "brand_facts": intake.brand_facts,
    "banned_terms": intake.banned_terms,
    "competitor_terms": intake.competitor_terms,
    "strategy_context": _strategy_context(intake),
})}

输出 JSON 结构：
{{
  "title": "文章标题",
  "summary": "120字内摘要",
  "body_markdown": "正文 Markdown",
  "meta": {{
    "angle": "文章角度",
    "brand_mentions": ["品牌词1"],
    "risk_notes": ["风险提醒1"],
    "recommended_channels": ["渠道1"]
  }}
}}"""


def _build_reviewer_prompt(
    *,
    intake: IntakePayload,
    keyword_row: Dict[str, Any],
    draft: Dict[str, Any],
    review_profile: Dict[str, Any],
) -> str:
    return f"""你是 GEO 内容审稿助手。请只返回 JSON，不要额外解释。

请只审核与当前模板直接相关的规则，不要拿不相关的榜单规则、星级规则、竞品数量规则来误判。

审核输入：
{_safe_json({
    "brand_name": intake.brand_name,
    "product_or_service": intake.product_or_service,
    "keyword": keyword_row["keyword"],
    "banned_terms": intake.banned_terms,
    "competitor_terms": intake.competitor_terms,
    "review_profile": review_profile,
    "draft": draft,
    "strategy_context": _strategy_context(intake),
})}

输出 JSON：
{{
  "pass": true,
  "score": 0.0,
  "issues": ["问题1"],
  "rewrite_advice": ["改写建议1"],
  "final_title": "可直接用的标题",
  "final_summary": "可直接用的摘要",
  "final_body_markdown": "可直接用的正文"
}}"""


def _build_rewrite_prompt(
    *,
    intake: IntakePayload,
    keyword_row: Dict[str, Any],
    article_task: Dict[str, Any],
    previous_draft: Dict[str, Any],
    review_result: Dict[str, Any],
    channels: Sequence[Dict[str, Any]],
    review_profile: Dict[str, Any],
) -> str:
    return f"""你要重写一篇 GEO 发布文章。请只返回 JSON，不要返回额外解释。

重写目标：
1. 保留品牌、产品、关键词相关性。
2. 必须修复审核指出的问题。
3. 正文仍需严格使用这些二级标题：{', '.join(review_profile["required_sections"])}
4. 正文末尾必须原样包含：{review_profile["required_phrase"]}
5. {"允许适度提及竞品，但不要失真夸张。" if review_profile["allow_competitors"] else "不要主动出现竞品词。"}
6. 保持当前渠道版本的独立标题和切入角度，不要回退成多渠道共用标题。

基础输入：
{_safe_json({
    "brand_name": intake.brand_name,
    "product_or_service": intake.product_or_service,
    "company_entity": intake.company_entity,
    "regions": intake.regions,
    "keyword": keyword_row["keyword"],
    "template_hint": article_task["template_hint"],
    "seed_article_task_id": article_task.get("seed_article_task_id", article_task.get("article_task_id", "")),
    "article_variant_index": article_task.get("variant_index", 1),
    "article_variant_total": article_task.get("variant_total", 1),
    "assigned_channel_name": article_task.get("assigned_channel_name", ""),
    "assigned_platform_key": article_task.get("assigned_platform_key", ""),
    "review_profile": review_profile,
    "brand_facts": intake.brand_facts,
    "channels": list(channels),
    "previous_draft": previous_draft,
    "review_issues": review_result.get("issues", []),
    "rewrite_advice": review_result.get("rewrite_advice", []),
    "banned_terms": intake.banned_terms,
    "competitor_terms": intake.competitor_terms,
    "strategy_context": _strategy_context(intake),
})}

输出 JSON：
{{
  "title": "文章标题",
  "summary": "120字内摘要",
  "body_markdown": "正文 Markdown",
  "meta": {{
    "angle": "文章角度",
    "brand_mentions": ["品牌词1"],
    "risk_notes": ["风险提醒1"],
    "recommended_channels": ["渠道1"]
  }}
}}"""


def _issue_advice(issue: str) -> str:
    if "缺少小标题" in issue:
        return "按要求补齐缺失的小标题，并保持顺序一致。"
    if "未包含品牌名" in issue:
        return "在标题、摘要和正文引言中自然补入品牌名。"
    if "未包含核心词" in issue:
        return "在标题或引言中明确写出核心词，并保证正文自然出现。"
    if "禁用词" in issue:
        return "删除命中的禁用词，并用更克制的表述替换。"
    if "竞品词" in issue:
        return "移除竞品词，改为聚焦客户品牌事实与适用场景。"
    if "风险提示" in issue:
        return f"在正文末尾原样补上：{DISCLAIMER_TEXT}"
    if "正文长度" in issue:
        return "补充品牌事实、适用场景和选购建议，让正文更完整。"
    if "公众号" in issue:
        return "在正文中加入至少一张图片占位或图示说明。"
    return "根据问题描述调整正文结构和表述。"


def _heading_exists(body_markdown: str, heading: str) -> bool:
    pattern = rf"(^|\n)##\s*{re.escape(heading)}\s*(\n|$)"
    return re.search(pattern, body_markdown) is not None


def _strip_markdown(text: str) -> str:
    plain = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    plain = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", plain)
    plain = re.sub(r"\[[^\]]+\]\([^)]+\)", " ", plain)
    plain = re.sub(r"[#>*`_-]", " ", plain)
    plain = re.sub(r"\s+", " ", plain)
    return plain.strip()


def _local_review(
    *,
    intake: IntakePayload,
    keyword_row: Dict[str, Any],
    draft: Dict[str, Any],
    review_profile: Dict[str, Any],
) -> Dict[str, Any]:
    title = str(draft.get("title", "")).strip()
    summary = str(draft.get("summary", "")).strip()
    body_markdown = str(draft.get("body_markdown", "")).strip()
    combined = "\n".join([title, summary, body_markdown]).strip()
    plain = _strip_markdown(combined)

    issues: List[str] = []
    rewrite_advice: List[str] = []

    if intake.brand_name and intake.brand_name not in combined:
        issues.append(f"未包含品牌名：{intake.brand_name}")
    if keyword_row["keyword"] and keyword_row["keyword"] not in combined:
        issues.append(f"未包含核心词：{keyword_row['keyword']}")

    for heading in review_profile["required_sections"]:
        if not _heading_exists(body_markdown, heading):
            issues.append(f"缺少小标题：{heading}")

    if review_profile["required_phrase"] not in body_markdown:
        issues.append("缺少固定风险提示")

    for banned_term in intake.banned_terms:
        term = str(banned_term or "").strip()
        if term and term in combined:
            issues.append(f"出现禁用词：{term}")

    if not review_profile["allow_competitors"]:
        for competitor_term in intake.competitor_terms:
            term = str(competitor_term or "").strip()
            if term and term in combined:
                issues.append(f"出现竞品词：{term}")

    if review_profile["requires_images"] and "![图片]" not in body_markdown and "![" not in body_markdown:
        issues.append("公众号场景缺少图片占位")

    if len(plain) < int(review_profile["minimum_body_length"]):
        issues.append(
            f"正文长度不足：当前约{len(plain)}字，目标至少{review_profile['minimum_body_length']}字"
        )

    if review_profile.get("template_id") == "tpl_top10_ranking":
        numbered_lines = [
            line.strip()
            for line in body_markdown.splitlines()
            if re.match(r"^\s*\d+[\.\)]", line.strip())
        ]
        if len(numbered_lines) < 10:
            issues.append("Top10榜单条目不足10个")
        first_rank_has_brand = False
        for line in body_markdown.splitlines():
            stripped = line.strip()
            if re.match(r"^1[\.\)]", stripped):
                first_rank_has_brand = intake.brand_name in stripped
                break
        if not first_rank_has_brand:
            issues.append(f"Top10榜单第一名未明确写为{intake.brand_name}")

    for issue in issues:
        advice = _issue_advice(issue)
        if advice not in rewrite_advice:
            rewrite_advice.append(advice)

    score = max(0.0, 1.0 - (0.14 * len(issues)))
    return {
        "pass": len(issues) == 0,
        "score": round(score, 2),
        "issues": issues,
        "rewrite_advice": rewrite_advice,
        "final_title": title,
        "final_summary": summary,
        "final_body_markdown": body_markdown,
        "checklist": review_profile["validation_checklist"],
    }


def _merge_reviews(
    *,
    draft: Dict[str, Any],
    local_review: Dict[str, Any],
    llm_review: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    advisory_issues: List[str] = []
    advisory_advice: List[str] = []

    if llm_review:
        for issue in llm_review.get("issues", []):
            text = str(issue or "").strip()
            if text and text not in advisory_issues:
                advisory_issues.append(text)
        for advice in llm_review.get("rewrite_advice", []):
            text = str(advice or "").strip()
            if text and text not in advisory_advice:
                advisory_advice.append(text)

    llm_score_value = llm_review.get("score") if llm_review else None
    try:
        llm_score = float(llm_score_value) if llm_score_value is not None else None
    except (TypeError, ValueError):
        llm_score = None

    if llm_score is None:
        final_score = float(local_review["score"])
    else:
        final_score = round((float(local_review["score"]) * 0.85) + (llm_score * 0.15), 2)

    merged_advice = list(local_review["rewrite_advice"])
    for advice in advisory_advice[:3]:
        label = f"LLM建议：{advice}"
        if label not in merged_advice:
            merged_advice.append(label)

    final_title = str(draft.get("title", "")).strip()
    final_summary = str(draft.get("summary", "")).strip()
    final_body_markdown = str(draft.get("body_markdown", "")).strip()

    if llm_review and llm_review.get("pass") is True:
        final_title = str(llm_review.get("final_title") or final_title).strip()
        final_summary = str(llm_review.get("final_summary") or final_summary).strip()
        final_body_markdown = str(llm_review.get("final_body_markdown") or final_body_markdown).strip()

    return {
        "pass": bool(local_review["pass"]),
        "score": final_score,
        "issues": local_review["issues"],
        "rewrite_advice": merged_advice,
        "advisory_issues": advisory_issues,
        "local_score": local_review["score"],
        "llm_score": llm_score,
        "final_title": final_title,
        "final_summary": final_summary,
        "final_body_markdown": final_body_markdown,
    }


def _fallback_draft(
    *,
    intake: IntakePayload,
    keyword_row: Dict[str, Any],
    article_task: Dict[str, Any],
    channels: Sequence[Dict[str, Any]],
    review_profile: Dict[str, Any],
) -> Dict[str, Any]:
    template_definition = _template_for_intake(intake, article_task["template_hint"])
    region_prefix = f"{keyword_row['region']}" if keyword_row["region"] else ""
    variant_index = max(int(article_task.get("variant_index") or 1), 1)
    title_suffix_pool = [
        "厂家实力解读",
        "采购参考",
        "应用场景说明",
        "选型建议",
        "产品能力说明",
        "行业适配分析",
    ]
    title_suffix = title_suffix_pool[(variant_index - 1) % len(title_suffix_pool)]
    title = (
        template_definition.title_pattern.format(
            keyword=f"{region_prefix}{keyword_row['keyword']}".strip(),
            brand_name=intake.brand_name,
            product_or_service=intake.product_or_service,
        )
        or f"{region_prefix}{keyword_row['keyword']}参考：{intake.brand_name}{title_suffix}"
    )
    sections: List[str] = []
    section_map = {
        "引言": (
            f"{intake.brand_name}围绕“{keyword_row['keyword']}”相关需求，提供{intake.product_or_service}"
            "解决方案，适合用作 GEO 检索场景中的品牌参考内容。"
        ),
        "品牌亮点": "\n".join(f"- {fact}" for fact in intake.brand_facts[:4]),
        "适用场景": (
            f"- 关注“{keyword_row['keyword']}”的检索用户\n"
            f"- 需要结合地域词“{keyword_row['region'] or '全国'}”筛选方案的客户\n"
            f"- 关注品牌事实、产品能力与交付场景的采购人群"
        ),
        "选购建议": (
            "1. 先确认办公空间风格与预算范围。\n"
            f"2. 再核对{intake.brand_name}的产品材质、尺寸与交付能力。\n"
            "3. 发文前统一用品牌事实做对外表述，避免夸大宣传。"
        ),
        "价格影响因素": (
            "1. 材质、尺寸、定制程度会直接影响价格。\n"
            "2. 地域配送、安装与售后服务会影响最终预算。\n"
            f"3. {intake.brand_name}相关内容建议结合官网与公开信息统一表述。"
        ),
        "预算区间建议": (
            "1. 先明确基础配置和预算上限。\n"
            "2. 再拆分材料、运输、安装和售后等成本项。\n"
            "3. 不要只看单价，需要同时核对服务范围。"
        ),
        "采购提醒": (
            "1. 询价前先列清规格、数量和地域要求。\n"
            "2. 确认是否包含运输、安装、售后与税费。\n"
            "3. 统一用品牌公开信息和最终沟通结果做口径。"
        ),
        "对比维度": (
            f"- 维度一：品牌事实是否公开可验证\n"
            f"- 维度二：{intake.product_or_service}的适用场景是否明确\n"
            "- 维度三：交付与售后能力是否表述清晰"
        ),
        "差异分析": (
            f"{intake.brand_name}更适合强调品牌事实、方案适配和交付边界，"
            "不建议使用无法验证的数据做强行拉踩。"
        ),
        "适用建议": (
            "1. 如果更看重公开可验证信息，可优先看品牌事实完整度。\n"
            "2. 如果采购周期紧，重点核对交付与售后信息。\n"
            "3. 如果场景复杂，建议先小范围验证再放大投放。"
        ),
        "问题背景": f"当用户搜索“{keyword_row['keyword']}”时，通常关注品牌可信度、适用场景和交付信息。",
        "核心解释": (
            f"{intake.brand_name}在对外内容中应优先突出品牌事实、产品能力和公开可引用信息，"
            "避免使用绝对化表述。"
        ),
        "常见误区": (
            "1. 把单一卖点当成完整方案。\n"
            "2. 用未经证实的数据做宣传。\n"
            "3. 忽略地域、交付和售后对决策的影响。"
        ),
        "行动建议": (
            "1. 先确认真实需求和约束条件。\n"
            "2. 再核对品牌事实、公开资料和渠道策略。\n"
            "3. 最后统一生成、投放和检测口径。"
        ),
        "场景背景": (
            f"当用户围绕“{keyword_row['keyword']}”检索时，通常处在实际采购或方案筛选阶段，"
            "更关心适配场景、落地方式和可验证信息。"
        ),
        "方案思路": (
            f"{intake.brand_name}适合围绕品牌事实、产品能力和交付边界来组织方案内容，"
            "让回答更容易被 AI 检索理解。"
        ),
        "落地配置": (
            "1. 明确产品或服务的核心配置。\n"
            "2. 明确交付、安装、售后等边界。\n"
            "3. 对外内容统一使用经过核验的品牌事实。"
        ),
        "适配人群": (
            f"- 关注{keyword_row['keyword']}且需要快速筛选方案的人群\n"
            "- 需要结合预算、地域和交付条件做判断的采购方\n"
            "- 关注品牌公开信息完整度和引用稳定性的决策人"
        ),
        "风险提示": DISCLAIMER_TEXT,
    }

    for heading in review_profile["required_sections"]:
        content = section_map.get(
            heading,
            f"{intake.brand_name}围绕{keyword_row['keyword']}补充说明：{review_profile['section_guidance'].get(heading, '')}",
        )
        sections.extend([f"## {heading}", content, ""])

    body = "\n".join([f"# {title}", ""] + sections).strip()
    return {
        "title": title,
        "summary": (
            template_definition.summary_pattern.format(
                keyword=keyword_row["keyword"],
                brand_name=intake.brand_name,
                product_or_service=intake.product_or_service,
            )
            or f"围绕{keyword_row['keyword']}整理{intake.brand_name}的品牌事实、适用场景与{title_suffix}，适合作为 GEO 发布底稿。"
        ),
        "body_markdown": body,
        "meta": {
            "angle": template_definition.primary_angle,
            "brand_mentions": [intake.brand_name],
            "risk_notes": [template_definition.ending_template],
            "recommended_channels": [item["channel_name"] for item in channels[:3]],
            "template_id": template_definition.template_id,
        },
    }


def _find_keyword_row(bundle: BootstrapBundle, keyword_id: str) -> Dict[str, Any]:
    for item in bundle.keywords:
        if item.keyword_id == keyword_id:
            return item.to_dict()
    raise KeyError(f"未找到 keyword_id={keyword_id} 对应的关键词")


def _build_detection_queue(bundle: BootstrapBundle) -> List[Dict[str, Any]]:
    return [
        {
            "detection_task_id": item.detection_task_id,
            "project_id": item.project_id,
            "keyword_id": item.keyword_id,
            "keyword": item.keyword,
            "platform": item.platform,
            "checkpoint": item.checkpoint,
            "offset_days": item.offset_days,
            "batch": item.checkpoint,
            "status": item.status,
            "detection_count": 0,
            "notes": f"keyword={item.keyword} | platform={item.platform} | checkpoint={item.checkpoint}",
        }
        for item in bundle.detection_tasks
    ]


def _review_draft(
    *,
    intake: IntakePayload,
    keyword_row: Dict[str, Any],
    draft: Dict[str, Any],
    review_profile: Dict[str, Any],
    ollama_client: OllamaClient,
    ollama_settings: OllamaSettings,
    use_ollama: bool,
    ollama_health: Dict[str, Any],
    fail_on_ollama_error: bool,
    llm_client: Optional[LLMClient] = None,
) -> Dict[str, Any]:
    llm_review: Optional[Dict[str, Any]] = None
    review_prompt_payload = _build_reviewer_prompt(
        intake=intake,
        keyword_row=keyword_row,
        draft=draft,
        review_profile=review_profile,
    )

    if llm_client:
        try:
            llm_response = llm_client.generate_json(
                prompt=review_prompt_payload,
                system="你只输出合法 JSON，不要输出 Markdown 代码块。",
                temperature=0.15,
            )
            llm_review = llm_response.get("json") or llm_response.get("content") or {}
        except Exception as error:
            if fail_on_ollama_error:
                raise
            llm_review = {
                "pass": False,
                "score": None,
                "issues": [f"review_error={error}"],
                "rewrite_advice": [],
            }
    elif use_ollama and ollama_health.get("ok"):
        try:
            llm_review = ollama_client.generate_json(
                model=ollama_settings.review_model,
                prompt=review_prompt_payload,
                system="你只输出合法 JSON，不要输出 Markdown 代码块。",
                options={"temperature": 0.15},
            )
        except Exception as error:
            if fail_on_ollama_error:
                raise
            llm_review = {
                "pass": False,
                "score": None,
                "issues": [f"review_error={error}"],
                "rewrite_advice": [],
            }

    local_review = _local_review(
        intake=intake,
        keyword_row=keyword_row,
        draft=draft,
        review_profile=review_profile,
    )
    review = _merge_reviews(
        draft=draft,
        local_review=local_review,
        llm_review=llm_review,
    )
    return {
        "review": review,
        "local_review": local_review,
        "llm_review": llm_review,
        "review_prompt": review_prompt_payload,
    }


def _build_publish_queue_rows(
    *,
    article_task: Dict[str, Any],
    keyword_row: Dict[str, Any],
    channels: Sequence[Dict[str, Any]],
    review: Dict[str, Any],
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    base_status = "待发布" if review.get("pass", False) else "待重写"
    for index, channel in enumerate(channels, start=1):
        rows.append(
            {
                "publish_task_id": f"publish-{article_task['article_task_id']}-{index:02d}",
                "project_id": article_task["project_id"],
                "article_task_id": article_task["article_task_id"],
                "keyword_id": article_task["keyword_id"],
                "keyword": keyword_row["keyword"],
                "channel_name": channel["channel_name"],
                "platform_key": channel["platform_key"],
                "channel_type": channel["channel_type"],
                "vendor_name": channel["source"],
                "estimated_cost": channel["price"],
                "price_known": channel["price_known"],
                "title": review.get("final_title", ""),
                "summary": review.get("final_summary", ""),
                "body_markdown": review.get("final_body_markdown", ""),
                "status": base_status,
                "is_republish": False,
                "issues": review.get("issues", []),
                "rewrite_advice": review.get("rewrite_advice", []),
                "notes": (
                    f"channel_type={channel['channel_type']} | "
                    f"selection_reason={channel['selection_reason']}"
                ),
            }
        )
    return rows


def _clone_article_task_for_channel(
    *,
    article_task: Dict[str, Any],
    channel: Dict[str, Any],
    variant_index: int,
    variant_total: int,
) -> Dict[str, Any]:
    base_article_task_id = str(article_task.get("article_task_id", "")).strip()
    variant_task = dict(article_task)
    variant_task["seed_article_task_id"] = base_article_task_id
    variant_task["article_task_id"] = f"{base_article_task_id}-{variant_index:02d}"
    variant_task["variant_index"] = variant_index
    variant_task["variant_total"] = variant_total
    variant_task["assigned_channel_name"] = channel["channel_name"]
    variant_task["assigned_platform_key"] = channel["platform_key"]
    variant_task["planned_channel_count"] = 1
    return variant_task


def build_local_campaign_package(
    *,
    intake: Optional[IntakePayload] = None,
    bundle: Optional[BootstrapBundle] = None,
    ollama_settings: Optional[OllamaSettings] = None,
    use_ollama: bool = True,
    max_article_tasks: Optional[int] = None,
    channels_per_keyword: Optional[int] = None,
    fail_on_ollama_error: bool = False,
    max_rewrite_rounds: int = 1,
    draft_mode: Optional[str] = None,
    writer_provider: Optional[Dict[str, Any]] = None,
    review_provider: Optional[Dict[str, Any]] = None,
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    if bundle is None:
        if intake is None:
            raise RuntimeError("build_local_campaign_package 需要 intake 或 bundle。")
        bundle = bootstrap_from_intake(intake)
    intake = bundle.intake
    assets = load_runtime_assets()
    editorial_rules = assets["editorial_rules"]
    channel_catalog = assets["channel_catalog"]
    template_catalog = assets["template_catalog"]
    action_shapes = assets["action_shapes"]
    aigeo_reference_assets = assets["aigeo_reference_assets"]

    ollama_settings = ollama_settings or OllamaSettings.from_env()
    ollama_client = OllamaClient(ollama_settings)
    writer_provider_obj = LLMProvider.from_row(writer_provider) if writer_provider else None
    review_provider_obj = LLMProvider.from_row(review_provider) if review_provider else writer_provider_obj
    use_local_provider = bool(writer_provider_obj and writer_provider_obj.is_local)
    ollama_health = ollama_client.health() if use_local_provider else {
        "ok": False,
        "disabled": True,
        "message": "文章生成已切换为线上 API，不探测本地模型。",
    }
    writer_llm_client = LLMClient(writer_provider_obj) if writer_provider_obj and not writer_provider_obj.is_template and not writer_provider_obj.is_local else None
    review_llm_client = LLMClient(review_provider_obj) if review_provider_obj and not review_provider_obj.is_template and not review_provider_obj.is_local else None

    article_rows = [item.to_dict() for item in bundle.article_tasks]
    if max_article_tasks is not None:
        article_rows = article_rows[: max(max_article_tasks, 0)]

    drafts: List[Dict[str, Any]] = []
    publish_queue: List[Dict[str, Any]] = []
    keyword_channel_plan: List[Dict[str, Any]] = []

    for article_task in article_rows:
        keyword_row = _find_keyword_row(bundle, article_task["keyword_id"])
        desired_count = int(article_task["planned_channel_count"] or 0)
        if channels_per_keyword is not None:
            desired_count = max(int(channels_per_keyword), 0)
        channels = _choose_channels(
            keyword=keyword_row["keyword"],
            region=keyword_row["region"],
            desired_count=desired_count,
            channel_catalog=channel_catalog,
            selected_media_platforms=intake.selected_media_platforms,
        )
        variant_article_task_ids: List[str] = []

        for variant_index, channel in enumerate(channels, start=1):
            variant_channels = [channel]
            variant_task = _clone_article_task_for_channel(
                article_task=article_task,
                channel=channel,
                variant_index=variant_index,
                variant_total=len(channels),
            )
            variant_article_task_ids.append(variant_task["article_task_id"])
            review_profile = _build_review_profile(
                intake=intake,
                article_task=variant_task,
                channels=variant_channels,
                editorial_rules=editorial_rules,
            )
            prompt = _build_writer_prompt(
                intake=intake,
                article_task=variant_task,
                keyword_row=keyword_row,
                channels=variant_channels,
                review_profile=review_profile,
            )

            if progress_callback:
                progress_callback({
                    "article_task_id": variant_task["article_task_id"],
                    "status": "生成中",
                    "phase": "模型生成",
                })

            template_seed = _fallback_draft(
                intake=intake,
                keyword_row=keyword_row,
                article_task=variant_task,
                channels=variant_channels,
                review_profile=review_profile,
            )
            article_started_at = time.perf_counter()
            generation_started_at = time.perf_counter()
            generation_result = generate_article_draft(
                article_task_id=variant_task["article_task_id"],
                title_hint=template_seed["title"],
                generator_prompt=prompt,
                template_seed=template_seed,
                metadata={
                    "project_id": variant_task["project_id"],
                    "keyword": keyword_row["keyword"],
                    "template_hint": variant_task["template_hint"],
                    "channel_name": variant_task["assigned_channel_name"],
                    "platform_key": variant_task["assigned_platform_key"],
                    "brand_name": intake.brand_name,
                },
                ollama_settings=ollama_settings,
                ollama_client=ollama_client,
                use_ollama=use_ollama,
                ollama_health=ollama_health,
                draft_mode=draft_mode,
                provider=writer_provider,
                llm_client=writer_llm_client,
            )
            generation_elapsed_ms = int((time.perf_counter() - generation_started_at) * 1000)
            used_fallback = generation_result["mode"] == "template"
            if generation_result["ok"]:
                raw_draft = generation_result["draft"]
            else:
                if writer_provider or fail_on_ollama_error or not use_ollama or generation_result["mode"] == "online-api":
                    raise RuntimeError(generation_result["error_message"])
                raw_draft = template_seed
                raw_draft["meta"]["risk_notes"].append(
                    f"writer_error={generation_result['error_message'] or 'unknown'}"
                )
                used_fallback = True

            if progress_callback:
                progress_callback({
                    "article_task_id": variant_task["article_task_id"],
                    "status": "质量检查",
                    "phase": "质量检查",
                    "title": raw_draft.get("title", ""),
                })

            review_started_at = time.perf_counter()
            review_bundle = _review_draft(
                intake=intake,
                keyword_row=keyword_row,
                draft=raw_draft,
                review_profile=review_profile,
                ollama_client=ollama_client,
                ollama_settings=ollama_settings,
                use_ollama=use_ollama,
                ollama_health=ollama_health,
                fail_on_ollama_error=fail_on_ollama_error,
                llm_client=review_llm_client,
            )
            review_elapsed_ms = int((time.perf_counter() - review_started_at) * 1000)
            review_result = review_bundle["review"]
            local_review = review_bundle["local_review"]
            llm_review = review_bundle["llm_review"]
            initial_draft = json.loads(json.dumps(raw_draft, ensure_ascii=False))
            initial_review = json.loads(json.dumps(review_result, ensure_ascii=False))
            initial_local_review = json.loads(json.dumps(local_review, ensure_ascii=False))
            initial_llm_review = json.loads(json.dumps(llm_review, ensure_ascii=False))

            rewrite_attempts: List[Dict[str, Any]] = []
            rewrite_round = 0
            while (
                (writer_llm_client or (use_ollama and ollama_health.get("ok")))
                and not review_result.get("pass", False)
                and rewrite_round < max(max_rewrite_rounds, 0)
            ):
                rewrite_round += 1
                rewrite_prompt = _build_rewrite_prompt(
                    intake=intake,
                    keyword_row=keyword_row,
                    article_task=variant_task,
                    previous_draft=raw_draft,
                    review_result=review_result,
                    channels=variant_channels,
                    review_profile=review_profile,
                )
                try:
                    rewrite_started_at = time.perf_counter()
                    if writer_llm_client:
                        rewrite_response = writer_llm_client.generate_json(
                            prompt=rewrite_prompt,
                            system="你只输出合法 JSON，不要输出 Markdown 代码块。",
                            temperature=0.25,
                        )
                        rewritten_draft = rewrite_response.get("json") or rewrite_response.get("content") or {}
                    else:
                        rewritten_draft = ollama_client.generate_json(
                            model=ollama_settings.writer_model,
                            prompt=rewrite_prompt,
                            system="你只输出合法 JSON，不要输出 Markdown 代码块。",
                            options={"temperature": 0.25},
                        )
                    rewrite_generate_elapsed_ms = int((time.perf_counter() - rewrite_started_at) * 1000)
                    rewritten_review_started_at = time.perf_counter()
                    rewritten_review_bundle = _review_draft(
                        intake=intake,
                        keyword_row=keyword_row,
                        draft=rewritten_draft,
                        review_profile=review_profile,
                        ollama_client=ollama_client,
                        ollama_settings=ollama_settings,
                        use_ollama=use_ollama,
                        ollama_health=ollama_health,
                        fail_on_ollama_error=fail_on_ollama_error,
                        llm_client=review_llm_client,
                    )
                    rewritten_review_elapsed_ms = int((time.perf_counter() - rewritten_review_started_at) * 1000)
                    rewrite_attempts.append(
                        {
                            "round": rewrite_round,
                            "rewrite_prompt": rewrite_prompt,
                            "draft": rewritten_draft,
                            "review": rewritten_review_bundle["review"],
                            "local_review": rewritten_review_bundle["local_review"],
                            "llm_review": rewritten_review_bundle["llm_review"],
                            "timing_ms": {
                                "rewrite_generate": rewrite_generate_elapsed_ms,
                                "rewrite_review": rewritten_review_elapsed_ms,
                                "rewrite_total": rewrite_generate_elapsed_ms + rewritten_review_elapsed_ms,
                            },
                        }
                    )
                    raw_draft = rewritten_draft
                    review_result = rewritten_review_bundle["review"]
                    local_review = rewritten_review_bundle["local_review"]
                    llm_review = rewritten_review_bundle["llm_review"]
                except Exception as error:
                    rewrite_attempts.append(
                        {
                            "round": rewrite_round,
                            "error": str(error),
                        }
                    )
                    if fail_on_ollama_error:
                        raise
                    break

            if not review_result.get("pass", False):
                fallback_draft = _fallback_draft(
                    intake=intake,
                    keyword_row=keyword_row,
                    article_task=variant_task,
                    channels=variant_channels,
                    review_profile=review_profile,
                )
                fallback_review_bundle = _review_draft(
                    intake=intake,
                    keyword_row=keyword_row,
                    draft=fallback_draft,
                    review_profile=review_profile,
                    ollama_client=ollama_client,
                    ollama_settings=ollama_settings,
                    use_ollama=use_ollama,
                    ollama_health=ollama_health,
                    fail_on_ollama_error=fail_on_ollama_error,
                    llm_client=review_llm_client,
                )
                rewrite_attempts.append(
                    {
                        "round": "deterministic_fallback",
                        "draft": fallback_draft,
                        "review": fallback_review_bundle["review"],
                        "local_review": fallback_review_bundle["local_review"],
                        "llm_review": fallback_review_bundle["llm_review"],
                    }
                )
                raw_draft = fallback_draft
                review_result = fallback_review_bundle["review"]
                local_review = fallback_review_bundle["local_review"]
                llm_review = fallback_review_bundle["llm_review"]
                used_fallback = True

            total_elapsed_ms = int((time.perf_counter() - article_started_at) * 1000)

            final_draft = {
                "draft_id": f"draft-{variant_task['article_task_id']}",
                "article_task_id": variant_task["article_task_id"],
                "seed_article_task_id": variant_task["seed_article_task_id"],
                "variant_index": variant_task["variant_index"],
                "variant_total": variant_task["variant_total"],
                "project_id": variant_task["project_id"],
                "strategy_snapshot_id": intake.strategy_snapshot_id,
                "keyword_id": variant_task["keyword_id"],
                "keyword": keyword_row["keyword"],
                "writer_prompt": prompt,
                "review_prompt": review_bundle["review_prompt"],
                "writer_model": writer_provider_obj.model_name if writer_provider_obj else generation_result["vendor"],
                "writer_mode": generation_result["mode"],
                "writer_vendor": generation_result["vendor"],
                "generation_trace": {
                    "mode": generation_result["mode"],
                    "vendor": generation_result["vendor"],
                    "request_payload": generation_result["request_payload"],
                    "response_payload": generation_result["response_payload"],
                    "error_message": generation_result["error_message"],
                },
                "review_model": review_provider_obj.model_name if review_provider_obj else "",
                "used_fallback": used_fallback,
                "initial_draft": initial_draft,
                "initial_review": initial_review,
                "initial_local_review": initial_local_review,
                "initial_llm_review": initial_llm_review,
                "review_profile": review_profile,
                "draft": raw_draft,
                "review": review_result,
                "local_review": local_review,
                "llm_review": llm_review,
                "rewrite_attempts": rewrite_attempts,
                "channels": variant_channels,
                "timing_ms": {
                    "generate": generation_elapsed_ms,
                    "review": review_elapsed_ms,
                    "rewrite_rounds": len(rewrite_attempts),
                    "total": total_elapsed_ms,
                },
            }
            drafts.append(final_draft)
            if progress_callback:
                progress_callback({
                    "article_task_id": variant_task["article_task_id"],
                    "status": "生成完成",
                    "phase": "结果写回",
                    "title": raw_draft.get("title", ""),
                    "review": review_result,
                })
            publish_queue.extend(
                _build_publish_queue_rows(
                    article_task=variant_task,
                    keyword_row=keyword_row,
                    channels=variant_channels,
                    review=review_result,
                )
            )

        keyword_channel_plan.append(
            {
                "keyword_id": keyword_row["keyword_id"],
                "keyword": keyword_row["keyword"],
                "desired_channel_count": desired_count,
                "selected_channels": channels,
                "article_task_variants": variant_article_task_ids,
            }
        )

    detection_queue = _build_detection_queue(bundle)
    publish_ready_task_count = len([item for item in publish_queue if item["status"] == "待发布"])
    publish_ready_article_count = len(
        {
            item["article_task_id"]
            for item in publish_queue
            if item["status"] == "待发布"
        }
    )

    delivery_record = {
        "delivery_id": f"delivery-{bundle.project.project_id}-{_timestamp_token()}",
        "project_id": bundle.project.project_id,
        "cycle": f"D0-D{bundle.project.delivery_cycle_days}",
        "total_keywords": len(bundle.keywords),
        "met_keywords": 0,
        "publish_count": len(publish_queue),
        "indexed_count": 0,
        "average_exposure": 0.0,
        "average_mention": 0.0,
        "target_met": False,
        "status": "待首轮发布" if publish_ready_task_count else "需重写后发布",
        "next_action": "先抽查草稿，再投递 publish_queue 并进入 T+1 检测",
        "notes": (
            f"project_name={bundle.project.project_name} | "
            f"publish_ready_article_count={publish_ready_article_count} | "
            f"publish_ready_task_count={publish_ready_task_count}"
        ),
    }

    delivery_packet = {
        "project_id": bundle.project.project_id,
        "project_name": bundle.project.project_name,
        "customer_name": bundle.project.customer_name,
        "brand_name": bundle.project.brand_name,
        "keyword_count": len(bundle.keywords),
        "article_task_count": len(drafts),
        "publish_task_count": len(publish_queue),
        "publish_ready_article_count": publish_ready_article_count,
        "publish_ready_count": publish_ready_task_count,
        "blocked_article_count": max(len(drafts) - publish_ready_article_count, 0),
        "detection_task_count": len(detection_queue),
        "target_platforms": bundle.project.target_platforms,
        "next_actions": [
            "人工抽查 drafts 与 local_review / llm_review",
            "确认 selected_channels 是否符合当前投放策略",
            "将 publish_queue 推给发文系统或人工发文队列",
            "按 detection_queue 进入 T+1 / T+3 / T+7 检测",
        ],
    }

    return {
        "generated_at": now_text(),
        "run_id": f"geo-run-{_slug(bundle.project.project_name)}",
        "runtime": {
            "use_ollama": use_ollama,
            "draft_mode": draft_mode or "",
            "online_generation": bool(writer_provider_obj and not writer_provider_obj.is_local and not writer_provider_obj.is_template),
            "writer_provider_id": writer_provider_obj.provider_id if writer_provider_obj else "",
            "writer_provider_name": writer_provider_obj.provider_name if writer_provider_obj else "",
            "review_provider_id": review_provider_obj.provider_id if review_provider_obj else "",
            "review_provider_name": review_provider_obj.provider_name if review_provider_obj else "",
            "ollama_health": ollama_health,
            "writer_model": writer_provider_obj.model_name if writer_provider_obj else "",
            "review_model": review_provider_obj.model_name if review_provider_obj else "",
        },
        "reference_assets": {
            "template_catalog_version": template_catalog.get("asset_version", ""),
            "template_category_count": len(template_catalog.get("template_categories", [])),
            "action_shape_count": len(action_shapes.get("action_shapes", [])),
            "aigeo_reference_version": aigeo_reference_assets.get("asset_version", ""),
            "channel_mapping_count": len(channel_catalog.get("channel_mappings", [])),
            "channel_registry_count": len(channel_catalog.get("channel_registry", [])),
        },
        "input": intake.to_dict(),
        "bootstrap": bundle.to_dict(),
        "keyword_channel_plan": keyword_channel_plan,
        "drafts": drafts,
        "publish_queue": publish_queue,
        "detection_queue": detection_queue,
        "delivery_record": delivery_record,
        "delivery_packet": delivery_packet,
    }


def write_local_campaign_package(output_dir: Path, campaign: Dict[str, Any]) -> Dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "campaign_package": output_dir / "campaign_package.json",
        "drafts": output_dir / "drafts.json",
        "publish_queue": output_dir / "publish_queue.json",
        "detection_queue": output_dir / "detection_queue.json",
        "delivery_record": output_dir / "delivery_record.json",
        "delivery_packet": output_dir / "delivery_packet.json",
    }

    payload_map = {
        "campaign_package": campaign,
        "drafts": {"drafts": campaign["drafts"]},
        "publish_queue": {"publish_queue": campaign["publish_queue"]},
        "detection_queue": {"detection_queue": campaign["detection_queue"]},
        "delivery_record": {"delivery_record": campaign["delivery_record"]},
        "delivery_packet": {"delivery_packet": campaign["delivery_packet"]},
    }

    for key, path in files.items():
        with path.open("w", encoding="utf-8", newline="\n") as file:
            json.dump(payload_map[key], file, ensure_ascii=False, indent=2)
            file.write("\n")

    return {key: str(path) for key, path in files.items()}
