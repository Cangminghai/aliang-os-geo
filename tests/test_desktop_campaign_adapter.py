from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from geo_mvp.local_api import run_project_campaign
from geo_mvp.storage import GeoMvpStore


class DesktopCampaignAdapterTests(unittest.TestCase):
    def test_existing_project_campaign_keeps_project_identity(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
            db_path = Path(temp_dir) / "desktop.sqlite"
            store = GeoMvpStore(db_path)
            now = "2026-07-25 12:00:00"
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
                    ("company-desktop", "桌面公司", "桌面品牌", "标准", "待生成", "project-desktop", now, now),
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
                        "project-desktop", "company-desktop", "run-desktop", "桌面项目", "桌面公司",
                        "桌面品牌", "桌面软件", "桌面公司", "标准", "待生成", "内容生产",
                        now, "2026-08-24 12:00:00", "[]", '["豆包"]', "", now, now,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO keywords (
                        keyword_id, project_id, keyword, region, keyword_type, search_intent,
                        priority, target_platforms_json, status, exposure_rate, mention_rate,
                        target_met, action, notes, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, ?, ?, ?, ?)
                    """,
                    ("kw-desktop", "project-desktop", "桌面关键词", "", "核心词", "通用型", 1, '["豆包"]', "待检测", "待发布", "", now, now),
                )
                connection.commit()

            with patch("geo_mvp.local_api.run_local_campaign", return_value={"storage": {"project_id": "project-desktop"}}) as run:
                result = run_project_campaign({"db_path": str(db_path), "project_id": "project-desktop", "template_only": True})

            self.assertEqual("project-desktop", result["storage"]["project_id"])
            payload = run.call_args.args[0]
            self.assertEqual("project-desktop", payload["bootstrap_payload"]["project"]["project_id"])
            self.assertEqual("project-desktop", payload["project_id"])
            self.assertTrue(payload["output_dir"].endswith("desktop_runs\\project-desktop") or payload["output_dir"].endswith("desktop_runs/project-desktop"))

    def test_selected_template_is_forwarded_to_existing_project_campaign(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
            db_path = Path(temp_dir) / "desktop-template.sqlite"
            store = GeoMvpStore(db_path)
            now = "2026-07-25 12:00:00"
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
                    ("company-template", "模板公司", "模板品牌", "标准", "待生成", "project-template", now, now),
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
                        "project-template", "company-template", "run-template", "模板项目", "模板公司",
                        "模板品牌", "模板产品", "模板公司", "标准", "待生成", "内容生产",
                        now, "2026-08-24 12:00:00", "[]", '["豆包"]', "", now, now,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO keywords (
                        keyword_id, project_id, keyword, region, keyword_type, search_intent,
                        priority, target_platforms_json, status, exposure_rate, mention_rate,
                        target_met, action, notes, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, ?, ?, ?, ?)
                    """,
                    ("kw-template", "project-template", "模板关键词", "", "核心词", "通用型", 1, '["豆包"]', "待检测", "待发布", "", now, now),
                )
                connection.commit()

            with patch("geo_mvp.local_api.run_local_campaign", return_value={"storage": {"project_id": "project-template"}}) as run:
                run_project_campaign(
                    {
                        "db_path": str(db_path),
                        "project_id": "project-template",
                        "template_id": "tpl_faq_comparison",
                        "template_only": True,
                    }
                )

            payload = run.call_args.args[0]
            article_rows = payload["bootstrap_payload"]["article_tasks"]
            self.assertEqual("tpl_faq_comparison", article_rows[0]["template_hint"])


if __name__ == "__main__":
    unittest.main()
