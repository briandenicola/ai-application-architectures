"""User-run, in-memory mutations: no source files or Azure resources are changed."""

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import demo
from test_demo import DemoTests


def main():
    source = (ROOT / "demo.py").read_text(encoding="utf-8")
    mutations = (
        (
            "completed-response-check",
            'if response.get("status") != "completed":',
            "if False:",
            "test_failed_response_with_text_is_rejected",
        ),
        (
            "image-digest-check",
            'if result["definition"]["container_configuration"]["image"] != image:',
            "if False:",
            "test_active_version_with_wrong_image_is_rejected",
        ),
        (
            "pinned-session-check",
            'if result.get("agent_session_id") != session_id:',
            "if False:",
            "test_invocation_pins_version_and_rejects_wrong_session",
        ),
    )
    evidence = []
    for name, old, new, test in mutations:
        if source.count(old) != 1:
            raise RuntimeError(f"Mutation target changed: {name}. Update the tamper test.")
        try:
            exec(compile(source.replace(old, new), str(ROOT / "demo.py"), "exec"), demo.__dict__)
            with redirect_stdout(io.StringIO()):
                result = unittest.TextTestRunner(stream=io.StringIO()).run(
                    unittest.TestSuite([DemoTests(test)])
                )
            if len(result.failures) != 1 or result.errors:
                raise RuntimeError(f"The {name} mutation was not caught by its test.")
        finally:
            exec(compile(source, str(ROOT / "demo.py"), "exec"), demo.__dict__)
        restored = unittest.TextTestRunner().run(unittest.TestSuite([DemoTests(test)]))
        if not restored.wasSuccessful():
            raise RuntimeError(f"The restored {name} check did not pass.")
        evidence.append({"guard": name, "mutation_caught": True, "restored_passed": True})
    state = ROOT / ".demo"
    state.mkdir(exist_ok=True)
    (state / "tamper-log.json").write_text(json.dumps({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checks": evidence,
    }, indent=2) + "\n", encoding="utf-8")
    print("All mutations were caught and the original checks passed; see .demo/tamper-log.json.")


if __name__ == "__main__":
    main()
