# LLM Wiki Framework 운영 진입점

- 위키 설치·복원 요청 시 [경로 설정](bootstrap/README.md)부터 확인한다. 신규 기기·복제 위치에서는 RawStore와 KnowledgeVault 경로를 모두 사용자에게 묻는다. 코드 검토·테스트는 설치를 시작하지 않는다.
- [AAPF](.ops/aapf/START.md), [상태](STATE.md), [작업](TASKS.md)에서 이어간다. [의도](INTENT.md)의 승인 범위와 [계획](PLAN.md)을 확인한다.
- MAIN은 실행을 조율하고 QA는 독립 검증과 운영 검토를 맡는다. 위키 작업은 `wiki-ingest`, `wiki-query`, `wiki-lint`를 사용한다. 공개 변경마다 자료 경계를 검사한다.
- [Hook·복구](docs/AAPF_HOOKS.md), [검증](EVALUATION.md), [사용량](USAGE.md)을 참조한다. 미확정 범위·권한과 실측하지 않은 상태를 임의 확정하지 않는다.
