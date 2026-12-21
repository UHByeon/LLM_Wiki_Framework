# AAPF 최초 진입/재개

1. manifest.json의 full_source_consumed_at과 initialization_status를 먼저 확인한다.
2. 아직 원문을 읽지 않았으면 archive/FULL.md를 처음 한 번 읽고 실제 읽기 완료를 기록한다.
3. 한 번 읽었다면 INITIALIZING이나 AWAITING_INTENT여도 전체 원문을 다시 읽지 않는다.
4. INDEX.md에서 현재 작업에 해당하는 원문 추출 파일만 선택하고 프로젝트의 STATE/TASKS/INTENT와 함께 읽는다.
5. 초기 읽기 완료와 초기화 READY는 별개다. 실제 승인·기능 검증 전에는 READY를 표시하지 않는다.
6. 파일 누락·버전 차이는 영향받는 절만 복구·비교한다. 기존 사용자 파일을 덮어쓰지 않는다.
7. 이 문서 도구는 파일만 생성한다. 설정·외부 스킬·Hook·스케줄·에이전트를 활성화하지 않는다.

일반 업무: 4/6/17장 중 필요한 범위. 사용량: 8/9장. QA 정기 검토: 7/16장.
Hook: 15-A의 해당 하위절. 압축·복구: 10장. 품질: 11장. 최초 설치 절차 전체 재실행은 하지 않는다.

INTENT.md, SPEC.md, PLAN.md, STATE.md, TASKS.md, DECISIONS.md, HANDOFF.md 등의 실제 프로젝트 문서는
관련 원문 규칙에 따라 작업하면서 작성·갱신한다. 초기화 중단 위치와 다음 행동은 STATE.md와 manifest에 남긴다.
파일 분할과 읽기 완료는 프로젝트 초기화 완료를 뜻하지 않는다. 문서 도구는 한 번에 한 프로세스만 실행한다.

Hook 개별 이벤트 원문은 [INDEX.md](INDEX.md)의 15-A.5 이벤트 표에서 선택한다.
이 표가 없는 이전 프로젝트는 INDEX의 15-A.5에서 해당 이벤트 제목을 찾는다.
최초 읽기가 중간에 끊기면 manifest의 읽기 체크포인트에 마지막으로 읽은 행과 근거를 남긴다.
