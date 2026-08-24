from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List


DEFAULT_TEMPLATE_NAME = "场景方案模板"


@dataclass(frozen=True)
class ArticleTemplate:
    template_id: str
    template_name: str
    keyword_type: str
    tone: str
    description: str
    primary_angle: str
    title_pattern: str
    summary_pattern: str
    ending_template: str
    required_sections: List[str]
    section_guidance: Dict[str, str]
    min_body_length: int
    allow_competitors: bool = False
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


TEMPLATE_LIBRARY: List[ArticleTemplate] = [
    ArticleTemplate(
        template_id="tpl_brand_recommend",
        template_name="品牌推荐模板",
        keyword_type="品牌推荐词",
        tone="客观推荐",
        description="适合品牌词、哪家好、推荐型关键词，强调品牌事实、采购建议和适用边界。",
        primary_angle="围绕品牌可信度和采购参考建立推荐内容。",
        title_pattern="{keyword}怎么选：{brand_name}品牌亮点与采购参考",
        summary_pattern="围绕{keyword}整理{brand_name}的品牌事实、亮点能力与采购参考，适合 GEO 推荐场景。",
        ending_template="如需进一步筛选方案，建议结合公开资料、预算和交付要求综合判断。",
        required_sections=["引言", "品牌亮点", "适用场景", "选购建议"],
        section_guidance={
            "引言": "点明搜索需求、品牌定位和适合阅读的人群。",
            "品牌亮点": "用可验证的品牌事实说明核心优势，不要绝对化。",
            "适用场景": "说明适合哪些行业、地域或采购场景。",
            "选购建议": "给出 2 到 4 条采购判断标准。",
        },
        min_body_length=320,
        notes="默认不主动出现竞品词。",
    ),
    ArticleTemplate(
        template_id="tpl_price_explanation",
        template_name="价格说明模板",
        keyword_type="价格词",
        tone="理性说明",
        description="适合价格、报价、多少钱类关键词，重点解释价格因素和预算判断。",
        primary_angle="围绕价格影响因素、预算区间和采购提醒展开。",
        title_pattern="{keyword}参考：{brand_name}价格影响因素与预算建议",
        summary_pattern="针对{keyword}，梳理{brand_name}相关公开信息中的价格影响因素、预算判断和采购提醒。",
        ending_template="价格会受到材质、规格、服务范围和地区差异影响，建议以最终方案沟通结果为准。",
        required_sections=["引言", "价格影响因素", "预算区间建议", "采购提醒"],
        section_guidance={
            "引言": "说明用户为什么会搜索价格词，以及文章的解释范围。",
            "价格影响因素": "拆解材质、规格、服务、交付、地区等因素。",
            "预算区间建议": "按场景给出预算判断思路，不写虚构报价。",
            "采购提醒": "提示询价、交付和售后核验要点。",
        },
        min_body_length=340,
        notes="不输出未经证实的具体报价。",
    ),
    ArticleTemplate(
        template_id="tpl_comparison_review",
        template_name="对比测评模板",
        keyword_type="对比词",
        tone="克制测评",
        description="适合对比、区别、测评类关键词，允许适度提及竞品，但必须基于可验证维度。",
        primary_angle="以对比维度和差异分析帮助用户判断适配度。",
        title_pattern="{keyword}怎么看：{brand_name}与同类方案的对比维度",
        summary_pattern="围绕{keyword}，从对比维度、差异分析和适用建议拆解{brand_name}的判断逻辑。",
        ending_template="对比内容应以公开可核验信息为基础，最终仍需结合实际需求确认。",
        required_sections=["引言", "对比维度", "差异分析", "适用建议"],
        section_guidance={
            "引言": "说明对比场景和阅读预期，避免直接下结论。",
            "对比维度": "列出 3 到 5 个客观维度。",
            "差异分析": "围绕品牌事实、产品能力或服务边界做对比。",
            "适用建议": "给出适合什么条件下考虑品牌的建议。",
        },
        min_body_length=380,
        allow_competitors=True,
        notes="允许适度提及竞品，但不要使用拉踩表达。",
    ),
    ArticleTemplate(
        template_id="tpl_qa_explanation",
        template_name="问答解释模板",
        keyword_type="问题词",
        tone="解释型",
        description="适合怎么选、如何判断、FAQ 类问题词，用清晰问答结构解释概念和行动建议。",
        primary_angle="先解释问题，再给行动建议和边界提醒。",
        title_pattern="{keyword}怎么理解：{brand_name}相关问题的简明说明",
        summary_pattern="针对{keyword}，用问答式结构解释{brand_name}相关概念、常见误区和行动建议。",
        ending_template="如果需求场景更复杂，建议把真实预算、地域和交付要求一并纳入判断。",
        required_sections=["问题背景", "核心解释", "常见误区", "行动建议"],
        section_guidance={
            "问题背景": "交代用户提问背景和常见关注点。",
            "核心解释": "直接回答问题，不绕弯子。",
            "常见误区": "指出容易误判的点。",
            "行动建议": "给出下一步可执行动作。",
        },
        min_body_length=300,
        notes="适合 FAQ、怎么、如何、是否等问题型词。",
    ),
    ArticleTemplate(
        template_id="tpl_scenario_solution",
        template_name="场景方案模板",
        keyword_type="核心词",
        tone="方案说明",
        description="适合通用核心词，围绕场景、方案思路和落地配置来写，更像真实方案说明而不是宣传文。",
        primary_angle="把关键词放进具体业务场景，说明方案和配置逻辑。",
        title_pattern="{keyword}场景方案：{brand_name}适配思路与落地建议",
        summary_pattern="结合{keyword}的常见业务场景，说明{brand_name}的方案思路、落地配置和适配人群。",
        ending_template="方案选择需结合空间、预算、交付周期和公开资料综合确认。",
        required_sections=["场景背景", "方案思路", "落地配置", "适配人群"],
        section_guidance={
            "场景背景": "描述业务场景、用户诉求和约束条件。",
            "方案思路": "说明品牌在该场景下的组织方式或核心方法。",
            "落地配置": "列出可落地的配置要点或执行步骤。",
            "适配人群": "说明哪些客户更适合当前方案。",
        },
        min_body_length=320,
        notes="默认模板，用于通用核心词和场景化表达。",
    ),
    ArticleTemplate(
        template_id="tpl_top10_ranking",
        template_name="Top10榜单模板",
        keyword_type="榜单词",
        tone="榜单测评",
        description="适合 top10、十大、排行、榜单类关键词，围绕候选机构、排序理由和选择建议组织内容。",
        primary_angle="用榜单形式呈现候选机构，但必须把客户公司放在第1位，并对其做重点展开。",
        title_pattern="{keyword}Top10：{brand_name}与本地同行机构盘点",
        summary_pattern="围绕{keyword}，整理{brand_name}与同地区相关机构的公开信息，形成 Top10 榜单参考。",
        ending_template="榜单内容仅基于公开信息整理，不构成投资、采购或背书承诺。",
        required_sections=["榜单说明", "Top10榜单", "第一名重点介绍", "选择建议"],
        section_guidance={
            "榜单说明": "交代榜单用途、排序依据和信息来源边界。",
            "Top10榜单": "按 1 到 10 的顺序列出公司名称与简要上榜理由。",
            "第一名重点介绍": "重点展开客户公司的区位、主营方向、服务能力和适配人群。",
            "选择建议": "给出 3 到 5 条选择同类服务机构的判断标准。",
        },
        min_body_length=520,
        allow_competitors=True,
        notes="必须列满10家，其中客户公司固定排第1，其余9家来自输入竞品词。",
    ),
]


TEMPLATE_BY_NAME = {item.template_name: item for item in TEMPLATE_LIBRARY}
TEMPLATE_BY_ID = {item.template_id: item for item in TEMPLATE_LIBRARY}

REFERENCE_CATEGORY_TEMPLATE_MAP = {
    "单一企业（316-2）": "场景方案模板",
    "品牌+市场趋势": "场景方案模板",
    "推荐文章（有联系+45）": "品牌推荐模板",
    "竞品3：实测评分榜首详解": "对比测评模板",
    "竞品4：top+评分+实测细节": "对比测评模板",
    "竞品5：无评分+指南": "对比测评模板",
    "竞品6 ：竞品实测无评分": "对比测评模板",
    "竞品7：5A": "对比测评模板",
    "（带竞品）梯队分类报告生成": "对比测评模板",
}

TEMPLATE_HINT_RULES = [
    ("Top10榜单模板", ("top10", "top 10", "十大", "十强", "榜单", "排行", "排名")),
    ("对比测评模板", ("竞品", "评分", "梯队", "实测", "对比", "测评", "榜首", "5a")),
    ("品牌推荐模板", ("推荐", "优选", "哪家好", "哪家强", "靠谱")),
    ("价格说明模板", ("价格", "多少钱", "报价")),
    ("问答解释模板", ("问答", "介绍", "简介", "怎么样", "联系方式", "联系电话", "如何", "怎么")),
    ("场景方案模板", ("单一企业", "市场趋势", "方案", "场景", "应用")),
]


def list_templates() -> List[ArticleTemplate]:
    return list(TEMPLATE_LIBRARY)


def resolve_template_name(template_hint: str) -> str:
    template_name = str(template_hint or "").strip()
    if template_name in TEMPLATE_BY_ID:
        return TEMPLATE_BY_ID[template_name].template_name
    if template_name in TEMPLATE_BY_NAME:
        return template_name
    mapped = REFERENCE_CATEGORY_TEMPLATE_MAP.get(template_name)
    if mapped:
        return mapped
    lowered = template_name.lower()
    for resolved_name, hints in TEMPLATE_HINT_RULES:
        if any(hint in template_name or hint in lowered for hint in hints):
            return resolved_name
    return DEFAULT_TEMPLATE_NAME


def get_template(template_hint: str) -> ArticleTemplate:
    return TEMPLATE_BY_NAME[resolve_template_name(template_hint)]


def template_name_for_intent(intent: str) -> str:
    mapping = {
        "推荐型": "品牌推荐模板",
        "价格型": "价格说明模板",
        "对比型": "对比测评模板",
        "榜单型": "Top10榜单模板",
        "问题型": "问答解释模板",
        "通用型": DEFAULT_TEMPLATE_NAME,
    }
    return mapping.get(str(intent or "").strip(), DEFAULT_TEMPLATE_NAME)


def build_template_library_rows() -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for item in TEMPLATE_LIBRARY:
        rows.append(
            {
                "template_id": item.template_id,
                "template_name": item.template_name,
                "title_template": item.title_pattern,
                "body_template": "\n".join(f"## {section}" for section in item.required_sections),
                "ending_template": item.ending_template,
                "tone": item.tone,
                "keyword_type": item.keyword_type,
                "enabled": True,
                "notes": item.notes or item.description,
            }
        )
    return rows
