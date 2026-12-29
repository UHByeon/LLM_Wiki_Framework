# 예약과 클라우드 보완 실행

Framework의 로컬 예약은 공개 코드, AAPF 참조, 두 진입점, 회귀 테스트, 합성 Vault를 검사한다. 실제 Vault, 네이티브 Hook, 커넥터, 실측 의미 평가는 미검사로 기록한다.

| 회차 | 로컬 한국시간 | GitHub Actions 예약 한국시간 |
|---|---|---|
| 일간 | 매일 03:00 | 매일 04:07 |
| 주간 | 월요일 09:00 | 월요일 10:07 |
| 월간 | 매월 1일 09:20 | 매월 1일 10:20 |

기존의 주간·월간 시간은 유지한다. 예약의 동작과 다음 실행은 실제 호스트에서 조회한다. GitHub Actions의 예약은 워크플로가 기본 브랜치에 배치됐을 때 평가된다. [GitHub Actions 예약의 동작](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

```sh
python3 -B .ops/scripts/scheduled_review.py daily --dry-run
python3 -B .ops/scripts/scheduled_review.py --history
python3 -B .ops/scripts/scheduled_review.py --reconcile --publish
```

운영자가 `--history` 또는 `--history --publish` 출력을 보존하고 Vault Dashboard에 `--framework-report FILE`로 넘기면 확인한 회차와 환경, 공개 결과 커밋을 표시한다. 이 화면의 기록은 다음 실행 시각을 보장하는 호스트 목록과 구분한다.

공개 결과를 공유할 때는 허용된 Framework origin과 이미 공개된 리비전을 확인한 뒤 `--publish`를 사용한다. 로컬과 클라우드는 동일 회차와 원본 커밋·트리의 실행 리스 및 완결 판정을 공유한다. 유예 시간 이후 실행 증거를 확인하고 미완료 검사를 이어서 처리한다. 공개 결과 브랜치에는 고정 형식의 검사 상태와 수치만 올린다.

격리된 `release/framework-cloud-rehearsal` 브랜치의 푸시에서는 작업 브랜치의 고정 SHA로 같은 클라우드 기록 경로를 시험한다. 실제 기본 브랜치의 반복 일정과 구분해 기록한다.

ChatGPT 보완 점검에서 실행한 공개 정적 검사는 결과 전용 브랜치의 `cloud-observations/`에 기록할 수 있다. `--history --publish`와 재시작 대조는 이 기록을 읽고 리비전·tree·검사 범위를 표시한다. ChatGPT 관측은 GitHub Actions와 로컬 실행기가 공유하는 정식 리스 및 완료 기록과 구분된다.

PC 재실행 시 대조 명령의 HEAD·tree·파일 차이와 마지막 검사 범위를 읽는다. 서로 다른 파일은 공통 기준을 찾고 사용자 변경을 보존한 상태로 복구한다. 충돌과 삭제는 별도 확인이 필요하다. 강제 푸시와 덮어쓰기 대신 검증된 리비전으로 별도 브랜치 및 테스트를 사용한다.


## 개인 백업 예약 (별도 로컬 정책)

[PersonalVault 전용 백업](PERSONAL_BACKUP.md)은 기존 Framework 공개 예약과 별도의 운영자 선택 macOS 로컬 LaunchAgent. 공개 GitHub Actions는 비개인 합성 테스트만 실행하고, 개인 계정·암호·원본을 읽지 않는다.
