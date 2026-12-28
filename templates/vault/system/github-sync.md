# 비공개 GitHub 게시·원본 접수·복원

## 처음 게시

1. 사용할 계정과 비공개 위키 저장소의 정확한 `OWNER/REPO`를 확인한다. 게시 범위는 사용자 승인된 Markdown·원본 참조·설정·스킬·`bootstrap/`이다. 실제 개인 프로필과 신규 RawStore 원본은 제외한다. 회사 자료, 토큰, 로컬 캐시·SQLite 인덱스·Graphify 생성물은 허용된 로컬 경로에서 관리한다.
2. 기존 저장소라면 접근과 `origin`을 먼저 확인하고, 게시할 현재 커밋의 파일을 검토한다. 새 저장소가 필요한 경우, 대상 이름과 첫 게시가 정해진 상태에서 `gh repo create OWNER/REPO --private --source . --remote origin --push`를 사용할 수 있다.
3. 별도 호스트에서는 접근 가능한 비공개 저장소를 `gh repo clone OWNER/REPO` 또는 승인된 원격 URL로 복제한다. Orca에서 내려받은 폴더를 프로젝트로 열고 Codex Chat에 [최초 실행 프롬프트](../bootstrap/FIRST_RUN.md) 전체를 입력한다.
4. 게시 및 복원에서는 GitHub의 브랜치 커밋, `bootstrap/FIRST_RUN.md`, 대표 노트·원본 배치가 같은 리비전에 있는지 확인한다. 변경은 Git으로 받고 SQLite와 Graphify는 각 기기에서 구축한다.

Mac에서 기준 상태를 내려받아 검증된 설정을 다시 게시할 때는 [Mac 복원·게시 프롬프트](../bootstrap/MAC_SETUP.md)를 사용한다.

위키 구조나 운영 스킬을 변경하는 경우 [운영 버전과 GitHub 복구](./wiki-release.md)를 적용한다.

## 위키 연계 에이전트의 원본 제출

1. 자료 제공 프로젝트의 MAIN이 자기 저장소에서 공유할 **실제 프로젝트 구조·문서·실험 결과**를 골라 출처와 함께 연계 에이전트에 전달한다. 구조 자료에는 주요 폴더, 진입점, 실행·검증 방법을 적고 원본 Git 커밋·경로를 남긴다. AAPF 스킬 개발은 변경 사항과 선택 이유, 검증과 교훈을 포함한다. PDF·영상 등 큰 원본은 위치 키와 해시를 남기고, 정리 전 Markdown이나 텍스트를 배치에 포함한다.
2. 연계 에이전트는 제공 프로젝트의 Contributor 등록과 공유 범위를 확인한 뒤 비공개 Wiki 저장소의 최신 확인본에서 해당 프로젝트 전용 작업 브랜치를 만든다. `llm_wiki_project/raw/inbox/<project-slug>/<batch-id>/`에 신규 Markdown·텍스트와 [배치 매니페스트](./templates/raw-batch-manifest.json)를 넣는다. 매니페스트에는 제공 프로젝트 식별자, 배치, 출처, 파일별 SHA-256, 관련 요청 번호를 기록한다. 기존 배치의 바이트를 바꿔야 하면 정정 배치를 추가하고 기존 배치 ID를 남긴다.
3. Vault 루트에서 `python3 system/tools/check-raw-intake.py --project <slug> --base <base> --head HEAD`로 전체 브랜치 차이를 검증한다. 통과한 배치만 지정된 비공개 원격의 접수 브랜치에 푸시하고 `main`을 기준으로 PR을 연다. 같은 배치의 이슈·PR이 있으면 그 번호를 재사용한다.
4. 위키 MAIN은 **검토 당시 PR이 가리킨 정확한 커밋**에서 범위와 파일 해시를 다시 검사한다. 검증에는 신뢰한 게시본의 검사기를 사용한다. 합의된 원본을 접수한 뒤 `$wiki-ingest`로 정리하고, 관련 Wiki 노트·원본 위치·기준 커밋을 원래 요청에 연결한다.

검사기는 기준 커밋의 제공 프로젝트 역할, 변경 경로와 해시를 검사한다. PR 제출자의 신원과 GitHub 권한은 저장소 설정과 리뷰에서 확인한다. 경로 차단이 필요한 환경에서는 연계 에이전트가 별도 비공개 접수 저장소에 PR을 올리고, Wiki MAIN이 검토한 자료를 해당 `raw/inbox/` 범위로 가져온다. 위키 저장소에 접수 브랜치를 운영한다면 병합 전에 경로 검사를 사용하고 기준 브랜치는 원격 보호 설정으로 관리한다.

- [GitHub CLI 저장소 생성](https://cli.github.com/manual/gh_repo_create)
- [GitHub CLI PR 생성](https://cli.github.com/manual/gh_pr_create)
- [Orca 프로젝트와 첫 채팅](https://orca.dev/docs/first-session)

## 별도 저장소 게시 경계

[PersonalVault·RawStore](personal-rawstore.md)의 실제 원본, 중앙 카탈로그 및 개인 사실은 게시하지 않는다. 기존 프로필/원본의 자동 이전·게시를 금지하고 허용 범위를 별도로 검토한다. 승인된 비공개 KnowledgeVault의 추출 Markdown·매니페스트와 정본 ID만 선별 게시한다.
