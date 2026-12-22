# 위키 운영 담당자(MAIN)

- 첫 작업에서 [운영자 프로필](whoami.md)을 읽는다. 새 Vault·기기는 [첫 실행](bootstrap/FIRST_RUN.md), 재개 시 [상태](system/state.md)와 [로그](log.md)를 확인한다.
- 인제스트와 프로젝트 기록은 `wiki-ingest`, 근거 조회는 `wiki-query`, 누락과 충돌 검사는 `wiki-lint`를 사용한다.
- [위키 연계 역할](bootstrap/WIKI_LIAISON.md)과 [독립 검증 역할(QA)](bootstrap/WIKI_QA.md)은 운영자가 연결한다.
- 자료의 공유 범위와 원문 위치를 확인하고 완료한 변경은 [로그 규칙](system/logging.md)에 따라 기록한다.


## 폴더 트리와 파일 역할

파일이나 폴더를 추가·이동·변경할 때 같은 변경에서 이 트리와 관련 링크·실행 경로를 갱신한다. 폴더에는 담당 업무를, 파일에는 언제 무엇을 위해 읽는지 한 줄로 적는다. 반복되는 자료는 해당 폴더의 index.md에 항목별 경로와 역할을 기록하고 여기서 연결한다. 원본 배치는 매니페스트로 관리한다.

새 운영 규칙은 system/rules/ 아래에 주제별로 모은다. 새 스킬은 도구가 인식하는 skills/<이름>/SKILL.md에 둔다. 기존 진입점 외에 루트에 개별 규칙 파일을 늘리지 않는다.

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
├── AGENTS.md  · 작업 진입점과 경로 안내
├── CLAUDE.md  · Claude용 진입 안내
├── README.md  · 사용법과 시작 순서
├── archive/  · 종료 자료 보관
│   └── .gitkeep  · 빈 폴더 유지
├── bootstrap/  · 설치와 역할별 시작 절차
│   ├── FIRST_RUN.md  · 첫 실행과 복원
│   ├── MAC_SETUP.md  · Mac 설정과 게시
│   ├── VERIFY_ORCA.md  · 로컬과 원격 구성 비교
│   ├── WIKI_LIAISON.md  · 프로젝트 간 요청 처리
│   └── WIKI_QA.md  · 독립 검증 절차
├── llm_wiki_knowledge/  · 분야별 학습 지식
│   ├── project/  · 프로젝트별 작업 기록
│   │   └── .gitkeep  · 빈 폴더 유지
│   ├── raw/  · 원본과 접수 배치
│   │   └── .gitkeep  · 빈 폴더 유지
│   └── wiki/  · 정제된 설명과 공통 교훈
│       └── .gitkeep  · 빈 폴더 유지
├── llm_wiki_project/  · 프로젝트별 지식과 기록
│   ├── project/  · 프로젝트별 작업 기록
│   │   ├── .gitkeep  · 빈 폴더 유지
│   │   └── index.md  · 프로젝트 찾아보기
│   ├── raw/  · 원본과 접수 배치
│   │   └── .gitkeep  · 빈 폴더 유지
│   └── wiki/  · 정제된 설명과 공통 교훈
│       └── .gitkeep  · 빈 폴더 유지
├── log.md  · 시간순 작업 기록
├── tests/  · 회귀 테스트
│   └── test_review.py  · 승인 범위와 계산 검증
├── system/  · 운영 기준과 관리 도구
│   ├── aapf-wiki-handoff.md  · 프로젝트와 위키의 인계 기준
│   ├── coverage.md  · 지식 공백 확인과 보완
│   ├── cross-project-wiki.md  · 다른 프로젝트의 조회·보완 요청
│   ├── github-sync.md  · GitHub 동기화와 접수 검사
│   ├── layout.md  · 자료 분류와 경로 원칙
│   ├── logging.md  · 작업 기록 형식
│   ├── logs/  · 연도별 과거 로그
│   │   └── .gitkeep  · 빈 폴더 유지
│   ├── project-records.md  · 프로젝트 기록 작성법
│   ├── project-roles.md  · 프로젝트별 권한 기준
│   ├── projects.json  · 등록 프로젝트와 역할
│   ├── releases/  · 버전별 릴리스 기록
│   │   └── 1.0.0.md  · 해당 버전의 변경 내역
│   ├── setup.md  · 의존 도구 설정
│   ├── state.md  · Vault 운영 상태
│   ├── templates/  · 재사용 양식
│   │   ├── project-index.md  · 프로젝트 첫 페이지 양식
│   │   ├── project-record.md  · 결정과 실험 기록 양식
│   │   ├── project-structure.md  · 프로젝트 구조 설명 양식
│   │   ├── raw-batch-manifest.json  · 원본 배치 파일과 해시 명세
│   │   └── wiki-request.md  · 지식 보완 요청 양식
│   ├── weekly-review.md  · 9개 검사와 맥락 개선 제안
│   ├── review-inputs.md  · 수집·뷰·분류 입력 계약
│   ├── tools/  · 점검 도구
│   │   ├── check-raw-intake.py  · 제출 범위와 파일 무결성 검사
│   │   ├── search_setup.py  · 로컬 검색 환경 검사·설치
│   │   ├── wiki_review.py  · 접수·요약·추천·점수 계산
│   │   └── doctor.py  · 설치 환경 진단
│   ├── vault-structure-version.txt  · 구조 규격 버전
│   ├── wiki-release.md  · 배포와 복구 절차
│   ├── wiki-version.txt  · 적용한 위키 버전
│   ├── 수집 목적 템플릿.md  · 원본별 수집 이유 양식
│   └── 자료 인제스트.md  · 원본 처리 절차
└── whoami.md  · 운영자 프로필과 선호
```
