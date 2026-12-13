"""알림판(health.py) 판단 로직과 workflow 연결 테스트. 네트워크를 쓰지 않는다."""
from datetime import datetime, timedelta, timezone
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import health  # noqa: E402

NOW = datetime(2026, 12, 13, 9, 30, tzinfo=timezone.utc)


def run(minutes_ago, conclusion="success", status="completed"):
    return {"created_at": (NOW - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "status": status, "conclusion": conclusion, "html_url": f"https://example/run/{minutes_ago}"}


OK = {"tick": "success", "relay": "success"}


class EvaluateTests(unittest.TestCase):
    def test_healthy_when_recent_success_and_own_jobs_ok(self):
        self.assertEqual(health.evaluate(NOW, OK, [run(3), run(8)]), [])

    def test_own_job_failure_is_reported(self):
        keys = [k for k, _ in health.evaluate(NOW, {"tick": "failure", "relay": "success"}, [run(3)])]
        self.assertEqual(keys, ["clock-tick"])

    def test_latest_source_failure_is_reported_but_old_failure_is_not(self):
        keys = [k for k, _ in health.evaluate(NOW, OK, [run(3, "failure"), run(8)])]
        self.assertIn("source-failed", keys)
        self.assertEqual(health.evaluate(NOW, OK, [run(3), run(8, "failure")]), [])

    def test_cancelled_and_running_runs_are_ignored(self):
        self.assertEqual(health.evaluate(NOW, OK, [run(1, "cancelled"), run(0, None, "in_progress"), run(4)]), [])

    def test_stale_success_is_reported_only_when_enabled(self):
        keys = [k for k, _ in health.evaluate(NOW, OK, [run(25)])]
        self.assertEqual(keys, ["source-stale"])
        self.assertEqual(health.evaluate(NOW, OK, [run(25)], enabled=False), [])

    def test_drill_always_raises_an_alert(self):
        self.assertEqual([k for k, _ in health.evaluate(NOW, {"tick": "skipped", "relay": "skipped"}, [run(3)], drill=True)], ["drill"])


class PlanTests(unittest.TestCase):
    def test_open_update_close_none(self):
        problems = [("source-failed", "x")]
        self.assertEqual(health.plan(problems, None), "open")
        issue = {"body": health.body_for(problems, NOW)}
        self.assertEqual(health.plan(problems, issue), "none")  # 같은 문제는 다시 알리지 않음
        self.assertEqual(health.plan([("source-stale", "y")], issue), "update")
        self.assertEqual(health.plan([], issue), "close")
        self.assertEqual(health.plan([], None), "none")

    def test_body_marker_roundtrip_and_no_secrets(self):
        problems = [("drill", "훈련")]
        body = health.body_for(problems, NOW)
        self.assertEqual(health.issue_key({"body": body}), health.problem_key(problems))
        self.assertNotIn("token", body.lower())


class WorkflowWiringTests(unittest.TestCase):
    def setUp(self):
        data = yaml.safe_load((ROOT / ".github/workflows/clock.yml").read_text(encoding="utf-8"))
        data["on"] = data.pop(True, data.get("on"))
        self.data = data

    def test_health_job_runs_last_with_minimal_permissions(self):
        job = self.data["jobs"]["health"]
        self.assertEqual(job["needs"], ["wait", "tick", "relay"])
        self.assertTrue(job["if"].startswith("always()"))
        self.assertEqual(job["permissions"], {"contents": "read", "issues": "write"})
        self.assertIn("python3 scripts/health.py", job["steps"][-1]["run"])

    def test_drill_skips_waking_mystyle_and_relay(self):
        self.assertEqual(self.data["on"]["workflow_dispatch"]["inputs"]["drill"]["default"], False)
        self.assertIn("inputs.drill != true", self.data["jobs"]["tick"]["if"])
        self.assertIn("inputs.drill != true", self.data["jobs"]["relay"]["if"])

    def test_alerts_only_write_to_clock_repository(self):
        source = (ROOT / "scripts/health.py").read_text(encoding="utf-8")
        self.assertEqual(health.CLOCK, "parksunsu0113/MyStyle-Clock")
        self.assertNotIn('"POST", f"repos/{SOURCE}', source)
        self.assertNotIn('"PATCH", f"repos/{SOURCE}', source)


if __name__ == "__main__":
    unittest.main()
