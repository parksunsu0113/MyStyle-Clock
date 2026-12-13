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
        self.assertEqual(job["permissions"], {"contents": "read", "issues": "write", "actions": "write"})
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


class MutualWatchTests(unittest.TestCase):
    def test_clock_stopped_detection(self):
        self.assertEqual(health.clock_stopped(NOW, [run(4), run(9)]), [])
        self.assertEqual([k for k, _ in health.clock_stopped(NOW, [run(16)])], ["clock-stopped"])
        self.assertEqual([k for k, _ in health.clock_stopped(NOW, [])], ["clock-stopped"])
        self.assertEqual(health.clock_stopped(NOW, [run(60)], enabled=False), [])  # 일부러 멈춘 동안은 다시 켜지 않음

    def test_waiting_run_counts_as_alive(self):
        self.assertEqual(health.clock_stopped(NOW, [run(2, None, "waiting")]), [])

    def test_watchdog_stopped_detection(self):
        self.assertFalse(health.watchdog_stopped(NOW, [run(35)]))
        self.assertTrue(health.watchdog_stopped(NOW, [run(71)]))
        self.assertTrue(health.watchdog_stopped(NOW, []))


class WatchdogWorkflowTests(unittest.TestCase):
    def setUp(self):
        data = yaml.safe_load((ROOT / ".github/workflows/watchdog.yml").read_text(encoding="utf-8"))
        data["on"] = data.pop(True, data.get("on"))
        self.data = data

    def test_relay_waits_in_watchdog_environment(self):
        wait = self.data["jobs"]["wait"]
        self.assertEqual(wait["environment"], "watchdog-wait")
        self.assertIn("inputs.relay == true", wait["if"])
        self.assertEqual(wait["permissions"], {})

    def test_requeue_has_runaway_guard_before_dispatch(self):
        script = self.data["jobs"]["check"]["steps"][-1]["run"]
        self.assertLess(script.index("-lt 1500"), script.index("gh workflow run watchdog.yml"))
        self.assertIn("-f relay=true", script)

    def test_watchdog_permissions_and_separate_queue(self):
        self.assertEqual(self.data["jobs"]["check"]["permissions"], {"contents": "read", "actions": "write", "issues": "write"})
        self.assertEqual(self.data["concurrency"]["group"], "mystyle-watchdog")
        self.assertIn("python3 scripts/health.py watchdog", self.data["jobs"]["check"]["steps"][1]["run"])


class FakeGitHub:
    def __init__(self, clock_runs=(), watchdog_runs=(), source_runs=(), issues=()):
        self.data = {"clock.yml": list(clock_runs), "watchdog.yml": list(watchdog_runs)}
        self.source_runs, self.issues, self.calls = list(source_runs), list(issues), []

    def call(self, method, path, data=None):
        self.calls.append((method, path, data))
        if method == "GET" and "/workflows/" in path:
            return {"workflow_runs": self.data[path.split("/workflows/")[1].split("/")[0]]}
        if method == "GET" and "/actions/runs" in path:
            return {"workflow_runs": self.source_runs}
        if method == "GET" and "/issues" in path:
            return self.issues
        if method == "POST" and path.endswith("/issues"):
            self.issues.append({"number": 1, "title": data["title"], "body": data["body"], "html_url": "x"})
        return {}

    def dispatched(self):
        return [p.split("/workflows/")[1].split("/")[0] for m, p, _ in self.calls if m == "POST" and p.endswith("/dispatches")]


class MainFlowTests(unittest.TestCase):
    def test_watchdog_restarts_stopped_clock_and_opens_alert(self):
        gh = FakeGitHub(clock_runs=[run(40)])
        health.main_watchdog(gh, NOW)
        self.assertEqual(gh.dispatched(), ["clock.yml"])
        self.assertEqual(len(gh.issues), 1)
        self.assertIn("40분째", gh.issues[0]["body"])

    def test_watchdog_does_nothing_when_clock_alive_and_never_closes(self):
        problem_issue = {"number": 1, "title": health.TITLE, "body": health.body_for([("source-failed", "x")], NOW)}
        gh = FakeGitHub(clock_runs=[run(3)], issues=[problem_issue])
        health.main_watchdog(gh, NOW)
        self.assertEqual(gh.dispatched(), [])
        self.assertFalse([c for c in gh.calls if c[0] == "PATCH"])  # 닫기는 메인 시계 점검이 한다

    def test_clock_health_restarts_stopped_watchdog(self):
        import os
        from unittest.mock import patch
        gh = FakeGitHub(watchdog_runs=[run(90)], source_runs=[run(3)])
        with patch.dict(os.environ, {"TICK_RESULT": "success", "RELAY_RESULT": "success", "CLOCK_ENABLED": "true"}):
            health.main_clock(gh, NOW)
        self.assertEqual(gh.dispatched(), ["watchdog.yml"])
        self.assertEqual(gh.issues, [])

    def test_paused_clock_is_not_restarted(self):
        import os
        from unittest.mock import patch
        gh = FakeGitHub(clock_runs=[run(300)], watchdog_runs=[run(300)], source_runs=[run(300)])
        with patch.dict(os.environ, {"CLOCK_ENABLED": "false"}):
            health.main_watchdog(gh, NOW)
            health.main_clock(gh, NOW)
        self.assertEqual(gh.dispatched(), [])


if __name__ == "__main__":
    unittest.main()
