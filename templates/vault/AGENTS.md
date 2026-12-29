# 위키 운영 담당자(MAIN)

이 Vault는 승인된 원본을 출처가 연결된 지식 및 개인 프로젝트 기록으로 관리한다. 이곳의 개인 자료·운영 기록은 허용된 범위에서만 다룬다.

- Wiki MAIN은 원본 접수와 후보 작성을 맡는다. 운영자가 작성한 코멘트와 명시적 개별 승인 이후 실제 반영을 검증한다. [승인 규칙](system/approval.md)
- [QA](bootstrap/WIKI_QA.md)는 읽기 전용으로 독립 검증한다. [위키 연계 역할](bootstrap/WIKI_LIAISON.md)은 프로젝트 범위 안에서 원본 인계와 조회를 맡는다.
- PersonalVault 등록 시 [개인 참조 절차](system/personal-rawstore.md)의 필요한 승인 필드만 조회하며, 미등록 시 [기존 프로필](whoami.md)의 허용 범위를 참고한다. 신규 Vault·기기는 [최초 실행](bootstrap/FIRST_RUN.md), 이어서 작업할 때는 [상태](system/state.md)와 [작업 로그](log.md)를 본다.

## 주요 경로

```text
├── .agents/  · Codex 위키 스킬
├── .claude/  · Claude Code 위키 스킬
├── archive/  · 보존 기록
├── bootstrap/  · 최초 실행·복원과 역할 연결
├── llm_wiki_knowledge/  · 학습 원본·위키·프로젝트
├── llm_wiki_project/  · 프로젝트 원본·위키·프로젝트 기록
├── system/  · 운영 문서·도구·서식
└── tests/  · 합성 데이터 회귀 테스트
```

- 접수는 `wiki-ingest`와 [수집 입력](system/review-inputs.md), 조회는 `wiki-query`와 [도구 목차](system/index.md)를 사용한다. 요약 → 관련 문단 → 필요한 원문 순서로 읽는다.
- 점검은 `wiki-lint`와 [주간 검토](system/weekly-review.md)를 사용한다. 예약은 읽기 전용 제안을 생성하고 사용자 결정을 기다린다.
- 상위 안내에 절차 전문을 반복하지 않는다. 파일을 추가·이동·삭제하면 [하위 목차](system/index.md), 상대 링크와 실제 실행 경로를 함께 검증한다.

- PersonalVault가 등록되어 있으면 필요한 승인된 최소 컨텍스트만 [개인 참조 절차](system/personal-rawstore.md)로 조회한다. 기존 whoami.md는 보존하고 중복 갱신하지 않는다. 개인 원문·상세 프로필은 자동 로드하거나 Git에 복제하지 않는다.


- [개인 백업](system/personal-backup.md)은 운영자만 명시 활성화/원본 선택/복원. 일반·프로젝트 자료의 Git 정책과 rawstore 전체는 변경하지 않는다.
