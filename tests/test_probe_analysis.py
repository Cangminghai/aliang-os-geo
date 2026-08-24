import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from geo_mvp.services.detector import _normalize_platform_name
from geo_mvp.services.exposure_checker import generate_questions
from geo_mvp.services.probe_analysis import build_rule_report, inspect_source


class ProbeAnalysisTests(unittest.TestCase):
    def test_platform_aliases_are_normalized(self):
        self.assertEqual(_normalize_platform_name("豆包"), "doubao")
        self.assertEqual(_normalize_platform_name("通义千问"), "tongyi")
        self.assertEqual(_normalize_platform_name("腾讯元宝"), "yuanbao")

    def test_single_product_can_generate_diverse_question_set(self):
        questions = generate_questions(product_name="robot vacuum", core_keywords=[], question_count=20)
        self.assertEqual(len(questions), 20)
        self.assertEqual(len({item["question_text"] for item in questions}), 20)
        self.assertGreater(len({item["angle"] for item in questions}), 10)

    def test_source_features_and_rule_report_are_written(self):
        html = """
        <html><head><title>Top 10 vacuum review</title></head>
        <body><h1>Top 10</h1><table><tr><td>1</td></tr></table>
        <p>Review and buying guide.</p></body></html>
        """
        with patch("geo_mvp.services.probe_analysis._fetch_html", return_value=html):
            row = inspect_source({"url": "https://example.com/top10", "title": "Top 10 vacuum"}, platform="doubao")
            self.assertTrue(row["fetch_ok"])
            self.assertEqual(row["kind"], "ranking")
            self.assertTrue(row["has_table"])

            with tempfile.TemporaryDirectory() as directory:
                report = build_rule_report(
                    {
                        "session_id": "exp_test",
                        "company_name": "Example",
                        "product_name": "Vacuum",
                        "captures": [
                            {
                                "platform": "豆包",
                                "references": [{"url": "https://example.com/top10", "title": "Top 10 vacuum", "rank": 1}],
                            }
                        ],
                    },
                    output_dir=directory,
                )
                self.assertTrue(Path(report["rules_path"]).exists())
                self.assertEqual(report["overall"]["fetched_count"], 1)


if __name__ == "__main__":
    unittest.main()
