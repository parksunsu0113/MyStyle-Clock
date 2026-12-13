"""MyStyle 자동화 상태 점검과 MyStyle-Clock 이슈 알림판.

시계(릴레이)는 GitHub 로봇 계정으로 실행되므로 실패해도 GitHub 기본 알림이 사람에게 가지 않는다.
그래서 매 tick 끝에서 상태를 점검하고, 문제가 있으면 이 저장소(MyStyle-Clock)에 이슈를 하나 열어
저장소 주인에게 알린다. 같은 문제는 다시 알리지 않고, 정상으로 돌아오면 '복구됨' 댓글을 남기고 닫는다.

- 판단 로직(evaluate, plan)은 네트워크 없이 테스트한다.
- 실행(main)은 GITHUB_TOKEN으로 MyStyle(공개) 실행 기록을 읽고 이 저장소 이슈만 쓴다.
- MyStyle 저장소에는 아무것도 쓰지 않는다.
"""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import sys
import urllib.request

CLOCK = "parksunsu0113/MyStyle-Clock"
SOURCE = "parksunsu0113/MyStyle"
BRANCH = "박경은"
TITLE = "[MyStyle 자동화 알림] 자동 검사에 문제가 있습니다"
MARKER = "<!-- mystyle-alert-key:"
STALE_MINUTES = 20
KST = timezone(timedelta(hours=9))


def parse_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def evaluate(now, own, runs, enabled=True, drill=False, stale_minutes=STALE_MINUTES):
    """문제 목록을 돌려준다. 각 문제는 (key, 사람이 읽는 설명)."""
    problems = []
    if drill:
        problems.append(("drill", "훈련: 알림이 실제로 오는지 확인하기 위한 가짜 실패입니다. 다음 정상 실행에서 자동으로 닫힙니다."))
    for job, result in sorted(own.items()):
        if result == "failure":
            problems.append((f"clock-{job}", f"시계의 `{job}` 단계가 실패했습니다. (MyStyle-Clock Actions 실행 기록 확인)"))
    finished = [r for r in runs if r.get("status") == "completed" and r.get("conclusion") not in ("cancelled", "skipped")]
    finished.sort(key=lambda r: r["created_at"])
    if finished and finished[-1].get("conclusion") != "success":
        last = finished[-1]
        problems.append(("source-failed", f"가장 최근 MyStyle 검사가 실패했습니다 ({last.get('conclusion')}): {last.get('html_url', '')}"))
    if enabled:
        ok = [r for r in finished if r.get("conclusion") == "success"]
        if not ok:
            problems.append(("source-stale", "성공한 MyStyle 검사 기록을 찾지 못했습니다."))
        else:
            age = now - parse_time(ok[-1]["created_at"])
            if age > timedelta(minutes=stale_minutes):
                minutes = int(age.total_seconds() // 60)
                problems.append(("source-stale", f"마지막으로 성공한 MyStyle 검사가 {minutes}분 전입니다 (기준 {stale_minutes}분)."))
    return problems


def problem_key(problems):
    return hashlib.sha256(json.dumps(sorted(k for k, _ in problems)).encode()).hexdigest()[:12] if problems else ""


def issue_key(issue):
    body = (issue or {}).get("body") or ""
    if MARKER not in body:
        return ""
    return body.split(MARKER, 1)[1].split("-->", 1)[0].strip()


def plan(problems, issue):
    """할 일: 'open' / 'update' / 'close' / 'none'."""
    if problems and not issue:
        return "open"
    if problems and issue_key(issue) != problem_key(problems):
        return "update"
    if not problems and issue:
        return "close"
    return "none"


def body_for(problems, now):
    lines = [f"MyStyle 자동화 점검에서 문제가 발견됐습니다. (확인 시각 {now.astimezone(KST):%Y-%m-%d %H:%M} KST)", ""]
    lines += [f"- {text}" for _, text in problems]
    lines += ["", "확인할 곳:",
              f"- 시계 실행 기록: https://github.com/{CLOCK}/actions",
              f"- MyStyle 검사 기록: https://github.com/{SOURCE}/actions",
              "", "문제가 해결되면 다음 점검(약 5분 뒤)에서 이 이슈가 자동으로 닫힙니다.",
              f"{MARKER} {problem_key(problems)} -->"]
    return "\n".join(lines)


class GitHub:
    def __init__(self, token):
        self.token = token

    def call(self, method, path, data=None):
        request = urllib.request.Request(
            "https://api.github.com/" + path, method=method,
            data=json.dumps(data).encode() if data is not None else None,
            headers={"Accept": "application/vnd.github+json", "Authorization": "Bearer " + self.token,
                     "User-Agent": "MyStyle-Clock-health", "Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
            return json.loads(raw) if raw else {}


def main():
    now = datetime.now(timezone.utc)
    gh = GitHub(os.environ["GH_TOKEN"])
    own = {"tick": os.environ.get("TICK_RESULT", ""), "relay": os.environ.get("RELAY_RESULT", "")}
    drill = os.environ.get("DRILL") == "true"
    enabled = os.environ.get("CLOCK_ENABLED", "true") == "true"
    branch = urllib.request.quote(BRANCH)
    runs = gh.call("GET", f"repos/{SOURCE}/actions/runs?branch={branch}&event=workflow_dispatch&per_page=10").get("workflow_runs", [])
    problems = evaluate(now, own, runs, enabled=enabled, drill=drill)
    issues = [i for i in gh.call("GET", f"repos/{CLOCK}/issues?state=open&per_page=50")
              if i.get("title") == TITLE and "pull_request" not in i]
    issue = issues[0] if issues else None
    action = plan(problems, issue)
    if action == "open":
        created = gh.call("POST", f"repos/{CLOCK}/issues", {"title": TITLE, "body": body_for(problems, now)})
        print(f"alert opened: {created.get('html_url')}")
    elif action == "update":
        gh.call("PATCH", f"repos/{CLOCK}/issues/{issue['number']}", {"body": body_for(problems, now)})
        gh.call("POST", f"repos/{CLOCK}/issues/{issue['number']}/comments",
                {"body": "상태가 바뀌었습니다:\n\n" + "\n".join(f"- {t}" for _, t in problems)})
        print(f"alert updated: {issue.get('html_url')}")
    elif action == "close":
        gh.call("POST", f"repos/{CLOCK}/issues/{issue['number']}/comments",
                {"body": f"복구됨: {now.astimezone(KST):%Y-%m-%d %H:%M} KST 점검에서 문제가 없어 자동으로 닫습니다."})
        gh.call("PATCH", f"repos/{CLOCK}/issues/{issue['number']}", {"state": "closed", "state_reason": "completed"})
        print(f"alert closed: {issue.get('html_url')}")
    else:
        print("healthy" if not problems else "alert already open, unchanged")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(f"- health: {action}; problems: {', '.join(k for k, _ in problems) or 'none'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
