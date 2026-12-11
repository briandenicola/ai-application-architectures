import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import demo


class DemoTests(unittest.TestCase):
    def test_rejects_failed_empty_and_nonassistant_responses(self):
        for response in (
            {"status": "failed", "output": []},
            {"status": "completed", "output": []},
            {"status": "completed", "output": [{
                "type": "message", "role": "user",
                "content": [{"type": "output_text", "text": "not the answer"}],
            }]},
        ):
            with self.subTest(response=response), self.assertRaises(RuntimeError):
                demo.response_text(response)

    def test_extracts_only_assistant_text(self):
        self.assertEqual(demo.response_text({
            "status": "completed",
            "output": [{"type": "message", "role": "assistant", "content": [
                {"type": "output_text", "text": "17 units"},
            ]}],
        }), "17 units")

    def test_failed_response_with_text_is_rejected(self):
        with self.assertRaises(RuntimeError):
            demo.response_text({
                "status": "failed",
                "output": [{"type": "message", "role": "assistant", "content": [
                    {"type": "output_text", "text": "partial answer"},
                ]}],
            })

    def test_active_version_with_wrong_image_is_rejected(self):
        client = Mock()
        client.get.return_value.json.return_value = {
            "status": "active",
            "definition": {"container_configuration": {"image": "wrong"}},
        }
        with self.assertRaisesRegex(RuntimeError, "image digest"):
            demo.wait_version(client, "agent", "1", "expected")

    def test_failed_version_does_not_wait(self):
        client = Mock()
        client.get.return_value.json.return_value = {"status": "failed"}
        with patch.object(demo.time, "sleep") as sleep:
            with self.assertRaisesRegex(RuntimeError, "cannot serve"):
                demo.wait_version(client, "agent", "1", "expected")
            sleep.assert_not_called()

    def test_invocation_pins_version_and_rejects_wrong_session(self):
        client = Mock()
        client.post.return_value.json.return_value = {
            "agent_session_id": "wrong",
            "status": "completed",
            "output": [{"type": "message", "role": "assistant", "content": [
                {"type": "output_text", "text": "17 units"},
            ]}],
        }
        with self.assertRaisesRegex(RuntimeError, "requested session"):
            demo.ask(client, "agent", "42", "Inventory?")
        session = client.post.call_args_list[0].kwargs["json"]
        request = client.post.call_args_list[1].kwargs["json"]
        self.assertEqual(session["version_indicator"]["agent_version"], "42")
        self.assertEqual(session["agent_session_id"], request["agent_session_id"])
