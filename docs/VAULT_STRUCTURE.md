# Vault 구조

구조 1.0.0은 기존 운영에서 확인한 두 지식 영역, 승인된 프로젝트 자료 접수 경로, 운영 관리 영역의 분리를 반영한다. 초기 템플릿은 보관할 기록이 없어도 루트에 `archive/`를 제공한다. [구조 계약](../schemas/vault-structure.json)과 `python3 .ops/scripts/vault_structure.py check PATH`로 검증한다.

```text
KnowledgeVault/
├── .gitignore
├── AGENTS.md
├── CLAUDE.md
├── README.md
├── whoami.md
├── log.md
├── .agents/skills/ and .claude/skills/
├── bootstrap/
├── llm_wiki_knowledge/
│   ├── raw/
│   ├── wiki/
│   └── project/
├── llm_wiki_project/
│   ├── raw/inbox/<project-slug>/<batch-id>/
│   ├── raw/shared/
│   ├── wiki/
│   └── project/
│       ├── index.md
│       └── <project-slug>/
│           ├── index.md
│           └── records/
├── system/
│   ├── projects.json
│   ├── vault-structure-version.txt
│   ├── framework.json
│   ├── state.md
│   ├── wiki-version.txt
│   ├── templates/
│   ├── tools/
│   ├── releases/
│   ├── logs/
│   └── open-questions/
└── archive/
```

필수 파일과 디렉터리는 스키마에 나열되어 있다. 제공자별 스킬 디렉터리, `bootstrap/`, `system/`의 지원 폴더, `framework.json`, 각 영역의 `system/` 또는 `archive/`는 선택 사항이다. 비어 있는 필수 폴더에는 폴더를 유지할 빈 파일이 들어 있다. 프로젝트 하위 디렉터리, 원본 배치, 공유 기록, 열린 질문은 필요할 때 추가한다.

- 원본 또는 출처 참조는 `raw/`에 둔다. 승인된 배치에는 자료 위치, 리비전, 근거, SHA-256을 포함한다. 외부 PDF, Zotero 자료, 대용량 원본은 승인된 원본 위치에 보관하고 인용 키 또는 출처 참조와 원본 해시로 연결한다.
- 여러 영역에서 쓰이는 개념은 `llm_wiki_knowledge/wiki/`에 둔다. 같은 지식 영역의 `project/`에는 학습 실습, 재현, 개념 적용 기록을 둔다. 프로젝트 위키의 `project/<slug>/`에는 작업, 결정, 테스트, 협업을 기록한다. 프로젝트 위키의 `wiki/`에는 종합 내용과 여러 프로젝트에 적용할 교훈을 둔다.
- `system/`에는 역할, 정책, 스키마 버전, 적용 설정의 버전 고정 정보, 검증 및 릴리스 절차를 둔다. 루트의 `archive/`에는 더 이상 쓰지 않는 노트나 인수인계 문서를 날짜와 사유를 적어 보관한다. 후속 문서가 있으면 링크를 남긴다. 검증기는 경로 유형과 로컬 전용 데이터에 관한 Git 규칙을 적용한다. 스키마에는 검토에 사용할 승인된 사용자 확장의 루트 경로가 나열되어 있다.
- 프로젝트 슬러그는 소문자 ASCII로 작성하고 단어는 하이픈으로 구분한다. 배치 ID에는 밑줄도 사용할 수 있다. 노트 제목은 근거 자료의 언어로 작성할 수 있다. 유니코드 정규화나 대소문자 통일로 인한 경로 충돌을 피한다. 재사용 목적, 근거의 소유권, 프로젝트 권한에 따라 위치를 정한 뒤 기존 대표 노트가 있는지 확인한다.
- 비공개 Vault에서 승인된 Markdown, 안전한 매니페스트, 출처 위치, 해시, 범용 프로젝트 설정을 Git으로 추적한다. Obsidian 기기 상태, Zotero 데이터베이스, 캐시, 생성된 그래프와 색인, 비밀 정보, 대용량 외부 원본은 승인된 저장 위치에 둔다. [Git 제외 정책](../templates/vault/.gitignore)을 참조한다.
- 마이그레이션할 때는 변경 전후 트리를 기록하고 파일 수와 해시를 확인한다. 복구 지점을 보존하고 승인된 파일만 옮긴 뒤 상대 링크를 고치고 색인을 재생성한다. 기존 Vault에는 먼저 `check`를 실행한다. 새 폴더는 [초기 템플릿](../templates/vault/README.md)으로 생성한다.

## 전체 초기 템플릿 트리

```text
KnowledgeVault/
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
├── archive/
│   └── .gitkeep
├── bootstrap/
│   ├── FIRST_RUN.md
│   ├── MAC_SETUP.md
│   ├── VERIFY_ORCA.md
│   ├── WIKI_LIAISON.md
│   └── WIKI_QA.md
├── llm_wiki_knowledge/
│   ├── project/
│   │   └── .gitkeep
│   ├── raw/
│   │   └── .gitkeep
│   └── wiki/
│       └── .gitkeep
├── llm_wiki_project/
│   ├── project/
│   │   ├── .gitkeep
│   │   └── index.md
│   ├── raw/
│   │   └── .gitkeep
│   └── wiki/
│       └── .gitkeep
├── system/
│   ├── logs/
│   │   └── .gitkeep
│   ├── releases/
│   │   ├── 1.0.0.md
│   │   └── 1.2.0-rc.2.md
│   ├── templates/
│   │   ├── project-index.md
│   │   ├── project-record.md
│   │   ├── project-structure.md
│   │   ├── raw-batch-manifest.json
│   │   └── wiki-request.md
│   ├── tools/
│   │   ├── dashboard/
│   │   │   ├── dashboard.css
│   │   │   ├── dashboard.js
│   │   │   └── index.html
│   │   ├── check-raw-intake.py
│   │   ├── doctor.py
│   │   ├── search_setup.py
│   │   ├── wiki_benchmark.py
│   │   ├── wiki_candidate.py
│   │   ├── wiki_dashboard.py
│   │   ├── wiki_intake.py
│   │   ├── wiki_operations.py
│   │   ├── wiki_profile.py
│   │   ├── wiki_review.py
│   │   ├── wiki_search.py
│   │   ├── wiki_sources.py
│   │   └── wiki_store.py
│   ├── aapf-wiki-handoff.md
│   ├── approval.md
│   ├── coverage.md
│   ├── cross-project-wiki.md
│   ├── github-sync.md
│   ├── index.md
│   ├── layout.md
│   ├── logging.md
│   ├── project-records.md
│   ├── project-roles.md
│   ├── projects.json
│   ├── review-inputs.md
│   ├── setup.md
│   ├── state.md
│   ├── vault-structure-version.txt
│   ├── weekly-review.md
│   ├── wiki-release.md
│   ├── wiki-version.txt
│   ├── 수집 목적 템플릿.md
│   └── 자료 인제스트.md
├── tests/
│   ├── test_operations.py
│   ├── test_profile.py
│   ├── test_review.py
│   ├── test_search.py
│   ├── test_sources.py
│   └── test_store.py
├── .gitignore
├── AGENTS.md
├── CLAUDE.md
├── README.md
├── log.md
└── whoami.md
```

## 별도 확장 저장소

KnowledgeVault의 구조 1.0.0은 변경하지 않는다. 새 PersonalVault·RawStore 및 추가 도구/폴더는 [확장 계약](PERSONAL_RAWSTORE.md)을 참조한다.
