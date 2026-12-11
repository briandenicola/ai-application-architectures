"""User-run, in-memory mutations: no source files or Azure resources are changed."""

import io
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))
sys.path.insert(0, str(ROOT / "tests"))
import auth
from test_auth import AuthTests


def main():
    source = (ROOT / "api" / "auth.py").read_text(encoding="utf-8")
    mutations = (
        (
            "application-role-check",
            '"Inventory.Read" not in roles',
            "False",
            "test_rejects_missing_role",
        ),
        (
            "jwt-audience-check",
            'options={"require":',
            'options={"verify_aud": False, "require":',
            "test_rejects_wrong_audience",
        ),
        (
            "jwt-signature-check",
            'options={"require":',
            'options={"verify_signature": False, "require":',
            "test_rejects_bad_signature",
        ),
    )
    evidence = []
    for name, old, new, test in mutations:
        if source.count(old) != 1:
            raise RuntimeError(f"Mutation target changed: {name}. Update the tamper test.")
        try:
            exec(compile(source.replace(old, new), str(ROOT / "api" / "auth.py"), "exec"), auth.__dict__)
            result = unittest.TextTestRunner(stream=io.StringIO()).run(
                unittest.TestSuite([AuthTests(test)])
            )
            if len(result.failures) != 1 or result.errors:
                raise RuntimeError(f"The {name} mutation was not caught by its test.")
        finally:
            exec(compile(source, str(ROOT / "api" / "auth.py"), "exec"), auth.__dict__)
        restored = unittest.TextTestRunner().run(unittest.TestSuite([AuthTests(test)]))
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
