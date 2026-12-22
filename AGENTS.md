# LLM Wiki Framework 운영 진입점

- 프로젝트 설명, 운영 안내, 사용자에게 전달하는 작업 보고는 한국어로 작성한다. 제품명과 기술 식별자는 원래 표기를 사용한다.
- [AAPF](.ops/aapf/START.md), [상태](STATE.md), [작업](TASKS.md)에서 이어간다. [의도](INTENT.md)의 승인 범위와 [계획](PLAN.md)을 확인한다.
- MAIN은 실행을 조율하고 QA는 독립 검증과 운영 검토를 맡는다. 위키 작업은 `wiki-ingest`, `wiki-query`, `wiki-lint`를 사용한다. 공개 변경마다 자료 경계를 검사한다.
- [Hook·복구](docs/AAPF_HOOKS.md), [검증](EVALUATION.md), [사용량](USAGE.md)을 참조한다. 미확정 범위·권한과 실측하지 않은 상태를 임의 확정하지 않는다.


## 폴더 트리와 파일 역할

파일이나 폴더를 추가·이동·변경할 때 같은 변경에서 이 트리와 관련 링크·실행 경로를 갱신한다. 폴더에는 담당 업무를, 파일에는 언제 무엇을 위해 읽는지 한 줄로 적는다. 반복되는 자료는 해당 폴더의 index.md에 항목별 경로와 역할을 기록하고 여기서 연결한다. 원본 배치는 매니페스트로 관리한다.

공통 규칙은 docs/에, 실행 스킬은 도구별 skills/에 둔다. 새 Vault의 구조를 바꾸면 [배포용 파일 안내](templates/vault/AGENTS.md), [구조 문서](docs/VAULT_STRUCTURE.md), 검증 명세를 함께 대조한다. [전체 트리](docs/FRAMEWORK_STRUCTURE.md)에서 배포본의 세부 경로를 확인한다.

```text
├── .agents/  · Codex 설정
│   └── skills/  · 스킬별 진입점
│       ├── wiki-ingest/  · 자료 접수와 정제
│       │   └── SKILL.md  · 호출 조건과 실행 절차
│       ├── wiki-lint/  · 누락과 충돌 검사
│       │   └── SKILL.md  · 호출 조건과 실행 절차
│       └── wiki-query/  · 근거 기반 검색
│           └── SKILL.md  · 호출 조건과 실행 절차
├── .claude/  · Claude 설정
│   └── skills/  · 스킬별 진입점
│       ├── wiki-ingest/  · 자료 접수와 정제
│       │   └── SKILL.md  · 호출 조건과 실행 절차
│       ├── wiki-lint/  · 누락과 충돌 검사
│       │   └── SKILL.md  · 호출 조건과 실행 절차
│       └── wiki-query/  · 근거 기반 검색
│           └── SKILL.md  · 호출 조건과 실행 절차
├── .gitignore  · 로컬 생성물 제외
├── .ops/  · 운영 자동화
│   ├── REVIEW.md  · QA 검토 기록
│   ├── USAGE.md  · 사용량 관리
│   ├── aapf/  · 고정 배포본. START.md로 시작하고 INDEX.md에서 세부 파일 확인
│   ├── checkpoints/  · 작업 복구 지점
│   │   ├── .gitkeep  · 빈 폴더 유지
│   │   └── initialization.md  · 초기화 검증 내역
│   ├── evals/  · 평가 결과
│   │   └── .gitkeep  · 빈 폴더 유지
│   ├── hooks/  · 세션 이벤트 처리
│   │   ├── codex-hooks.json  · 이벤트와 명령 연결
│   │   ├── dispatcher.py  · 이벤트 분기와 재개 안내
│   │   ├── policy.json  · Hook 실행 정책
│   │   └── usage.py  · 사용량 처리
│   ├── metrics/  · 운영 지표
│   │   └── .gitkeep  · 빈 폴더 유지
│   ├── policies/  · 운영 정책
│   │   └── .gitkeep  · 빈 폴더 유지
│   ├── reviews/  · 검토 산출물
│   │   └── .gitkeep  · 빈 폴더 유지
│   └── scripts/  · 관리 명령
│       ├── qa_review.py  · 정기 QA 증거 수집
│       └── vault_structure.py  · Vault 생성과 구조 검사
├── AGENTS.md  · 작업 진입점과 경로 안내
├── ARCHITECTURE.md  · 구성 요소와 책임 경계
├── CHANGELOG.md  · 버전별 변경 이력
├── CLAUDE.md  · Claude용 진입 안내
├── DECISIONS.md  · 결정과 판단 근거
├── EVALUATION.md  · 검증 기준과 증거
├── HANDOFF.md  · 세션 인수인계
├── INTENT.md  · 목적과 승인 범위
├── PLAN.md  · 실행 순서
├── README.md  · 사용법과 시작 순서
├── REVIEW.md  · QA 검토 기록
├── SKILL_REGISTRY.md  · 스킬 목록과 적용 범위
├── SOURCES.md  · 근거 자료와 출처
├── SPEC.md  · 요구사항과 완료 조건
├── STATE.md  · AAPF 진행 상태
├── TASKS.md  · 작업별 담당과 진행도
├── USAGE.md  · 사용량 관리
├── VERSION  · 배포 버전
├── bootstrap/  · 설치와 역할별 시작 절차
│   ├── AAPF_PROJECT_INIT.md  · 프로젝트 초기화 지침
│   └── README.md  · 사용법과 시작 순서
├── docs/  · 설계 및 운영 참고 문서
│   ├── AAPF_HOOKS.md  · Hook 설정과 복구
│   ├── AAPF_OVERLAP.md  · 기능 중복과 조정 사항
│   ├── AAPF_SOURCES.md  · AAPF 근거와 검토일
│   ├── ARCHITECTURE.md  · 구성 요소와 책임 경계
│   ├── DECISIONS.md  · 결정과 판단 근거
│   ├── EVALUATION.md  · 검증 기준과 증거
│   ├── FRAMEWORK_STRUCTURE.md  · 프레임워크 전체 구조
│   ├── HANDOFF.md  · 세션 인수인계
│   ├── SKILL_REGISTRY.md  · 스킬 목록과 적용 범위
│   ├── SOURCES.md  · 근거 자료와 출처
│   └── VAULT_STRUCTURE.md  · Vault 표준 배치
├── intent/  · 기획 근거
│   └── .gitkeep  · 빈 폴더 유지
├── schemas/  · 구조 명세
│   └── vault-structure.json  · 필수·선택 경로 및 검증 조건
├── skills-lock.json  · 스킬 버전 고정
├── templates/  · 재사용 양식
│   └── vault/  · 새 Vault 원본. 내부 파일은 templates/vault/AGENTS.md 참조
└── tests/  · 회귀 테스트
    ├── test_aapf_hooks.py  · Hook 동작 검증
    └── test_framework.py  · 템플릿·구조·접수 동작 검증
```

새 Vault의 [주간 검토](templates/vault/system/weekly-review.md), [연계 입력](templates/vault/system/review-inputs.md), [검색 환경 설치](templates/vault/system/setup.md)를 변경할 때 배포 템플릿에서 `python3 -m unittest discover -s tests`를 실행한다.
