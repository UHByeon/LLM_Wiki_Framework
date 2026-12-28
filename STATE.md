# AAPF 프로젝트 상태

- AAPF 원문 2.0.0, 설치 패키지 1.0.0. [manifest](.ops/aapf/manifest.json)의 단계와 실제 검증에 따라 갱신한다.
- 문서 생성, 2,583행 원문 읽기, 71개 참조 확인과 [INTENT 승인](INTENT.md)을 기록했다.
- QA는 환경·권한·증거를 독립 검증한다. MAIN은 인수인계 후 업무를 조율한다. [핵심 인수인계](HANDOFF.md)
- 호스트는 Orca 1.4.315 / Codex 0.179.0, 초기 QA는 gpt-6.2-sol xhigh이며 475,000 토큰 유효 컨텍스트를 관측했다. 자동 압축 유효값은 미확인이다.
- GUI QA와 MAIN을 각각 생성하고 MAIN이 실제 루트, 승인 문서 및 역할을 검증해 실행 책임을 인수했다. 읽기 전용 예약 검토를 활성화했고 주간·월간 시험 실행이 성공했다.
- Codex `hooks/list`가 프로젝트 Hook 9개를 발견했고 9개 모두 `untrusted`다. 사용자가 해시를 검토해 신뢰를 승인하고 네이티브 이벤트를 시험하기 전까지 Phase 6 및 READY는 보류한다.
- [작업](TASKS.md), [예약 및 Hook](REVIEW.md), [검증](EVALUATION.md)을 확인한다.
- 1.2.0-rc.1의 공개 PR #2를 차기 검토판에 통합했다. 1.2.0-rc.2 구현과 미검증 상태는 [릴리스 체크리스트](docs/RELEASE_CHECKLIST.md)에서 이어간다.

- 1.3.0-rc.1 확장 구현: PersonalVault/RawStore/PDF 전체 추출/승인·중복·AAPF 호환. 실제 운영 Vault와 외장 디스크 연결은 미검증이며 동기화·배포는 별도 승인 대상이다.
