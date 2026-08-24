from __future__ import annotations

import unittest

from geo_mvp.models import IntakePayload


class StrategyContractTests(unittest.TestCase):
    def test_intake_preserves_structured_strategy_fields(self):
        payload = {
            "customer_name": "测试公司",
            "project_name": "测试项目",
            "brand_name": "测试品牌",
            "product_or_service": "测试产品",
            "company_entity": "测试公司有限公司",
            "optimization_directions": [
                {"object_type": "产品优化", "problem": "用户如何选择", "target": "提高推荐率", "status": "启用"}
            ],
            "structured_brand_facts": [
                {"statement": "通过行业认证", "source": "认证证书", "status": "已审核"}
            ],
            "competitor_profiles": [{"name": "竞品甲", "type": "正向竞品"}],
            "selected_media_platforms": [{"platform_id": "wechat", "platform_name": "微信公众号"}],
            "strategy_snapshot_id": "strategy-001",
        }

        intake = IntakePayload.from_dict(payload)
        serialized = intake.to_dict()

        self.assertEqual(payload["optimization_directions"], serialized["optimization_directions"])
        self.assertEqual(payload["structured_brand_facts"], serialized["structured_brand_facts"])
        self.assertEqual(payload["competitor_profiles"], serialized["competitor_profiles"])
        self.assertEqual(payload["selected_media_platforms"], serialized["selected_media_platforms"])
        self.assertEqual("strategy-001", serialized["strategy_snapshot_id"])

    def test_channel_selection_honors_explicit_media_platforms(self):
        from geo_mvp.pipeline import _choose_channels

        catalog = {
            "channel_registry": [
                {"channel_name": "平台甲账号", "platform_key": "platform-a", "channel_type": "新闻", "source": "catalog", "price": 10},
                {"channel_name": "平台乙账号", "platform_key": "platform-b", "channel_type": "公众号", "source": "catalog", "price": 20},
            ]
        }

        selected = _choose_channels(
            keyword="测试词",
            region="全国",
            desired_count=2,
            channel_catalog=catalog,
            selected_media_platforms=[{"platform_id": "platform-b"}],
        )

        self.assertEqual(["platform-b"], [item["platform_key"] for item in selected])

    def test_writer_prompt_contains_strategy_context(self):
        from geo_mvp.pipeline import _build_writer_prompt

        intake = IntakePayload(
            customer_name="测试公司",
            project_name="测试项目",
            brand_name="测试品牌",
            product_or_service="测试产品",
            company_entity="测试公司有限公司",
            optimization_directions=[
                {"object_type": "产品优化", "problem": "用户如何选择", "target": "提高推荐率", "status": "启用"}
            ],
            structured_brand_facts=[
                {"statement": "已通过认证", "source": "认证证书", "status": "已审核"}
            ],
            competitor_profiles=[{"name": "竞品甲", "type": "正向竞品"}],
            strategy_snapshot_id="strategy-001",
        )

        prompt = _build_writer_prompt(
            intake=intake,
            article_task={"template_hint": "品牌问答解析", "article_task_id": "article-1"},
            keyword_row={"keyword": "测试词", "keyword_type": "核心词", "search_intent": "通用型"},
            channels=[{"channel_name": "平台乙账号", "platform_key": "platform-b"}],
            review_profile={
                "required_sections": ["引言"],
                "required_phrase": "免责声明",
                "allow_competitors": True,
            },
        )

        self.assertIn("用户如何选择", prompt)
        self.assertIn("认证证书", prompt)
        self.assertIn("竞品甲", prompt)
        self.assertIn("strategy-001", prompt)


if __name__ == "__main__":
    unittest.main()
