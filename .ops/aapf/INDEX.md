# AAPF 원문 참조 목차

먼저 manifest.json과 현재 STATE/TASKS를 확인한다. 전체 원문은 최초 1회 이후 다시 읽지 않는다.

이 파일들은 요약본이 아니라 원문의 해당 구간을 그대로 추출한 것이다.

| 절 | 내용 | 파일 |
|---|---|---|
| 0 | 목적 및 최상위 운영 원칙 | [runtime/00.md](runtime/00.md) |
| 1 | 실행 환경 확인 및 초기 설정 | [runtime/01.md](runtime/01.md) |
| 2 | QA, MAIN 및 하위 에이전트 운영 체계 | [runtime/02.md](runtime/02.md) |
| 3 | 최초 공식 자료 조사 및 근거 기반 설계 | [runtime/03.md](runtime/03.md) |
| 4 | grill-me 기반 초기 기획 및 INTENT.md 작성 | [runtime/04.md](runtime/04.md) |
| 5 | 프로젝트 문서 및 컨텍스트 구조 | [runtime/05.md](runtime/05.md) |
| 6 | Adaptive Orchestration | [runtime/06.md](runtime/06.md) |
| 7 | Skill Engineering | [runtime/07.md](runtime/07.md) |
| 8 | 에이전트 사용량 및 비용 관리 | [runtime/08.md](runtime/08.md) |
| 9 | 모델별·추론 수준별 주간 한도 소모율 지속 학습 | [runtime/09.md](runtime/09.md) |
| 10 | Context Engineering 및 복구 | [runtime/10.md](runtime/10.md) |
| 11 | Quality Engineering | [runtime/11.md](runtime/11.md) |
| 12 | Security Engineering | [runtime/12.md](runtime/12.md) |
| 13 | Budget Controller 및 비용 효율화 | [runtime/13.md](runtime/13.md) |
| 14 | Git 및 Rollback | [runtime/14.md](runtime/14.md) |
| 15 | 프롬프트, 스킬, 스크립트 및 Hook의 역할 분리 | [runtime/15.md](runtime/15.md) |
| 15-A | Hook Engineering 및 이벤트 기반 운영 자동화 | [runtime/15-A.md](runtime/15-A.md) |
| 16 | Continuous Improvement | [runtime/16.md](runtime/16.md) |
| 17 | 사용자 명령 처리 절차 | [runtime/17.md](runtime/17.md) |
| 18 | 범용 project-init 스킬 제작 및 재사용 | [runtime/18.md](runtime/18.md) |
| 19 | 최초 실행 순서 | [runtime/19.md](runtime/19.md) |
| 20 | 초기화 완료 보고 | [runtime/20.md](runtime/20.md) |

Hook의 일부 작업만 필요하면 runtime/hooks/의 해당 절을 선택한다.

| 절 | 내용 | 파일 |
|---|---|---|
| 15-A.1 | 목적 | [runtime/hooks/01.md](runtime/hooks/01.md) |
| 15-A.2 | 공식 Hook 지원 여부 조사 | [runtime/hooks/02.md](runtime/hooks/02.md) |
| 15-A.3 | 공통 Hook 엔진 및 플랫폼 Adapter | [runtime/hooks/03.md](runtime/hooks/03.md) |
| 15-A.4 | 플랫폼별 Hook 설정 | [runtime/hooks/04.md](runtime/hooks/04.md) |
| 15-A.5 | 필수 Hook 이벤트 및 수행 정책 | [runtime/hooks/05.md](runtime/hooks/05.md) |
| 15-A.6 | MAIN과 QA의 이벤트 기반 연계 | [runtime/hooks/06.md](runtime/hooks/06.md) |
| 15-A.7 | Hook 실행 순서 및 동시성 | [runtime/hooks/07.md](runtime/hooks/07.md) |
| 15-A.8 | 이벤트 데이터 및 중복 방지 | [runtime/hooks/08.md](runtime/hooks/08.md) |
| 15-A.9 | Hook 오류 및 실패 대응 | [runtime/hooks/09.md](runtime/hooks/09.md) |
| 15-A.10 | Hook 성능 및 비용 관리 | [runtime/hooks/10.md](runtime/hooks/10.md) |
| 15-A.11 | Hook 보안 | [runtime/hooks/11.md](runtime/hooks/11.md) |
| 15-A.12 | QA의 Hook 정기 검증 | [runtime/hooks/12.md](runtime/hooks/12.md) |
| 15-A.13 | Hook 구현 테스트 | [runtime/hooks/13.md](runtime/hooks/13.md) |
| 15-A.14 | Hook 운영 스킬 생성 | [runtime/hooks/14.md](runtime/hooks/14.md) |
| 15-A.15 | 초기화 Phase 반영 | [runtime/hooks/15.md](runtime/hooks/15.md) |

### 15-A.5 이벤트별 원문

업무에 해당하는 이벤트 절만 열거나 전체 이벤트가 필요하면 15-A.5를 연다.

| 절 | 내용 | 파일 |
|---|---|---|
| 15-A.5.header | Hook 이벤트 절 제목 | [runtime/hooks/events/00_header.md](runtime/hooks/events/00_header.md) |
| 15-A.5.A | SessionStart | [runtime/hooks/events/A.md](runtime/hooks/events/A.md) |
| 15-A.5.B | UserPromptSubmit | [runtime/hooks/events/B.md](runtime/hooks/events/B.md) |
| 15-A.5.C | PreToolUse | [runtime/hooks/events/C.md](runtime/hooks/events/C.md) |
| 15-A.5.D | PermissionRequest | [runtime/hooks/events/D.md](runtime/hooks/events/D.md) |
| 15-A.5.E | PostToolUse | [runtime/hooks/events/E.md](runtime/hooks/events/E.md) |
| 15-A.5.F | PreModelRequest 및 PostModelRequest | [runtime/hooks/events/F.md](runtime/hooks/events/F.md) |
| 15-A.5.G | SubagentStart | [runtime/hooks/events/G.md](runtime/hooks/events/G.md) |
| 15-A.5.H | SubagentStop | [runtime/hooks/events/H.md](runtime/hooks/events/H.md) |
| 15-A.5.I | PreCompact | [runtime/hooks/events/I.md](runtime/hooks/events/I.md) |
| 15-A.5.J | PostCompact | [runtime/hooks/events/J.md](runtime/hooks/events/J.md) |
| 15-A.5.K | Stop 및 TaskCompleted | [runtime/hooks/events/K.md](runtime/hooks/events/K.md) |
| 15-A.5.L | Interrupt 및 실패 이벤트 | [runtime/hooks/events/L.md](runtime/hooks/events/L.md) |
| 15-A.5.M | SessionEnd | [runtime/hooks/events/M.md](runtime/hooks/events/M.md) |
