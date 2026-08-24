from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from geo_mvp.local_api import build_delivery_gate, build_delivery_report, create_publish_receipt, list_task_state_events
from geo_mvp.storage import GeoMvpStore


NOW = "2026-07-16 12:00:00"


def seed_project(store: GeoMvpStore) -> None:
    with store._connect() as connection:
        connection.execute(
            """
            INSERT INTO companies (
                company_id, company_name, brand_name, package_type, status,
                overall_visibility, doubao_visibility, qianwen_visibility,
                deepseek_visibility, yuanbao_visibility, baidu_visibility,
                active_project_id, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, 0, 0, 0, 0, 0, 0, ?, ?, ?)
            """,
            ("company-1", "测试公司", "测试品牌", "标准", "待发布", "project-1", NOW, NOW),
        )
        connection.execute(
            """
            INSERT INTO projects (
                project_id, company_id, run_id, project_name, customer_name,
                brand_name, product_or_service, company_entity, package_type,
                delivery_cycle_days, exposure_threshold, mention_threshold,
                status, current_stage, start_date, end_date, regions_json,
                target_platforms_json, retry_round, last_branch_key,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 30, 0.6, 0.5, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
            """,
            (
                "project-1", "company-1", "run-1", "测试项目", "测试公司",
                "测试品牌", "测试产品", "测试公司有限公司", "标准",
                "待补发", "补发", NOW, "2026-08-15 12:00:00", "[]", "[\"豆包\"]",
                "retry", NOW, NOW,
            ),
        )
        connection.execute(
            """
            INSERT INTO keywords (
                keyword_id, project_id, keyword, region, keyword_type,
                search_intent, priority, target_platforms_json, status,
                exposure_rate, mention_rate, target_met, action, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, 0.2, 0.2, 0, ?, ?, ?)
            """,
            ("keyword-1", "project-1", "测试词", "全国", "核心词", "通用型", "[\"豆包\"]", "待补发", "生成补发任务", NOW, NOW),
        )
        connection.execute(
            """
            INSERT INTO article_tasks (
                article_task_id, project_id, keyword_id, keyword, template_hint,
                planned_channel_count, actual_channel_count, generation_round,
                status, title, summary, body_markdown, review_json,
                variant_index, variant_total, used_fallback, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, 1, 1, 1, ?, ?, ?, ?, ?, 1, 1, 0, ?, ?)
            """,
            (
                "article-1", "project-1", "keyword-1", "测试词", "品牌问答解析",
                "待发布", "测试标题", "测试摘要", "测试正文", "{\"pass\": true}", NOW, NOW,
            ),
        )
        connection.execute(
            """
            INSERT INTO article_versions (
                version_id, article_task_id, version_no, version_type,
                title, summary, body_markdown, review_json, created_at
            ) VALUES (?, ?, 1, ?, ?, ?, ?, ?, ?)
            """,
            ("article-1-v01", "article-1", "final", "测试标题", "测试摘要", "测试正文", "{\"pass\": true}", NOW),
        )
        connection.execute(
            """
            INSERT INTO publish_tasks (
                publish_task_id, project_id, article_task_id, keyword_id,
                keyword, channel_name, platform_key, channel_type, vendor_name,
                estimated_cost, price_known, title, summary, body_markdown,
                status, is_republish, indexed, payload_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?, ?, ?, 0, 0, ?, ?, ?)
            """,
            (
                "publish-1", "project-1", "article-1", "keyword-1", "测试词",
                "测试媒介", "test-media", "新闻", "test", "测试标题", "测试摘要",
                "测试正文", "待发布", "{}", NOW, NOW,
            ),
        )
        connection.execute(
            """
            INSERT INTO delivery_records (
                delivery_id, project_id, cycle, total_keywords, met_keywords,
                publish_count, indexed_count, average_exposure, average_mention,
                target_met, status, next_action, snapshot_json, created_at, updated_at
            ) VALUES (?, ?, ?, 1, 0, 0, 0, 0.2, 0.2, 0, ?, ?, ?, ?, ?)
            """,
            ("delivery-1", "project-1", "2026-07", "待补发", "继续补发", "{}", NOW, NOW),
        )
        connection.commit()


class StoragePublishGateTests(unittest.TestCase):
    def test_unreviewed_article_is_not_claimed_for_publication(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
            store = GeoMvpStore(Path(temp_dir) / "test.sqlite")
            seed_project(store)

            with patch.dict(os.environ, {"GEO_PUBLISH_MODE": "mock"}, clear=False):
                result = store.publish_pending_tasks(project_id="project-1")

            self.assertEqual(0, result["processed_count"])
            self.assertEqual(1, result["blocked_count"])
            with store._connect() as connection:
                status = connection.execute(
                    "SELECT status FROM publish_tasks WHERE publish_task_id = ?", ("publish-1",)
                ).fetchone()["status"]
            self.assertEqual("待发布", status)

    def test_reviewed_and_confirmed_article_can_be_claimed(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
            store = GeoMvpStore(Path(temp_dir) / "test.sqlite")
            seed_project(store)
            store.create_article_quality_check(
                {
                    "project_id": "project-1",
                    "article_task_id": "article-1",
                    "article_version_id": "article-1-v01",
                    "check_status": "通过",
                    "score": 92,
                    "issues": [],
                    "suggestions": [],
                }
            )
            store.confirm_project_publish(project_id="project-1", article_task_ids=["article-1"], confirmed_by="tester")

            with patch.dict(os.environ, {"GEO_PUBLISH_MODE": "mock"}, clear=False):
                result = store.publish_pending_tasks(project_id="project-1")

            self.assertEqual(1, result["processed_count"])
            self.assertEqual(0, result["blocked_count"])
            with store._connect() as connection:
                row = connection.execute(
                    "SELECT status, publication_mode FROM publish_tasks WHERE publish_task_id = ?", ("publish-1",)
                ).fetchone()
            self.assertEqual("已发布", row["status"])
            self.assertEqual("mock", row["publication_mode"])

            events = list_task_state_events({"db_path": str(store.db_path), "project_id": "project-1"})
            self.assertTrue(events["events"])
            self.assertTrue(any(item["entity_id"] == "publish-1" and item["to_status"] == "已发布" for item in events["events"]))

    def test_publish_receipt_updates_publish_task_status(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
            store = GeoMvpStore(Path(temp_dir) / "receipt.sqlite")
            seed_project(store)

            result = create_publish_receipt(
                {
                    "db_path": str(store.db_path),
                    "project_id": "project-1",
                    "publish_task_id": "publish-1",
                    "publish_url": "https://example.com/articles/test",
                    "link_status": "已收录",
                    "notes": "人工核验通过",
                }
            )

            self.assertEqual("已收录", result["publish_receipt"]["link_status"])
            with store._connect() as connection:
                row = connection.execute(
                    "SELECT status, publish_url, indexed FROM publish_tasks WHERE publish_task_id = ?",
                    ("publish-1",),
                ).fetchone()
            self.assertEqual("已发布", row["status"])
            self.assertEqual("https://example.com/articles/test", row["publish_url"])
            self.assertEqual(1, row["indexed"])


class StorageDeliveryGateTests(unittest.TestCase):
    def test_rollup_uses_latest_detection_batch_only(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
            store = GeoMvpStore(Path(temp_dir) / "test.sqlite")
            seed_project(store)
            with store._connect() as connection:
                for task_id, batch, created_at in (
                    ("detect-old", "T+1-old", "2026-07-15 12:00:00"),
                    ("detect-new", "T+1-new", "2026-07-16 12:00:00"),
                ):
                    connection.execute(
                        """
                        INSERT INTO detection_tasks (
                            detection_task_id, project_id, keyword_id, keyword, platform,
                            checkpoint, offset_days, batch, status, scheduled_at,
                            created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, '已检测', ?, ?, ?)
                        """,
                        (task_id, "project-1", "keyword-1", "测试词", "豆包", "T+1", batch, created_at, created_at, created_at),
                    )
                    score = 0.9 if task_id == "detect-old" else 0.1
                    connection.execute(
                        """
                        INSERT INTO detection_results (
                            detection_result_id, project_id, detection_task_id, keyword_id,
                            platform, query, is_valid, exposure_score, mention_score,
                            overall_score, judgement, action, raw_response_json,
                            evidence_mode, detection_batch, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, '未达标', '生成补发任务', '{}', 'real', ?, ?)
                        """,
                        (f"result-{task_id}", "project-1", task_id, "keyword-1", "豆包", "测试词", score, score, score, batch, created_at),
                    )
                rollup = store._refresh_project_rollups(connection, "project-1")

            self.assertEqual(0.1, rollup["average_exposure"])
            self.assertEqual(0.1, rollup["average_mention"])

    def test_delivery_gate_reports_business_state_blockers(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
            store = GeoMvpStore(Path(temp_dir) / "test.sqlite")
            seed_project(store)

            gate = build_delivery_gate({"db_path": str(store.db_path), "project_id": "project-1"})["gate"]

            blocker_keys = {item["key"] for item in gate["blockers"]}
            self.assertIn("branch_decision", blocker_keys)
            self.assertIn("keyword_targets", blocker_keys)
            self.assertIn("publish_queue", blocker_keys)

    def test_formal_report_cannot_finalize_blocked_project(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
            store = GeoMvpStore(Path(temp_dir) / "test.sqlite")
            seed_project(store)

            with self.assertRaisesRegex(RuntimeError, "交付门禁未通过"):
                build_delivery_report(
                    {
                        "db_path": str(store.db_path),
                        "project_id": "project-1",
                        "output_dir": str(Path(temp_dir) / "report"),
                        "report_mode": "delivery",
                    }
                )

            with store._connect() as connection:
                delivery = connection.execute(
                    "SELECT status, delivery_result FROM delivery_records WHERE delivery_id = ?", ("delivery-1",)
                ).fetchone()
            self.assertNotEqual("已交付", delivery["status"])
            self.assertNotEqual("已交付", delivery["delivery_result"])


if __name__ == "__main__":
    unittest.main()
