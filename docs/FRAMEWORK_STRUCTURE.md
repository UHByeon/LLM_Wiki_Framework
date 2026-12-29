# 프레임워크 구조

AAPF 초기화 참조 2.0.0과 패키지 1.0.0을 기준으로 5.1절은 운영 문서, 5.2절은 권장 디렉터리, 5.3절은 Codex와 Claude의 간단한 진입점을 정의한다.

| 영역 | 관리 주체와 용도 |
|---|---|
| INTENT, SPEC, PLAN, STATE, TASKS, AGENTS, CLAUDE, intent | 프레임워크 관리자가 AAPF 문서 규칙에 따라 목적, 요구사항, 실행, 현재 상태, 에이전트 진입점을 기록한다. |
| docs | 관리자가 아키텍처, 결정 근거, 검증, 인수인계, 출처, 구조, 스킬 등록부를 관리한다. |
| .ops | 관리자가 선택적 지표, 체크포인트, 검토, 정책, 검증을 기록한다. `scripts` 디렉터리에는 Vault 생성 및 검사 도구가 있다. |
| .agents, .claude | 플랫폼별 진입점을 재사용 가능한 Vault 템플릿의 위키 절차 원문에 연결한다. 관리자가 제공자별 변경을 검토한다. |
| bootstrap, templates/vault, schemas, tests | 프레임워크에서 검토하는 위키 전용 구성 요소다. 템플릿과 기계 판독용 구조 계약을 일치시킨다. |
| README, VERSION, CHANGELOG, skills-lock, .gitignore | 관리자가 진입점, 릴리스 이력, 스킬 출처, 기기 데이터 경계를 관리한다. |

## 전체 릴리스 트리

<!-- tree -->

```text
LLM_Wiki_Framework/
├── .agents/
│   └── skills/
│       ├── wiki-ingest/
│       │   └── SKILL.md
│       ├── wiki-lint/
│       │   └── SKILL.md
│       └── wiki-query/
│           └── SKILL.md
├── .claude/
│   └── skills/
│       ├── wiki-ingest/
│       │   └── SKILL.md
│       ├── wiki-lint/
│       │   └── SKILL.md
│       └── wiki-query/
│           └── SKILL.md
├── .github/
│   └── workflows/
│       └── framework-review.yml
├── .ops/
│   ├── aapf/
│   │   ├── archive/
│   │   │   └── FULL.md
│   │   ├── runtime/
│   │   │   ├── hooks/
│   │   │   │   ├── events/
│   │   │   │   │   ├── 00_header.md
│   │   │   │   │   ├── A.md
│   │   │   │   │   ├── B.md
│   │   │   │   │   ├── C.md
│   │   │   │   │   ├── D.md
│   │   │   │   │   ├── E.md
│   │   │   │   │   ├── F.md
│   │   │   │   │   ├── G.md
│   │   │   │   │   ├── H.md
│   │   │   │   │   ├── I.md
│   │   │   │   │   ├── J.md
│   │   │   │   │   ├── K.md
│   │   │   │   │   ├── L.md
│   │   │   │   │   └── M.md
│   │   │   │   ├── 00_header.md
│   │   │   │   ├── 01.md
│   │   │   │   ├── 02.md
│   │   │   │   ├── 03.md
│   │   │   │   ├── 04.md
│   │   │   │   ├── 05.md
│   │   │   │   ├── 06.md
│   │   │   │   ├── 07.md
│   │   │   │   ├── 08.md
│   │   │   │   ├── 09.md
│   │   │   │   ├── 10.md
│   │   │   │   ├── 11.md
│   │   │   │   ├── 12.md
│   │   │   │   ├── 13.md
│   │   │   │   ├── 14.md
│   │   │   │   └── 15.md
│   │   │   ├── 00.md
│   │   │   ├── 01.md
│   │   │   ├── 02.md
│   │   │   ├── 03.md
│   │   │   ├── 04.md
│   │   │   ├── 05.md
│   │   │   ├── 06.md
│   │   │   ├── 07.md
│   │   │   ├── 08.md
│   │   │   ├── 09.md
│   │   │   ├── 10.md
│   │   │   ├── 11.md
│   │   │   ├── 12.md
│   │   │   ├── 13.md
│   │   │   ├── 14.md
│   │   │   ├── 15-A.md
│   │   │   ├── 15.md
│   │   │   ├── 16.md
│   │   │   ├── 17.md
│   │   │   ├── 18.md
│   │   │   ├── 19.md
│   │   │   └── 20.md
│   │   ├── templates/
│   │   │   ├── AGENTS.md
│   │   │   ├── ARCHITECTURE.md
│   │   │   ├── CLAUDE.md
│   │   │   ├── DECISIONS.md
│   │   │   ├── EVALUATION.md
│   │   │   ├── HANDOFF.md
│   │   │   ├── INTENT.md
│   │   │   ├── PLAN.md
│   │   │   ├── REVIEW.md
│   │   │   ├── SKILL_REGISTRY.md
│   │   │   ├── SOURCES.md
│   │   │   ├── SPEC.md
│   │   │   ├── STATE.md
│   │   │   ├── TASKS.md
│   │   │   └── USAGE.md
│   │   ├── INDEX.md
│   │   ├── SOURCE_MAP.json
│   │   ├── START.md
│   │   └── manifest.json
│   ├── checkpoints/
│   │   ├── .gitkeep
│   │   └── initialization.md
│   ├── evals/
│   │   └── .gitkeep
│   ├── hooks/
│   │   ├── codex-hooks.json
│   │   ├── dispatcher.py
│   │   ├── policy.json
│   │   └── usage.py
│   ├── metrics/
│   │   └── .gitkeep
│   ├── policies/
│   │   └── .gitkeep
│   ├── reviews/
│   │   └── .gitkeep
│   ├── scripts/
│   │   ├── qa_journal.py
│   │   ├── qa_review.py
│   │   ├── scheduled_review.py
│   │   ├── vault_structure.py
│   │   └── vault_update.py
│   ├── REVIEW.md
│   └── USAGE.md
├── bootstrap/
│   ├── AAPF_PROJECT_INIT.md
│   ├── KNOWLEDGEVAULT_UPDATE.md
│   └── README.md
├── docs/
│   ├── AAPF_HOOKS.md
│   ├── AAPF_OVERLAP.md
│   ├── AAPF_SOURCES.md
│   ├── ARCHITECTURE.md
│   ├── AUTOMATION.md
│   ├── DECISIONS.md
│   ├── EVALUATION.md
│   ├── FRAMEWORK_STRUCTURE.md
│   ├── HANDOFF.md
│   ├── MIGRATION.md
│   ├── RELEASE_CHECKLIST.md
│   ├── SECOND_BRAIN.md
│   ├── SKILL_REGISTRY.md
│   ├── SOURCES.md
│   ├── VAULT_STRUCTURE.md
│   └── index.md
├── intent/
│   └── .gitkeep
├── schemas/
│   ├── vault-structure.json
│   └── wiki-document.json
├── templates/
│   └── vault/
│       ├── .agents/
│       │   └── skills/
│       │       ├── wiki-ingest/
│       │       │   └── SKILL.md
│       │       ├── wiki-lint/
│       │       │   └── SKILL.md
│       │       └── wiki-query/
│       │           └── SKILL.md
│       ├── .claude/
│       │   └── skills/
│       │       ├── wiki-ingest/
│       │       │   └── SKILL.md
│       │       ├── wiki-lint/
│       │       │   └── SKILL.md
│       │       └── wiki-query/
│       │           └── SKILL.md
│       ├── archive/
│       │   └── .gitkeep
│       ├── bootstrap/
│       │   ├── FIRST_RUN.md
│       │   ├── MAC_SETUP.md
│       │   ├── VERIFY_ORCA.md
│       │   ├── WIKI_LIAISON.md
│       │   └── WIKI_QA.md
│       ├── llm_wiki_knowledge/
│       │   ├── project/
│       │   │   └── .gitkeep
│       │   ├── raw/
│       │   │   └── .gitkeep
│       │   └── wiki/
│       │       └── .gitkeep
│       ├── llm_wiki_project/
│       │   ├── project/
│       │   │   ├── .gitkeep
│       │   │   └── index.md
│       │   ├── raw/
│       │   │   └── .gitkeep
│       │   └── wiki/
│       │       └── .gitkeep
│       ├── system/
│       │   ├── logs/
│       │   │   └── .gitkeep
│       │   ├── releases/
│       │   │   ├── 1.0.0.md
│       │   │   └── 1.2.0-rc.2.md
│       │   ├── templates/
│       │   │   ├── project-index.md
│       │   │   ├── project-record.md
│       │   │   ├── project-structure.md
│       │   │   ├── raw-batch-manifest.json
│       │   │   └── wiki-request.md
│       │   ├── tools/
│       │   │   ├── dashboard/
│       │   │   │   ├── dashboard.css
│       │   │   │   ├── dashboard.js
│       │   │   │   └── index.html
│       │   │   ├── check-raw-intake.py
│       │   │   ├── doctor.py
│       │   │   ├── search_setup.py
│       │   │   ├── wiki_benchmark.py
│       │   │   ├── wiki_candidate.py
│       │   │   ├── wiki_dashboard.py
│       │   │   ├── wiki_intake.py
│       │   │   ├── wiki_operations.py
│       │   │   ├── wiki_profile.py
│       │   │   ├── wiki_review.py
│       │   │   ├── wiki_search.py
│       │   │   ├── wiki_sources.py
│       │   │   └── wiki_store.py
│       │   ├── aapf-wiki-handoff.md
│       │   ├── approval.md
│       │   ├── coverage.md
│       │   ├── cross-project-wiki.md
│       │   ├── github-sync.md
│       │   ├── index.md
│       │   ├── layout.md
│       │   ├── logging.md
│       │   ├── project-records.md
│       │   ├── project-roles.md
│       │   ├── projects.json
│       │   ├── review-inputs.md
│       │   ├── setup.md
│       │   ├── state.md
│       │   ├── vault-structure-version.txt
│       │   ├── weekly-review.md
│       │   ├── wiki-release.md
│       │   ├── wiki-version.txt
│       │   ├── 수집 목적 템플릿.md
│       │   └── 자료 인제스트.md
│       ├── tests/
│       │   ├── test_operations.py
│       │   ├── test_profile.py
│       │   ├── test_review.py
│       │   ├── test_search.py
│       │   ├── test_sources.py
│       │   └── test_store.py
│       ├── .gitignore
│       ├── AGENTS.md
│       ├── CLAUDE.md
│       ├── README.md
│       ├── log.md
│       └── whoami.md
├── tests/
│   ├── test_aapf_hooks.py
│   ├── test_framework.py
│   ├── test_scheduled_review.py
│   └── test_vault_update.py
├── .gitignore
├── AGENTS.md
├── ARCHITECTURE.md
├── CHANGELOG.md
├── CLAUDE.md
├── DECISIONS.md
├── EVALUATION.md
├── HANDOFF.md
├── INTENT.md
├── PLAN.md
├── README.md
├── REVIEW.md
├── SKILL_REGISTRY.md
├── SOURCES.md
├── SPEC.md
├── STATE.md
├── TASKS.md
├── USAGE.md
├── VERSION
└── skills-lock.json
```

## 추가 확장 모듈 (1.3.0-rc.1)

`templates/vault/system/tools/wiki_local.py`, `wiki_pdf.py`, `wiki_rawstore.py`, `wiki_personal.py`, `wiki_managed_raw.py`와 `templates/vault/tests/test_personal_rawstore.py`를 기존 트리에 추가한다. [별도 저장소 운영](PERSONAL_RAWSTORE.md)을 참조한다.


## 추가 확장 모듈 (1.3.1-rc.1)

[개인 백업](PERSONAL_BACKUP.md), `templates/vault/system/personal-backup.md`, `templates/vault/system/tools/wiki_backup.py`, `templates/vault/system/releases/1.3.1-rc.1.md`, 합성 회귀 테스트를 추가한다. 기존 구조 계약은 변경하지 않는다.
