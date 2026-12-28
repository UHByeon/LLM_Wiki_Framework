# LLM Wiki Framework MAIN 인수인계

1. [의도](INTENT.md), [상태](STATE.md), [작업](TASKS.md), [AAPF 매니페스트](.ops/aapf/manifest.json)를 읽고 실제 Git 루트와 Orca 소속을 확인한다. 전체 원문 재로딩은 필요하지 않다.
2. [이전 설계와 절차](docs/HANDOFF.md), [Vault 규격](docs/VAULT_STRUCTURE.md), [구조 평가](docs/EVALUATION.md)를 이어받는다. 공개 배포 전에 정확한 파일과 SHA를 검토한다.
3. 주요 설계 및 권한 변경 전 AAPF 의도 문서와 `grill-me` 사용 여부를 확인한다. MAIN이 실행하고 QA가 독립적으로 확인한다. 마지막에 [사용량](USAGE.md), [QA 검토](REVIEW.md), [복구](docs/AAPF_HOOKS.md)를 기록한다.
4. 이번 초기화의 현재 승인 범위에는 읽기 전용 정기 QA와 이전 Orca 전용 등록 정리가 포함된다. 새 프로젝트와 로컬 원본, 백업, GitHub 및 공용 스킬은 보호한다.

차기 검토판 작업은 [릴리스 검증표](docs/RELEASE_CHECKLIST.md)와 [자동화 검증](docs/AUTOMATION.md)을 대조한다. 실제 Vault 적용은 [전용 인수인계 프롬프트](bootstrap/KNOWLEDGEVAULT_UPDATE.md)를 사용한다.

- 다음 운영자는 [PersonalVault/RawStore 확장](docs/PERSONAL_RAWSTORE.md)을 적용하기 전에 별도 저장소 경로와 백업·외장 파일 시스템을 확인한다. 개인값과 기존 원본 자동 이전을 하지 않는다.
