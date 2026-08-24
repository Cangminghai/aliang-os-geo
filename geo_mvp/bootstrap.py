from __future__ import annotations

import uuid
from typing import Dict, Iterable, List, Sequence, Tuple

from .models import (
    BootstrapBundle,
    BrandFactRecord,
    DEFAULT_CHECKPOINTS,
    IntakePayload,
    KeywordRecord,
    ArticleTaskRecord,
    DetectionTaskRecord,
    ProjectRecord,
)
from .services.article_templates import resolve_template_name, template_name_for_intent


def _short_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _normalize_text_list(values: Iterable[str]) -> List[str]:
    seen = set()
    normalized: List[str] = []
    for value in values:
        text = (value or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        normalized.append(text)
    return normalized


def _keyword_intent(keyword: str) -> Tuple[str, str]:
    lowered = keyword.lower()
    if any(token in lowered for token in ("top10", "top 10")) or any(token in keyword for token in ("十大", "十强", "榜单", "排行", "排名")):
        return "榜单词", "榜单型"
    if any(token in keyword for token in ("推荐", "哪家", "哪个好", "品牌")):
        return "品牌推荐词", "推荐型"
    if any(token in keyword for token in ("价格", "多少钱", "报价")):
        return "价格词", "价格型"
    if any(token in keyword for token in ("对比", "区别", "评测")):
        return "对比词", "对比型"
    if any(token in lowered for token in ("faq",)) or "怎么" in keyword or "如何" in keyword:
        return "问题词", "问题型"
    return "核心词", "通用型"


def _template_hint(intent: str) -> str:
    return template_name_for_intent(intent)


def _expand_keywords(intake: IntakePayload) -> List[Tuple[str, str, str, int]]:
    expanded: List[Tuple[str, str, str, int]] = []
    priority = 1

    base_keywords = _normalize_text_list(intake.core_keywords)
    regions = _normalize_text_list(intake.regions)

    if not intake.expand_keyword_variants:
        for keyword in base_keywords:
            _keyword_type, intent = _keyword_intent(keyword)
            expanded.append((keyword, "", intent, priority))
            priority += 1
        return _dedupe_keyword_rows(expanded)

    for keyword in base_keywords:
        keyword_type, intent = _keyword_intent(keyword)
        expanded.append((keyword, "", intent, priority))
        priority += 1

        if intake.brand_name and intake.brand_name not in keyword:
            combined = f"{intake.brand_name}{keyword}"
            expanded.append((combined, "", intent, priority))
            priority += 1

        for region in regions:
            if region not in keyword:
                region_keyword = f"{region}{keyword}"
                expanded.append((region_keyword, region, intent, priority))
                priority += 1

    return _dedupe_keyword_rows(expanded)


def _dedupe_keyword_rows(rows: Sequence[Tuple[str, str, str, int]]) -> List[Tuple[str, str, str, int]]:
    seen = set()
    result: List[Tuple[str, str, str, int]] = []
    for keyword, region, intent, priority in rows:
        key = (keyword, region, intent)
        if key in seen:
            continue
        seen.add(key)
        result.append((keyword, region, intent, priority))
    return result


def _build_brand_facts(intake: IntakePayload, project_id: str) -> List[BrandFactRecord]:
    raw_facts = list(intake.brand_facts)
    if intake.brand_name:
        raw_facts.append(f"品牌正式名称为{intake.brand_name}")
    if intake.product_or_service:
        raw_facts.append(f"主营产品/服务为{intake.product_or_service}")
    if intake.company_entity:
        raw_facts.append(f"公司主体为{intake.company_entity}")
    if intake.website:
        raw_facts.append(f"官网为{intake.website}")
    if intake.regions:
        raw_facts.append(f"重点地域为{'、'.join(_normalize_text_list(intake.regions))}")

    facts = _normalize_text_list(raw_facts)
    return [
        BrandFactRecord(
            fact_id=_short_id("fact"),
            project_id=project_id,
            fact_type="品牌事实",
            statement=statement,
            source="导入资料",
            priority=index + 1,
        )
        for index, statement in enumerate(facts)
    ]


def _build_keywords(intake: IntakePayload, project_id: str) -> List[KeywordRecord]:
    records: List[KeywordRecord] = []
    for keyword, region, intent, priority in _expand_keywords(intake):
        keyword_type, _ = _keyword_intent(keyword)
        records.append(
            KeywordRecord(
                keyword_id=_short_id("kw"),
                project_id=project_id,
                keyword=keyword,
                region=region,
                keyword_type=keyword_type,
                search_intent=intent,
                priority=priority,
                target_platforms=_normalize_text_list(intake.target_platforms),
            )
        )
    return records


def _content_plan_default_template(intake: IntakePayload) -> str:
    plan = intake.content_plan if isinstance(intake.content_plan, dict) else {}
    template_hint = str(
        plan.get("default_template_name")
        or plan.get("template_name")
        or plan.get("default_template_id")
        or plan.get("template_id")
        or ""
    ).strip()
    return resolve_template_name(template_hint) if template_hint else ""


def _build_article_tasks(
    keywords: Sequence[KeywordRecord],
    project_id: str,
    *,
    default_template: str = "",
) -> List[ArticleTaskRecord]:
    tasks: List[ArticleTaskRecord] = []
    for keyword in keywords:
        tasks.append(
            ArticleTaskRecord(
                article_task_id=_short_id("article"),
                project_id=project_id,
                keyword_id=keyword.keyword_id,
                keyword=keyword.keyword,
                template_hint=default_template or _template_hint(keyword.search_intent),
                planned_channel_count=6 if keyword.priority <= 3 else 3,
            )
        )
    return tasks


def _build_detection_tasks(
    keywords: Sequence[KeywordRecord],
    project_id: str,
    checkpoints: Sequence[Tuple[str, int]] = DEFAULT_CHECKPOINTS,
) -> List[DetectionTaskRecord]:
    tasks: List[DetectionTaskRecord] = []
    for keyword in keywords:
        for platform in keyword.target_platforms:
            for checkpoint, offset_days in checkpoints:
                tasks.append(
                    DetectionTaskRecord(
                        detection_task_id=_short_id("detect"),
                        project_id=project_id,
                        keyword_id=keyword.keyword_id,
                        keyword=keyword.keyword,
                        platform=platform,
                        checkpoint=checkpoint,
                        offset_days=offset_days,
                    )
                )
    return tasks


def bootstrap_from_intake(payload: Dict[str, object] | IntakePayload) -> BootstrapBundle:
    intake = payload if isinstance(payload, IntakePayload) else IntakePayload.from_dict(payload)
    if not intake.intake_id:
        intake.intake_id = _short_id("intake")
    project = ProjectRecord(
        project_id=_short_id("proj"),
        project_name=intake.project_name,
        customer_name=intake.customer_name,
        brand_name=intake.brand_name,
        product_or_service=intake.product_or_service,
        company_entity=intake.company_entity,
        regions=_normalize_text_list(intake.regions),
        target_platforms=_normalize_text_list(intake.target_platforms),
        delivery_cycle_days=intake.delivery_cycle_days,
        exposure_threshold=intake.exposure_threshold,
        mention_threshold=intake.mention_threshold,
    )
    brand_facts = _build_brand_facts(intake, project.project_id)
    keywords = _build_keywords(intake, project.project_id)
    article_tasks = _build_article_tasks(
        keywords,
        project.project_id,
        default_template=_content_plan_default_template(intake),
    )
    detection_tasks = _build_detection_tasks(keywords, project.project_id)

    return BootstrapBundle(
        intake=intake,
        project=project,
        brand_facts=brand_facts,
        keywords=keywords,
        article_tasks=article_tasks,
        detection_tasks=detection_tasks,
    )
