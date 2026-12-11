# MyStyle Clock

[parksunsu0113/MyStyle](https://github.com/parksunsu0113/MyStyle/tree/%EB%B0%95%EA%B2%BD%EC%9D%80) 자동화의 **알람 시계** 저장소입니다.

GitHub의 예약 실행(schedule)은 저장소의 기본 브랜치(main)에 있는 workflow에서만 동작합니다. MyStyle의 main은 수정하지 않기로 했기 때문에, 시계만 이 별도 공개 저장소에 둡니다.

## 하는 일

1. 5분마다 깨어납니다 (`.github/workflows/clock.yml`, cron `*/5 * * * *`).
2. MyStyle의 검사 workflow(`control-center.yml`)를 **박경은 브랜치**로 실행 요청합니다. `control.json`에서 게시가 켜져 있으면 "검사하고, 결과가 바뀌었으면 박경은 대시보드에 반영" 모드로 요청합니다.
3. 실제 검사·기록·대시보드는 모두 MyStyle `박경은` 브랜치 쪽에서 일어납니다. 이 저장소에는 코드나 결과를 저장하지 않습니다.

09:00·18:00 KST 전체 검사는 MyStyle 쪽 코드가 시각을 보고 알아서 전환합니다.

## 필요한 설정

- Secret `MYSTYLE_DISPATCH_TOKEN`: MyStyle 저장소 **하나만** 선택한 fine-grained 토큰, 권한은 Actions: Read and write (Metadata: Read는 자동 포함). 값은 Secret 화면에만 입력하고 채팅·파일·로그에 남기지 않습니다.
- Secret이 없으면 시계는 울리지만 MyStyle 검사를 깨우지 않고 경고만 남깁니다.

## 중지

- `control.json`의 `enabled=false` → MyStyle을 깨우지 않음. `publish_enabled=false` → 검사만 하고 대시보드 반영 안 함. MyStyle 쪽 게시 job도 push 직전에 이 파일을 다시 확인합니다.

- 저장소 변수 `MYSTYLE_CLOCK_ENABLED=false` → 다음 시각부터 실행 안 함.
- 또는 Actions 탭에서 "MyStyle Clock" workflow를 Disable.

## 비용·한계

- 공개 저장소의 기본 Ubuntu runner만 사용하므로 실행 비용이 없습니다. artifact·cache를 올리지 않습니다.
- GitHub 예약 실행은 몇 분씩 늦거나 가끔 빠질 수 있습니다. 빠진 회차는 다음 회차에서 최신 상태로 검사합니다.
- 공개 저장소에 60일 동안 활동이 없으면 GitHub가 예약 실행을 자동으로 끕니다.
