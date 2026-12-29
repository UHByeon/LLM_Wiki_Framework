# 첫 실행과 다른 기기에서의 복원

Framework 루트에서 다음 명령을 실행한다. 인자 없이 실행해도 같은 안내가 나온다.

```sh
python3 .ops/scripts/vault_structure.py setup
```

1. **RawStore**에 PDF·이미지 등 실제 원본을 보관할 로컬 또는 마운트된 폴더를 지정한다. Git 작업 트리 밖의 전용 경로를 선택한다.
2. **KnowledgeVault**에는 `llm_wiki_knowledge/`와 `llm_wiki_project/`가 함께 들어 있는 최상위 폴더를 지정한다. 복원할 때는 먼저 비공개 저장소를 복제한 후 그 위치를 선택한다.
3. 기존 Vault는 [구조 계약](../docs/VAULT_STRUCTURE.md)을 읽기 전용으로 검사한다. 기존 폴더가 비어 있거나 구조가 다르면 덮어쓰지 않는다. 새로 만들 때는 상위 경로가 존재하고 마지막 폴더가 없는 경로를 입력한다. 생성 확인 후 새 Vault에 전체 템플릿을 복사한다. 새 RawStore는 빈 폴더로 만든다.
4. 선택한 Vault의 [최초 실행 절차](../templates/vault/bootstrap/FIRST_RUN.md)로 이어간다. [도구 확인](../templates/vault/system/setup.md), [Mac 복원](../templates/vault/bootstrap/MAC_SETUP.md), [Git 비교](../templates/vault/bootstrap/VERIFY_ORCA.md)를 참고한다.

이 절차는 에이전트를 실행하지 않고도 사용할 수 있다.

## 기기별 동작

- 설정은 사용자 홈의 `~/.config/llm-wiki-framework/paths-<호스트명 해시>.json`에 저장한다. Framework 위치별로 선택한 Vault를, Vault 위치별로 RawStore를 기억한다. 같은 Vault를 선택한 여러 Framework는 해당 Vault의 원본 경로를 공유한다. 경로 설정 파일과 실제 절대경로를 저장소·공유 로그에 복사하지 않는다.
- `python3 .ops/scripts/vault_structure.py paths`는 두 경로를 읽기 전용으로 확인한다. 같은 기기와 같은 위치에서 `setup`을 다시 실행하면 저장값을 검사하고 재사용한다. 다른 컴퓨터·다른 사용자의 홈·새 복제 위치에서는 두 경로를 다시 묻는다.
- 경로 변경은 `python3 .ops/scripts/vault_structure.py setup --reconfigure`를 쓴다. 외장 SSD가 분리되면 기존 위치를 자동 생성하지 않는다. Markdown 작업만 이어가고 원본 대조는 다시 연결한 뒤 수행한다.
- 대화식 터미널이 없는 에이전트는 먼저 `paths`로 상태를 확인한다. 미설정이면 두 경로를 사용자에게 물어 `setup --rawstore "RAW_PATH" --vault "VAULT_PATH"`로 전달한다. 신규 폴더 생성도 확인한 경우에만 `--create-missing`을 추가한다. 초기화 결과는 0 성공, 1 오류, 2 설정 대기·원본 미연결·취소로 구분한다.
- 기존 `create PATH`는 새 폴더에 템플릿만 복사하며 `check PATH`는 구조만 검사한다. 두 명령은 경로 설정을 바꾸지 않는다. 이 설정은 원본 이동·자동 수집·Git 게시를 실행하지 않는다.


## 개인 볼트 클라우드 백업/복원 (선택)

기존 경로 입력 계약을 유지한다. 신규/다른 PC에서 [PersonalVault 백업](../docs/PERSONAL_BACKUP.md)을 안내하고 사용 여부를 확인한다. 이전 개인 ID와 복원 암호를 알고 있으면 새 개인 볼트를 만들기 전 격리된 경로에 restore-remote로 복원한 뒤 personal-setup 연결을 수행한다.
