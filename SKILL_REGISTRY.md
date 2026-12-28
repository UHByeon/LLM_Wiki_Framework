# AAPF와 위키 스킬 등록

- 사용자 환경의 AAPF project-init, intent, execute, hooks, qa, usage, recover, skill-management를 재사용한다. 적용 여부와 체계 중복은 [평가](EVALUATION.md), [중복 기록](docs/AAPF_OVERLAP.md)을 따른다.
- 공식 `grill-me` 및 `grilling`은 mattpocock/skills `6634aff3416b6cd9cc6ac825ab68349096ff35eb`의 검토된 Markdown과 메타데이터를 각 프로젝트에 로컬 설치했다. 기존 find-skills를 재사용했다. 이 인터뷰에 목적과 결정의 증거를 반영했다.
- 위키 스킬 `wiki-ingest`, `wiki-query`, `wiki-lint`는 기존 버전과 실제 작업 범위를 유지한다. 별칭 사용량·비용 또는 QA 점수의 측정이 부족할 때 임의 등급을 부여하지 않는다.

- 차기 검토판은 세 스킬의 기존 이름과 진입 경로를 유지하면서 후보 생성, 승인 범위 검색, 읽기 전용 점검을 도구에 연결한다. 관련 기능과 출처는 [Vault 도구 목차](templates/vault/system/index.md)에서 확인한다.
