from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List


DEFAULT_AI_PLATFORMS = ["百度", "千问", "豆包", "DeepSeek", "腾讯元宝", "Kimi"]
DEFAULT_CHECKPOINTS = [("T+1", 1), ("T+3", 3), ("T+7", 7)]


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@dataclass
class IntakePayload:
    customer_name: str
    project_name: str
    brand_name: str
    product_or_service: str
    company_entity: str
    intake_id: str = ""
    source_record_id: str = ""
    website: str = ""
    contact_name: str = ""
    contact_phone: str = ""
    regions: List[str] = field(default_factory=list)
    core_keywords: List[str] = field(default_factory=list)
    expand_keyword_variants: bool = True
    banned_terms: List[str] = field(default_factory=list)
    competitor_terms: List[str] = field(default_factory=list)
    target_platforms: List[str] = field(default_factory=lambda: DEFAULT_AI_PLATFORMS.copy())
    delivery_cycle_days: int = 30
    exposure_threshold: float = 0.6
    mention_threshold: float = 0.5
    notes: str = ""
    brand_facts: List[str] = field(default_factory=list)
    content_plan: Dict[str, Any] = field(default_factory=dict)
    optimization_directions: List[Dict[str, Any]] = field(default_factory=list)
    structured_brand_facts: List[Dict[str, Any]] = field(default_factory=list)
    competitor_profiles: List[Dict[str, Any]] = field(default_factory=list)
    selected_media_platforms: List[Dict[str, Any]] = field(default_factory=list)
    template_overrides: List[Dict[str, Any]] = field(default_factory=list)
    strategy_snapshot_id: str = ""
    regeneration_context: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "IntakePayload":
        return cls(**payload)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ProjectRecord:
    project_id: str
    project_name: str
    customer_name: str
    brand_name: str
    product_or_service: str
    company_entity: str
    regions: List[str]
    target_platforms: List[str]
    delivery_cycle_days: int
    exposure_threshold: float
    mention_threshold: float
    status: str = "待启动"
    created_at: str = field(default_factory=now_text)

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "ProjectRecord":
        return cls(**payload)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class BrandFactRecord:
    fact_id: str
    project_id: str
    fact_type: str
    statement: str
    source: str
    priority: int = 1
    status: str = "启用"
    created_at: str = field(default_factory=now_text)

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "BrandFactRecord":
        return cls(**payload)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class KeywordRecord:
    keyword_id: str
    project_id: str
    keyword: str
    region: str
    keyword_type: str
    search_intent: str
    priority: int
    target_platforms: List[str]
    status: str = "待生成"
    created_at: str = field(default_factory=now_text)

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "KeywordRecord":
        return cls(**payload)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ArticleTaskRecord:
    article_task_id: str
    project_id: str
    keyword_id: str
    keyword: str
    template_hint: str
    planned_channel_count: int
    status: str = "待生成"
    created_at: str = field(default_factory=now_text)

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "ArticleTaskRecord":
        return cls(**payload)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DetectionTaskRecord:
    detection_task_id: str
    project_id: str
    keyword_id: str
    keyword: str
    platform: str
    checkpoint: str
    offset_days: int
    status: str = "待检测"
    created_at: str = field(default_factory=now_text)

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "DetectionTaskRecord":
        return cls(**payload)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class BootstrapBundle:
    intake: IntakePayload
    project: ProjectRecord
    brand_facts: List[BrandFactRecord]
    keywords: List[KeywordRecord]
    article_tasks: List[ArticleTaskRecord]
    detection_tasks: List[DetectionTaskRecord]

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "BootstrapBundle":
        return cls(
            intake=IntakePayload.from_dict(dict(payload.get("intake", {}))),
            project=ProjectRecord.from_dict(dict(payload.get("project", {}))),
            brand_facts=[BrandFactRecord.from_dict(dict(item)) for item in payload.get("brand_facts", [])],
            keywords=[KeywordRecord.from_dict(dict(item)) for item in payload.get("keywords", [])],
            article_tasks=[ArticleTaskRecord.from_dict(dict(item)) for item in payload.get("article_tasks", [])],
            detection_tasks=[DetectionTaskRecord.from_dict(dict(item)) for item in payload.get("detection_tasks", [])],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "intake": self.intake.to_dict(),
            "project": self.project.to_dict(),
            "brand_facts": [item.to_dict() for item in self.brand_facts],
            "keywords": [item.to_dict() for item in self.keywords],
            "article_tasks": [item.to_dict() for item in self.article_tasks],
            "detection_tasks": [item.to_dict() for item in self.detection_tasks],
        }
