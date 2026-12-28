# 초기화 작업

|단계|상태|책임|증거|
|---|---|---|---|
|1 환경 초기화|검증|QA|Git 루트와 GUI QA, 유효 컨텍스트와 토큰·주간 한도 관측|
|2 공식 근거와 스킬|검증|QA|공식 자료와 두 인터뷰 스킬의 해시, 기존 find-skills 재사용|
|3 기획 인터뷰|승인|사용자와 QA|[INTENT](INTENT.md), Orca 읽기 전용 주간·월간 검토 선택|
|4 운영 설계|적용|초기화 코디네이터|[SPEC](SPEC.md), [PLAN](PLAN.md), [Hook 정책](docs/AAPF_HOOKS.md)|
|5 GUI MAIN|검증|QA와 MAIN|[인수인계](HANDOFF.md)와 실제 작업 공간 확인|
|6 운영 검증|부분 검증 · 네이티브 Hook 신뢰 대기|QA|[평가](EVALUATION.md), 신뢰 게이트 및 예약 실행 권한 확인|

차기 검토판의 요구별 구현·부분 검증·후속 확인은 [릴리스 체크리스트](docs/RELEASE_CHECKLIST.md)를 사용한다.

- 신규 별도 저장소 [확장 계약](docs/PERSONAL_RAWSTORE.md): 합성 회귀 및 독립 검증 후 PR 검토; 실제 Mac, 한국어 OCR, AAPF 각 프로젝트 적용 검증 대기.
