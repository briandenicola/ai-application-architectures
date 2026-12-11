import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))
from inventory import InventoryTool

sys.path.insert(0, str(ROOT / "api"))
from main import app


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.authorize = patch("main.authorize", return_value="synthetic-agent-object-id")
        self.authorize.start()
        self.addCleanup(self.authorize.stop)
        self.environment = patch.dict(os.environ, {"POD_NAME": "inventory-api-test"})
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def test_returns_inventory_and_runtime_evidence(self):
        call_id = "44444444-4444-4444-8444-444444444444"
        result = self.client.get("/inventory/WIDGET-001", headers={"X-Demo-Call-Id": call_id})
        self.assertEqual(result.status_code, 200)
        payload = result.json()
        self.assertEqual(payload["quantity"], 17)
        self.assertTrue(payload["synthetic"])
        self.assertEqual(payload["call_id"], call_id)
        self.assertEqual(payload["api_pod"], "inventory-api-test")

    def test_zero_stock_is_not_missing_inventory(self):
        self.assertEqual(self.client.get("/inventory/WIDGET-002").json()["quantity"], 0)
        self.assertEqual(self.client.get("/inventory/UNKNOWN-001").status_code, 404)

    def test_rejects_invalid_log_correlation_id(self):
        self.assertEqual(
            self.client.get("/inventory/WIDGET-001", headers={"X-Demo-Call-Id": "not-a-uuid"}).status_code,
            400,
        )


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.credential = Mock()
        self.credential.get_token.return_value = SimpleNamespace(token="synthetic-test-token")
        self.tool = InventoryTool(
            self.credential, "https://10.42.1.4", "api://synthetic-inventory/.default"
        )

    def test_rejects_path_injection_before_requesting_a_token(self):
        for sku in ("../healthz", "WIDGET/001", "https://example.com", ""):
            with self.subTest(sku=sku), self.assertRaises(ValueError):
                self.tool.get_inventory(sku)
        self.credential.get_token.assert_not_called()

    def test_calls_fixed_https_endpoint_with_agent_token_and_correlation(self):
        with patch("inventory.ssl.create_default_context"), patch("inventory.httpx.Client") as factory:
            client = factory.return_value.__enter__.return_value

            def lookup(url, headers):
                self.assertEqual(url, "https://10.42.1.4/inventory/WIDGET-001")
                self.assertEqual(headers["Authorization"], "Bearer synthetic-test-token")
                response = Mock()
                response.json.return_value = {
                    "sku": "WIDGET-001", "call_id": headers["X-Demo-Call-Id"], "quantity": 17,
                }
                return response

            client.get.side_effect = lookup
            result = json.loads(self.tool.get_inventory("WIDGET-001"))
            self.assertEqual(result["quantity"], 17)
            self.credential.get_token.assert_called_once_with("api://synthetic-inventory/.default")
            self.assertFalse(factory.call_args.kwargs["follow_redirects"])

    def test_propagates_api_failure_instead_of_inventing_inventory(self):
        with patch("inventory.ssl.create_default_context"), patch("inventory.httpx.Client") as factory:
            response = factory.return_value.__enter__.return_value.get.return_value
            response.raise_for_status.side_effect = httpx.HTTPStatusError(
                "Forbidden", request=httpx.Request("GET", "https://10.42.1.4"),
                response=httpx.Response(403),
            )
            with self.assertRaises(httpx.HTTPStatusError):
                self.tool.get_inventory("WIDGET-001")

    def test_rejects_mismatched_response_evidence(self):
        with patch("inventory.ssl.create_default_context"), patch("inventory.httpx.Client") as factory:
            response = factory.return_value.__enter__.return_value.get.return_value
            response.json.return_value = {"sku": "WIDGET-001", "call_id": "wrong-request"}
            with self.assertRaisesRegex(RuntimeError, "mismatched"):
                self.tool.get_inventory("WIDGET-001")
