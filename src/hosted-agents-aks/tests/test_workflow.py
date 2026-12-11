import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import demo


class WorkflowTests(unittest.TestCase):
    def test_active_version_with_wrong_image_is_rejected(self):
        with patch.object(demo, "foundry", return_value={
            "status": "active",
            "definition": {"container_configuration": {"image": "wrong-image"}},
        }):
            with self.assertRaisesRegex(RuntimeError, "does not match"):
                demo.wait_version({}, "1", "expected-image")

    def test_failed_version_does_not_wait_until_timeout(self):
        with patch.object(demo, "foundry", return_value={"status": "failed"}):
            with self.assertRaisesRegex(RuntimeError, "cannot serve"):
                demo.wait_version({}, "1", "expected-image")

    def test_failed_and_empty_responses_are_not_success(self):
        for response in (
            {"status": "failed", "output": []},
            {"status": "in_progress", "output": []},
            {"status": "completed", "output": []},
        ):
            with self.subTest(response=response), self.assertRaises(RuntimeError):
                demo.response_text(response)

    def test_extracts_only_completed_assistant_text(self):
        response = {
            "status": "completed",
            "output": [
                {"type": "function_call", "name": "get_inventory"},
                {"type": "message", "content": [
                    {"type": "output_text", "text": "17 units"},
                ]},
            ],
        }
        self.assertEqual(demo.response_text(response), "17 units")

    def test_grants_role_to_agent_instance_not_project_identity(self):
        config = {
            "api_principal_id": "22222222-2222-4222-8222-222222222222",
            "api_role_id": "8194b2ef-5a9c-4c54-a017-6d3ad69da3cd",
        }
        principal = "33333333-3333-4333-8333-333333333333"
        with (
            patch.object(demo, "foundry", return_value={
                "instance_identity": {"principal_id": principal},
            }),
            patch.object(demo, "az", side_effect=[{"value": []}, {}]) as azure,
            patch.object(demo, "write_json") as write,
        ):
            demo.grant_api_access(config)
            self.assertEqual(write.call_args.args[1]["principalId"], principal)
            self.assertEqual(write.call_args.args[1]["appRoleId"], config["api_role_id"])
            self.assertIn("POST", azure.call_args.args)
