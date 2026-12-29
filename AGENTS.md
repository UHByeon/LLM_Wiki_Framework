# LLM Wiki Framework 작업 안내

LLM Wiki Framework는 재사용 가능한 위키 운영 규칙과 Vault 템플릿을 관리한다. 프로젝트 설명·운영 안내·작업 보고는 한국어로 작성하고 제품명과 기술 식별자는 원래 표기를 쓴다.

- MAIN은 승인 범위 안에서 실행한다. Framework QA는 읽기 전용으로 독립 검증한다. CENTRAL-QA는 AAPF에서 관리한다.
- 공개 변경은 [자료 경계](docs/ARCHITECTURE.md)와 [릴리스 검증](EVALUATION.md)을 확인한다. 실제 KnowledgeVault 원본·PR과 사용자 승인 기록은 해당 Vault에서 관리한다.
- [AAPF 진입점](.ops/aapf/START.md)에서 시작한다. 작업 목적은 [의도](INTENT.md)와 [명세](SPEC.md), 진행 상황은 [상태](STATE.md)와 [작업](TASKS.md), 실행 순서는 [계획](PLAN.md)을 읽는다.

## 주요 경로

```text
├── .agents/  · Codex 스킬
├── .claude/  · Claude Code 스킬
├── .github/  · 공개 정적 검사
├── .ops/  · AAPF, 예약, Hook과 복구
├── bootstrap/  · 초기 설치와 업그레이드 인수인계
├── docs/  · 공통 설계·운영 목차
├── examples/wiki-review/  · 독립 실행 예제
├── schemas/  · Vault 구조 계약
├── templates/vault/  · 신규 Vault와 지식 처리 도구
└── tests/  · Framework 회귀 테스트
```

- Wiki 설치·복원 시 신규 기기·복제 위치의 RawStore와 KnowledgeVault 경로를 둘 다 사용자에게 묻는다. 코드 검토·테스트에서는 설치를 시작하지 않는다.
- 설치·복원은 [README](README.md)와 [초기 설정](bootstrap/README.md), 업데이트는 [마이그레이션 안내](docs/MIGRATION.md)를 본다.
- 기능 구현은 [설계와 운영 목차](docs/index.md), 위키 작업은 [Vault 진입점](templates/vault/AGENTS.md)과 `wiki-ingest`·`wiki-query`·`wiki-lint`를 본다.
- 검증과 예약은 [평가](EVALUATION.md), [검토](REVIEW.md), [자동화](docs/AUTOMATION.md)를 본다. 중단·재개는 [인수인계](HANDOFF.md)와 [Hook·복구](docs/AAPF_HOOKS.md)를 확인한다.
- 파일을 추가·이동·삭제하면 관련 목차, 경로, 실행기와 검증을 함께 갱신한다. 미검사 상태와 사용량은 [관측 기준](USAGE.md)에 따라 기록한다.

- 별도 개인 볼트와 중앙 원본 저장소는 [확장 계약](docs/PERSONAL_RAWSTORE.md)을 따른다. 운영 데이터 및 접근권한을 공개 저장소 테스트/게시 대상으로 사용하지 않는다.


- [PersonalVault 전용 암호화 백업](docs/PERSONAL_BACKUP.md)은 운영자 opt-in, 공개 검토는 합성 자료만. Google Drive 계정·원본·암호 접근을 자동 승인하지 않는다.
