# 위키 운영 버전과 GitHub 복구

배포 단위는 위키 운영 구조다. 에이전트 역할, 프롬프트·스킬, 폴더·노트 형식, 인제스트·검색·그래프 구성의 변경을 버전으로 기록한다. 평소 자료 추가나 노트 편집은 Git 커밋으로 남긴다.

## 1. 후보와 복구 범위를 정한다

- [현재 구성 버전](./wiki-version.txt)은 이 체크아웃의 운영 버전이다. 세 자리 버전에서 호환되는 수정은 마지막 자리를, 호환되는 기능 추가는 가운데 자리를 올린다. 기존 데이터나 운영 절차의 호환이 깨지는 변경은 첫 자리를 올린다. GitHub 배포가 확인된 버전은 `wiki/<버전 태그>`에서 확인한다.
- 위키 QA가 근거 원문·노트, 재현 결과, 영향 경로, 필요한 마이그레이션과 되돌리기 방법을 정리한다. MAIN이 영향 범위와 배포 후보를 확인한다.
- Git에 보존할 상태는 허용된 원본과 Wiki Markdown, 폴더 구조, 에이전트·스킬, 공용 설정과 템플릿, 검증 코드다. 사용자가 편집 중인 변경과 추적되지 않은 파일을 먼저 검토하고 올릴 항목과 별도 보존할 항목을 확인한다.
- Git 외부 원본에는 백업 위치·리비전·해시를 남기고 실제로 열리는지 확인한다. Orca 세션·스케줄·외부 요청 큐 등 Git이 관리하지 않는 운영 설정에 변경이 있으면 기존 설정과 재연결 방법을 기록한다. SQLite·Graphify 결과는 입력 범위와 도구 버전을 남겨 복원한 커밋에서 다시 만든다.

## 2. 이전 상태를 원격에 보존

MAIN은 [GitHub 운영 안내](./github-sync.md)에 따라 승인된 비공개 원격과 기준 브랜치를 확인한다. 기존 작업을 수집하고 검토된 현재 상태를 기준 브랜치에 커밋·게시한 뒤 백업 태그를 만든다. `main`과 `v0.2.0`은 예시다. 실제 값으로 바꿔 깨끗한 기준 브랜치 체크아웃에서 실행한다.

```sh
(
  set -eu
  wiki_branch=main
  wiki_next=v0.2.0
  test -z "$(git status --porcelain=v1 --untracked-files=all)"
  git fetch origin
  wiki_base=$(git rev-parse --verify "refs/remotes/origin/$wiki_branch")
  test "$(git rev-parse --verify HEAD)" = "$wiki_base"
  wiki_remote_base=$(git ls-remote --exit-code origin "refs/heads/$wiki_branch" | cut -f1)
  test "$wiki_remote_base" = "$wiki_base"
  wiki_backup="wiki-backup/$wiki_next-$wiki_base"
  if ! git show-ref --verify --quiet "refs/tags/$wiki_backup"; then
    git tag -a "$wiki_backup" "$wiki_base" -m "Wiki baseline before $wiki_next"
  fi
  test "$(git cat-file -t "refs/tags/$wiki_backup")" = tag
  test "$(git rev-parse --verify "refs/tags/$wiki_backup^{commit}")" = "$wiki_base"
  git push origin "refs/tags/$wiki_backup:refs/tags/$wiki_backup"
  wiki_remote_backup=$(git ls-remote --exit-code origin "refs/tags/$wiki_backup^{}" | cut -f1)
  test "$wiki_remote_backup" = "$wiki_base"
  printf '%s %s\n' "$wiki_backup" "$wiki_base"
)
```

원격 태그와 커밋의 일치 여부 및 별도 보관 자료의 복구 가능성을 확인한 뒤 운영 버전 변경을 진행한다. 원격이 연결되지 않았다면 로컬 스냅샷과 후보 검증을 진행하고, 운영 배포 상태에는 원격 복구 확인 대기를 남긴다.

## 3. 후보를 검증하고 배포한다

1. QA는 기준 SHA에서 분리한 작업 브랜치 또는 worktree의 변경에 [버전 파일](./wiki-version.txt)과 `system/releases/<버전>.md`를 포함한다. 버전 기록에는 근거, 기준 SHA·백업 태그, 변경 경로, 마이그레이션과 복구 순서, 확인 방법을 남긴다. 실제로 시험한 후보 SHA와 결과는 PR의 검증 기록에 남긴다.
2. QA는 새 체크아웃에서 변경과 롤백을 리허설한다. 해당 버전이 건드리는 인제스트·권한·링크·검색·그래프를 작은 실제 샘플에서 확인하고, 접수된 원본과 사용자 노트가 보존되는지 검사한다. 기준 브랜치가 검증 중 바뀌면 최신 SHA의 복구 지점을 확인하고 그 위에서 후보를 다시 검증한다.
3. MAIN은 승인된 PR을 가능하면 한 배포 커밋으로 squash merge한다. 검증한 후보와 병합 결과의 내용이 맞는지 확인하고, 실제 실행 도구와 배포 SHA에서 영향받은 동작을 확인한다. 성공하면 실제 배포 커밋에 `wiki/vX.Y.Z` annotated tag를 찍어 GitHub에 push하고, 원격 태그가 가리키는 커밋을 다시 확인한다. PR에 배포 SHA와 결과를 남기고 [로그](../log.md)에 검증한 배포를 기록한다.

## 4. 문제가 생기면 되돌린다

1. MAIN이 영향받은 자동화나 구조 변경을 잠시 중지하고 현재 운영 SHA·문제·검증 결과를 기록한다. 후보 브랜치에만 있는 문제라면 그 후보를 수정하고 검증을 반복한다.
2. 이미 배포했다면 최신 기준 브랜치에서 복구 브랜치를 만든다. 단일 배포 커밋은 `git revert <release-commit>`으로 되돌린다. 이후 들어온 raw, 사용자 노트, 별도 프로젝트 변경을 검토해 보존한다. 같은 파일의 편집이 겹치거나 폴더 마이그레이션이 있는 경우 이전 태그에서 필요한 변경만 확인하고 역마이그레이션을 적용한 뒤 복구 PR을 만든다. 이전 커밋 전체를 덮어쓰거나 원격의 기존 참조를 강제로 이동하지 않는다.
3. 새 체크아웃에서 복구 PR의 대상 설정·링크·원본 근거를 검증한다. 영향받은 Orca 세션·권한·스케줄을 복구하고 열린 요청과 접수 기록을 이어 연결한다. SQLite/QMD 색인과 Graphify는 복구 커밋 기준으로 재생성하여 대표 질의와 그래프를 확인한다.
4. 복구 PR을 반영하고, 원격 복구 SHA·활성 버전·보존한 데이터·후속 과제를 PR과 [상태](./state.md)에 남긴다. [로그](../log.md)에 복구를 확인한 시각과 PR 또는 SHA를 남긴다.
