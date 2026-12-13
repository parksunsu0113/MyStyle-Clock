# MyStyle Clock

[parksunsu0113/MyStyle](https://github.com/parksunsu0113/MyStyle/tree/%EB%B0%95%EA%B2%BD%EC%9D%80) 자동화의 **알람 시계** 저장소입니다.

GitHub의 예약 실행(schedule)은 저장소의 기본 브랜치(main)에 있는 workflow에서만 동작합니다. MyStyle의 main은 수정하지 않기로 했기 때문에, 시계만 이 별도 공개 저장소에 둡니다.

## 하는 일

1. 5분마다 깨어납니다 (`.github/workflows/clock.yml`). GitHub 예약 실행이 이 저장소에서 거의 동작하지 않아(2026-12-12 조사: 17시간 중 1회) **릴레이 방식**을 씁니다: 매 실행 끝에 자기 자신을 다시 요청하고, 다음 실행은 environment `relay-wait`(Wait timer 5분, main만 허용)에서 5분 기다린 뒤 시작합니다. 기다리는 시간은 과금되지 않습니다. cron `*/5 * * * *` 예약과 수동 실행은 릴레이가 끊겼을 때 다시 시작하는 용도로 남아 있습니다.
2. MyStyle의 검사 workflow(`control-center.yml`)를 **박경은 브랜치**로 실행 요청합니다. `control.json`에서 게시가 켜져 있으면 "검사하고, 결과가 바뀌었으면 박경은 대시보드에 반영" 모드로 요청합니다.
3. 실제 검사·기록·대시보드는 모두 MyStyle `박경은` 브랜치 쪽에서 일어납니다. 이 저장소에는 코드나 결과를 저장하지 않습니다.

09:00·18:00 KST 전체 검사는 MyStyle 쪽 코드가 시각을 보고 알아서 전환합니다.

## 필요한 설정

- Secret `MYSTYLE_DISPATCH_TOKEN`: MyStyle 저장소 **하나만** 선택한 fine-grained 토큰, 권한은 Actions: Read and write (Metadata: Read는 자동 포함). 값은 Secret 화면에만 입력하고 채팅·파일·로그에 남기지 않습니다.
- Secret이 없으면 시계는 울리지만 MyStyle 검사를 깨우지 않고 경고만 남깁니다.

## 문제 알림 (이슈 알림판)

시계는 GitHub 로봇 계정으로 돌기 때문에 실패해도 GitHub 기본 알림이 사람에게 가지 않습니다. 그래서 매 실행 마지막 `health` 단계(`scripts/health.py`)가 다음을 점검합니다.

- 시계 자신의 단계(tick·relay) 실패
- 가장 최근 MyStyle 검사(박경은) 실패
- 마지막으로 성공한 MyStyle 검사가 20분 넘게 지남 (`control.json` enabled=false로 멈춰 둔 동안은 제외)

문제가 있으면 이 저장소에 **`[MyStyle 자동화 알림]` 이슈**를 하나 엽니다(저장소 주인에게 GitHub 알림 → 설정에 따라 메일·앱). 같은 문제는 다시 알리지 않고, 문제 종류가 바뀌면 댓글을 남기며, 정상으로 돌아오면 "복구됨" 댓글과 함께 자동으로 닫습니다. MyStyle 저장소에는 아무것도 쓰지 않습니다.

알림 훈련: Actions → MyStyle Clock → Run workflow → `drill` 체크 → 실행. MyStyle을 깨우지 않고 가짜 실패로 이슈만 엽니다. 다음 정상 실행(약 5분 뒤)에서 자동으로 닫힙니다.

## 감시 시계 (서로 감시)

메인 시계가 완전히 멈추면 스스로 알릴 수 없으므로, **감시 시계**(`.github/workflows/watchdog.yml`)가 30분마다 따로 울립니다 (environment `watchdog-wait`, Wait timer 30분, main만 허용).

- 감시 시계: 메인 시계 실행 요청이 **15분** 넘게 없으면 알림 이슈를 열고 메인 시계를 **다시 켭니다**.
- 메인 시계: 감시 시계 실행 요청이 **70분** 넘게 없으면 감시 시계를 **다시 켭니다**.
- 둘 다 `control.json` `enabled=false`이면 서로 다시 켜지 않습니다(일부러 멈춘 상태 존중).
- 감시 시계는 알림을 열기만 하고, 닫기는 메인 시계 점검이 정상일 때 합니다.

한계: GitHub Actions 서비스 전체가 멈추면 두 시계 모두 멈춥니다(https://www.githubstatus.com 에 공지).

## 중지

- 릴레이 중지: `control.json`의 `enabled=false` → 다음 tick을 예약하지 않고 MyStyle도 깨우지 않음. 다시 켜려면 `true`로 바꾼 뒤 Actions에서 "MyStyle Clock"을 수동 실행(Run workflow)합니다.

- `control.json`의 `enabled=false` → MyStyle을 깨우지 않음. `publish_enabled=false` → 검사만 하고 대시보드 반영 안 함. MyStyle 쪽 게시 job도 push 직전에 이 파일을 다시 확인합니다.

- 저장소 변수 `MYSTYLE_CLOCK_ENABLED=false` → 다음 시각부터 실행 안 함.
- 또는 Actions 탭에서 "MyStyle Clock" workflow를 Disable.

## 비용·한계

- 테스트: `python3 -m unittest discover -s tests` (PyYAML 필요).
- `relay-wait` environment는 저장소 Settings → Environments에서 소유자가 설정합니다. 공개 저장소에서만 Wait timer를 쓸 수 있으므로 이 저장소는 공개로 유지합니다.

- 공개 저장소의 기본 Ubuntu runner만 사용하므로 실행 비용이 없습니다. artifact·cache를 올리지 않습니다.
- GitHub 예약 실행은 몇 분씩 늦거나 가끔 빠질 수 있습니다. 빠진 회차는 다음 회차에서 최신 상태로 검사합니다.
- 공개 저장소에 60일 동안 활동이 없으면 GitHub가 예약 실행을 자동으로 끕니다.
