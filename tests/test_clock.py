"""MyStyle-Clock workflow 회귀 테스트 (python3 -m unittest discover -s tests).

시계의 안전 조건이 바뀌지 않았는지 확인한다.
- 릴레이 실행은 반드시 relay-wait 환경(5분 대기)을 거친다.
- MyStyle은 박경은 브랜치로만 깨우고, main·다른 브랜치를 가리키지 않는다.
- control.json enabled=false 이면 다음 tick을 예약하지 않는다.
- 권한은 필요한 job에만 최소로 준다.
"""
import json
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/clock.yml"


def load():
    text = WORKFLOW.read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    # PyYAML은 'on' 키를 True로 읽는다.
    data["on"] = data.pop(True, data.get("on"))
    return text, data


class ClockWorkflowTests(unittest.TestCase):
    def test_triggers_keep_schedule_and_relay_input(self):
        _, data = load()
        self.assertEqual(data["on"]["schedule"], [{"cron": "*/5 * * * *"}])
        relay = data["on"]["workflow_dispatch"]["inputs"]["relay"]
        self.assertEqual(relay["type"], "boolean")
        self.assertFalse(relay["default"])

    def test_single_relay_chain_via_concurrency(self):
        _, data = load()
        self.assertEqual(data["concurrency"]["group"], "${{ inputs.drill && 'mystyle-clock-drill' || 'mystyle-clock' }}")
        self.assertFalse(data["concurrency"]["cancel-in-progress"])

    def test_relay_runs_wait_in_relay_wait_environment(self):
        _, data = load()
        wait = data["jobs"]["wait"]
        self.assertEqual(wait["environment"], "relay-wait")
        self.assertIn("inputs.relay == true", wait["if"])
        self.assertEqual(wait["permissions"], {})
        self.assertIn("needs.wait.result == 'success' || needs.wait.result == 'skipped'", data["jobs"]["tick"]["if"])

    def test_relay_requeues_only_itself_and_respects_stop_switch(self):
        _, data = load()
        job = data["jobs"]["relay"]
        self.assertEqual(job["permissions"], {"contents": "read", "actions": "write"})
        script = job["steps"][0]["run"]
        self.assertIn("gh workflow run clock.yml --repo parksunsu0113/MyStyle-Clock --ref main -f relay=true", script)
        self.assertIn(".enabled == true", script)
        self.assertNotIn("MYSTYLE_DISPATCH_TOKEN", json.dumps(job))

    def test_mystyle_is_only_woken_on_park_gyeongeun_branch(self):
        text, data = load()
        tick_script = "\n".join(step.get("run", "") for step in data["jobs"]["tick"]["steps"])
        self.assertEqual(tick_script.count("--ref '박경은'"), 2)
        self.assertNotIn("--ref main", tick_script)
        self.assertNotIn("refs/heads/main", text)

    def test_workflow_default_permissions_are_read_only(self):
        _, data = load()
        self.assertEqual(data["permissions"], {"contents": "read"})

    def test_stop_switch_file_targets_park_gyeongeun(self):
        policy = json.loads((ROOT / "control.json").read_text(encoding="utf-8"))
        self.assertEqual(policy["source_repository"], "parksunsu0113/MyStyle")
        self.assertEqual(policy["source_branch"], "박경은")
        self.assertEqual(policy["controller_repository"], "parksunsu0113/MyStyle-Clock")

    def test_relay_refuses_to_requeue_when_wait_timer_did_not_apply(self):
        _, data = load()
        job = data["jobs"]["relay"]
        script = job["steps"][0]["run"]
        self.assertEqual(job["steps"][0]["env"]["RELAY"], "${{ inputs.relay }}")
        guard = script.index('-lt 240')
        self.assertLess(guard, script.index("gh workflow run clock.yml"))
        self.assertIn("exit 1", script[guard:script.index("gh workflow run clock.yml")])


if __name__ == "__main__":
    unittest.main()
