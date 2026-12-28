"""Foundation smoke tests using the Python standard library."""

import json
import unittest
from unittest.mock import patch

from app.api.health import health_check
from app.api.v1.router import api_v1_root
from app.core.config import Settings
from app.main import app


class BackendFoundationTests(unittest.TestCase):
    """Verify routing, configuration parsing, and health endpoint contracts."""

    def test_routes_are_registered(self) -> None:
        paths = set(app.openapi()["paths"].keys())
        self.assertIn("/api/health", paths)
        self.assertIn("/api/v1/", paths)

    def test_api_v1_root_metadata(self) -> None:
        result = api_v1_root()
        self.assertEqual(result, {"version": "v1", "status": "ready"})

    def test_health_endpoint_when_database_connected(self) -> None:
        with patch(
            "app.services.health.check_database_connection",
            return_value=(True, None),
        ):
            response = health_check()
        self.assertEqual(response.status_code, 200)
        payload = json.loads(response.body.decode("utf-8"))
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["database"]["status"], "connected")

    def test_health_endpoint_when_database_unavailable(self) -> None:
        with patch(
            "app.services.health.check_database_connection",
            return_value=(False, "OperationalError"),
        ):
            response = health_check()
        self.assertEqual(response.status_code, 503)
        payload = json.loads(response.body.decode("utf-8"))
        self.assertEqual(payload["status"], "degraded")
        self.assertEqual(payload["database"]["status"], "unavailable")
        self.assertEqual(payload["database"]["error_type"], "OperationalError")

    def test_cors_origins_csv_parsing(self) -> None:
        settings = Settings(
            cors_origins="http://localhost:5173, http://127.0.0.1:5173"
        )
        self.assertEqual(
            settings.cors_origins,
            ["http://localhost:5173", "http://127.0.0.1:5173"],
        )


if __name__ == "__main__":
    unittest.main()
