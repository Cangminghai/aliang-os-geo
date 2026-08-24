from __future__ import annotations

import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from geo_mvp.storage import GeoMvpStore


class FastApiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from fastapi.testclient import TestClient
            from geo_mvp.api.app import create_app
        except ModuleNotFoundError as error:  # pragma: no cover - dependency gate
            raise unittest.SkipTest(f"FastAPI dependencies unavailable: {error}")
        cls.client = TestClient(create_app())

    def test_openapi_exposes_versioned_core_routes(self):
        response = self.client.get("/api/v1/openapi.json")
        self.assertEqual(200, response.status_code)
        paths = response.json()["paths"]
        self.assertIn("/api/v1/health", paths)
        self.assertIn("/api/v1/system/status", paths)
        self.assertIn("/api/v1/projects", paths)
        self.assertIn("/api/v1/projects/{project_id}/delivery-gate", paths)

    def test_health_preserves_legacy_payload_and_request_context(self):
        with patch(
            "geo_mvp.api.app.legacy.build_health_payload",
            return_value={"ok": True, "service": "geo-local-api"},
        ):
            response = self.client.get("/api/v1/health")
        self.assertEqual(200, response.status_code)
        self.assertTrue(response.json()["ok"])
        self.assertEqual("v1", response.json()["api_version"])
        self.assertTrue(response.headers.get("X-Request-ID"))
        self.assertIn("X-Process-Time-Ms", response.headers)

    def test_react_dev_origin_is_allowed_by_default(self):
        with patch(
            "geo_mvp.api.app.legacy.build_health_payload",
            return_value={"ok": True, "service": "geo-local-api"},
        ):
            response = self.client.get(
                "/api/v1/health",
                headers={"Origin": "http://localhost:5173"},
            )
        self.assertEqual("http://localhost:5173", response.headers["Access-Control-Allow-Origin"])

    def test_validation_error_uses_stable_error_contract(self):
        response = self.client.get("/api/v1/projects?limit=0")
        self.assertEqual(422, response.status_code)
        body = response.json()
        self.assertFalse(body["ok"])
        self.assertEqual("validation_error", body["error"]["code"])
        self.assertEqual(body["error"]["request_id"], body["request_id"])

    def test_read_routes_use_default_database_when_path_is_omitted(self):
        with patch(
            "geo_mvp.api.routers.projects.legacy.list_projects",
            return_value={"ok": True, "projects": []},
        ) as list_projects:
            response = self.client.get("/api/v1/projects")
        self.assertEqual(200, response.status_code)
        self.assertTrue(response.json()["ok"])
        list_projects.assert_called_once_with({"db_path": "", "limit": 50})

    def test_real_database_snapshot_and_delivery_gate_routes(self):
        from tests.test_storage_workflow_gates import seed_project

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
            db_path = Path(temp_dir) / "api.sqlite"
            store = GeoMvpStore(db_path)
            seed_project(store)

            snapshot = self.client.get(
                "/api/v1/projects/project-1",
                params={"db_path": str(db_path)},
            )
            self.assertEqual(200, snapshot.status_code)
            self.assertEqual("project-1", snapshot.json()["snapshot"]["project"]["project_id"])
            self.assertEqual("company-1", snapshot.json()["snapshot"]["company"]["company_id"])

            with patch(
                "geo_mvp.local_api.build_system_status_payload",
                return_value={"stealth_environment": {"ok": False}},
            ):
                gate = self.client.get(
                    "/api/v1/projects/project-1/delivery-gate",
                    params={"db_path": str(db_path)},
                )
            self.assertEqual(200, gate.status_code)
            self.assertFalse(gate.json()["gate"]["ready"])
            self.assertIn("branch_decision", {item["key"] for item in gate.json()["gate"]["blockers"]})

    def test_unknown_project_uses_not_found_error_contract(self):
        with patch(
            "geo_mvp.api.routers.projects.legacy.get_project_snapshot",
            side_effect=RuntimeError("未找到 project_id=missing 对应的项目。"),
        ):
            response = self.client.get("/api/v1/projects/missing")
        self.assertEqual(404, response.status_code)
        self.assertEqual("project_not_found", response.json()["error"]["code"])

    def test_unknown_project_delivery_gate_uses_not_found_error_contract(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
            db_path = Path(temp_dir) / "empty.sqlite"
            GeoMvpStore(db_path)
            response = self.client.get(
                "/api/v1/projects/missing/delivery-gate",
                params={"db_path": str(db_path)},
            )
        self.assertEqual(404, response.status_code)
        self.assertEqual("project_not_found", response.json()["error"]["code"])


if __name__ == "__main__":
    unittest.main()
