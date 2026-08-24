from __future__ import annotations

import unittest


class PublishGatePolicyTests(unittest.TestCase):
    def _evaluate(self, **overrides):
        try:
            from geo_mvp.workflow_policy import evaluate_publish_gate
        except ModuleNotFoundError:
            self.fail("geo_mvp.workflow_policy is required")

        context = {
            "article_task_id": "article-1",
            "article_version_id": "article-1-v02",
            "quality_checks": [],
            "confirmation": {},
            "require_confirmation": True,
        }
        context.update(overrides)
        return evaluate_publish_gate(context)

    def test_blocks_article_without_quality_check(self):
        gate = self._evaluate()

        self.assertFalse(gate["ready"])
        self.assertIn("quality_check", {item["key"] for item in gate["blockers"]})

    def test_blocks_failed_quality_check(self):
        gate = self._evaluate(
            quality_checks=[
                {
                    "article_task_id": "article-1",
                    "article_version_id": "article-1-v02",
                    "check_status": "待修复",
                    "checked_at": "2026-07-16 12:00:00",
                }
            ]
        )

        self.assertFalse(gate["ready"])
        self.assertIn("quality_check", {item["key"] for item in gate["blockers"]})

    def test_blocks_confirmation_for_stale_article_version(self):
        gate = self._evaluate(
            quality_checks=[
                {
                    "article_task_id": "article-1",
                    "article_version_id": "article-1-v02",
                    "check_status": "通过",
                    "checked_at": "2026-07-16 12:00:00",
                }
            ],
            confirmation={
                "confirmed": True,
                "article_versions": {"article-1": "article-1-v01"},
                "confirmed_at": "2026-07-16 12:01:00",
            },
        )

        self.assertFalse(gate["ready"])
        self.assertIn("publish_confirmation", {item["key"] for item in gate["blockers"]})

    def test_allows_current_approved_version(self):
        gate = self._evaluate(
            quality_checks=[
                {
                    "article_task_id": "article-1",
                    "article_version_id": "article-1-v02",
                    "check_status": "通过",
                    "checked_at": "2026-07-16 12:00:00",
                }
            ],
            confirmation={
                "confirmed": True,
                "article_versions": {"article-1": "article-1-v02"},
                "confirmed_at": "2026-07-16 12:01:00",
            },
        )

        self.assertTrue(gate["ready"])
        self.assertEqual([], gate["blockers"])


class DeliveryGatePolicyTests(unittest.TestCase):
    def _evaluate(self, **overrides):
        try:
            from geo_mvp.workflow_policy import evaluate_delivery_gate
        except ModuleNotFoundError:
            self.fail("geo_mvp.workflow_policy is required")

        context = {
            "branch_key": "deliver",
            "total_keywords": 2,
            "met_keywords": 2,
            "pending_publish_count": 0,
            "publishing_count": 0,
            "publish_failed_count": 0,
            "published_count": 2,
            "real_publish_count": 2,
            "valid_detection_count": 2,
            "real_valid_detection_count": 2,
            "upstream_checks": [],
        }
        context.update(overrides)
        return evaluate_delivery_gate(context)

    def test_blocks_retry_branch_even_when_environment_checks_pass(self):
        gate = self._evaluate(branch_key="retry")

        self.assertFalse(gate["ready"])
        self.assertIn("branch_decision", {item["key"] for item in gate["blockers"]})

    def test_blocks_unmet_keywords_and_pending_publish_tasks(self):
        gate = self._evaluate(total_keywords=8, met_keywords=0, pending_publish_count=4)

        blocker_keys = {item["key"] for item in gate["blockers"]}
        self.assertIn("keyword_targets", blocker_keys)
        self.assertIn("publish_queue", blocker_keys)

    def test_blocks_mock_publication_and_simulated_detection(self):
        gate = self._evaluate(real_publish_count=0, real_valid_detection_count=0)

        blocker_keys = {item["key"] for item in gate["blockers"]}
        self.assertIn("real_publication", blocker_keys)
        self.assertIn("real_detection", blocker_keys)

    def test_allows_fully_deliverable_project(self):
        gate = self._evaluate()

        self.assertTrue(gate["ready"])
        self.assertEqual([], gate["blockers"])


if __name__ == "__main__":
    unittest.main()
