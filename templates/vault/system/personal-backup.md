# PersonalVault 전용 암호화 백업

## 범위와 결정

사용자 승인에 따라 Google Drive는 **PersonalVault 전용 보조 저장소**이다. 별도 승인하지 않은 KnowledgeVault, Framework, 개발 프로젝트, 전체 RawStore, 원본 카탈로그, 사용자 Home, Git 저장소, 계정 설정은 업로드하지 않는다. 일반/프로젝트 자료의 기존 비공개 GitHub 승인 절차는 유지한다. 원본 중앙 저장소는 로컬 외장 SSD/NAS 등 별도 백업을 운영자가 관리한다.

PersonalVault의 일반 파일·빈 폴더와 개인 RAW/위키/각 생활 영역, 필수 진입점, 승인·권한 데이터는 백업한다. 개인 원본(PDF 등)은 기본 0개. 해당 개인 볼트의 **완료된** RawStore personal route·정확한 ID·원본 SHA256과 추출 매니페스트를 모두 확인한 뒤 SHA별 명시 선택만 포함한다. 미완료, 원본만 존재, equivalent alias, 다른 개인 볼트, knowledge/project route는 거절한다. 선택 해제는 이후 스냅샷만 적용; 과거 백업에서 원본이 자동 삭제되지는 않는다.

개인 파일에 대한 추가 개별 승인 대신 사용자가 이 백업 정책을 켜는 것을 전체 허용 영역에 대한 승인으로 삼는다. 숨김 디렉터리/파일은 필수 .gitignore 및 .personal-runtime/profile.sqlite3 외 제외, .obsidian 등 기기 상태·캐시·SQLite 보조 파일·일부 키/토큰/환경설정 파일명도 제외한다. 제외 정책은 완전한 비밀 탐지기가 아니다. 인증 키·API 토큰·복원 암호는 반드시 PersonalVault 밖에 보관한다. 링크, 특수 파일, 중첩 Git/Vault/RawStore, 대소문자 충돌, 다른 파일시스템 마운트는 거부한다. 개인정보가 들어 있는 백업은 기본적으로 평문 공유하지 않는다.

## 최초 설치 또는 기존 Vault 업데이트

기존 경로와 개인 볼트를 먼저 등록한 상태에서 KnowledgeVault 루트의 도구를 사용한다. 신규 설치에서 운영자에게 백업 사용 여부를 묻고 미승인이면 아무 작업도 하지 않는다. 기존 Vault는 [기존 업데이트 안내](../bootstrap/VERIFY_ORCA.md)의 검증 절차를 따른다.

1. POSIX 로컬 파일시스템에서 Python 3.10+, restic 0.17.0 이상(최신 안정판 권장), rclone을 설치·검증한다. 예: macOS Homebrew의 `brew install restic rclone` (운영자가 설치 승인). 도구는 설치·OAuth 로그인·비용 결제를 자동 실행하지 않는다.
2. 운영자가 `rclone config`로 전용 Google Drive remote를 구성·인증한다. `rclone listremotes --long`에서 이름과 유형 drive를 확인. 환경 변수로 원격 대상·비밀번호 명령 등을 덮어쓰지 않는다. Google Drive 종류가 아닌 remote는 거절한다.
3. 고유한 충분히 강한 restic 암호를 개인 암호 관리 도구에 별도 보관한다. 운영자 전용 0600 일반 암호 파일을 Git/모든 볼트/RawStore/백업 state 폴더 밖에 만든다. 암호 그 자체를 CLI, 채팅, Git, 백업 안에 기록하지 않는다. 분실 시 암호화 백업은 복구할 수 없다.
4. 사용자 확인 후 다음 순서. NAME은 선택한 전용 rclone remote명, PATH는 로컬 암호 파일 위치다. setup은 정책만 등록하고 init은 **처음 한 번만** 원격 저장소를 만든다. 기존 repo는 init을 반복하지 않는다.

```sh
python3 system/tools/wiki_backup.py status
python3 system/tools/wiki_backup.py setup --remote NAME --password-file PATH --enable
python3 system/tools/wiki_backup.py init
python3 system/tools/wiki_backup.py backup
python3 system/tools/wiki_backup.py snapshots
python3 system/tools/wiki_backup.py check
python3 system/tools/wiki_backup.py restore-test
```

복원용 **PersonalVault ID**(status 결과), Google Drive 계정/remote 이름, 암호의 복구 정보를 별도 안전한 기록에 남긴다. snapshot ID는 목록에서 나중에 확인할 수 있다. 정책은 기존 기기별 설정과 분리된 개인 ID별 로컬 0700 디렉터리에 설정/상태를 기록한다. restic 암호화 저장소는 remote의 `LLM-Wiki-Personal/<개인 ID>` 전용 경로. 다른 대상은 전달하지 않는다. 설정 변경은 기존 값을 조용히 덮어쓰지 않고 별도 운영자 검토를 요구한다. 원격 삭제/forget/prune, 보존기한, 비용 자동 변경은 구현하지 않는다.

## 선택 원본

```sh
python3 system/tools/wiki_rawstore.py inventory --personal
python3 system/tools/wiki_backup.py select --add FULL_SHA256
python3 system/tools/wiki_backup.py selection
python3 system/tools/wiki_backup.py select --remove FULL_SHA256
```

운영자만 실제 목록을 읽고 대상별 선택을 수행한다. 원본 선택 SHA와 파일 내용은 로컬/암호화된 스냅샷에만 둔다. 같은 원본을 중복 선택하지 않는다. 선택된 원본이 누락·훼손되거나 다른 저장소로 연결되면 전체 신규 백업 시도가 실패한다. 선택 원본이 없다면 외장 RawStore가 분리된 상태에서도 개인 볼트만 백업 가능하다. 로컬 원본은 삭제하지 않는다.

## 자동화·장애 감지

```sh
python3 system/tools/wiki_backup.py schedule-install
python3 system/tools/wiki_backup.py tick
python3 system/tools/wiki_backup.py status
python3 system/tools/wiki_backup.py disable
```

명시적 schedule-install은 macOS 사용자 LaunchAgent만 등록한다. 매시간 due 확인: KST 기준 매일 백업, 매주 restic 구조+데이터 5% 표본 확인, 매월 최신 완료 스냅샷 전량 격리 복원·SHA256·SQLite 검사. 이미 성공한 슬롯은 재실행하지 않으며 실패 다음 wake에서 재시도한다. 실제 등록/첫 실행/알림은 Mac에서 확인한다. 동시 실행은 파일 lock으로 거절한다. 실패·용량 부족은 고정 사유 및 로컬 상태에 기록하고 macOS tick에서 개인정보 없는 알림을 요청한다(실제 표시 권한은 확인 필요). disable은 새 전송만 중지한다. 기존 백업, LaunchAgent, 원격 파일은 삭제하지 않는다. Mac sleep/off 동안 새 로컬 자료는 업로드되지 않는다. GitHub Actions에는 개인 접근 권한·암호를 추가하지 않는다. 별도 승인된 보안 환경에서만 원격 암호화 백업을 점검할 수 있다.

일관된 private staging에 복사하고 각 파일 해시, 구조, 원본과 추출 배치, SQLite Online Backup API와 integrity/foreign-key 검사를 거친다. restic이 암호화 및 내용 기반 중복 제거를 수행한다(매번 로컬 복사/해싱은 필요하며 전송은 restic dedup에 따름). restic 실패나 부분 백업은 완료 태그 부여하지 않으며 복원 목록에도 포함하지 않는다. 정상 종료/포착 가능한 중단은 임시 plaintext staging을 정리한다. SIGKILL/전원 장애는 보장 불가. status의 잔여 staging을 운영자가 확인하고, 활성 작업이 없음을 확인한 뒤 전용 state 밖으로 유출 없이 직접 정리한다. 암호화된 로컬 APFS 사용 및 충분한 로컬 용량 권장. 데이터 전체와 DB 사이의 앱 단위 원자적 스냅샷은 보장하지 않으므로 대규모 변경 작업은 완료 후 백업한다. 비협조적인 동일 OS 사용자/악성 프로세스는 별도 강제 격리되지 않는다.

## 복원

기존 등록 기기에서 완료 스냅샷을 **새로운 로컬 폴더**로 복원한다. 기존 볼트 및 RawStore, Git, 기기 설정 또는 그 하위/상위 경로를 복원 대상으로 사용하지 않는다.

```sh
python3 system/tools/wiki_backup.py snapshots
python3 system/tools/wiki_backup.py restore --snapshot FULL_SNAPSHOT_ID --destination NEW_RESTORE_FOLDER
```

새 컴퓨터에는 Framework 및 KnowledgeVault 도구를 먼저 설치/갱신한다. 기존 개인 볼트 등록 전에도 선택한 Google Drive remote를 설정하고 복원 암호를 별도 가져온 후 다음 명령으로 완료 스냅샷을 확인·복원할 수 있다:

```sh
python3 system/tools/wiki_backup.py remote-snapshots --personal-id PERSONAL_ID --remote NAME --password-file PATH
python3 system/tools/wiki_backup.py restore-remote --personal-id PERSONAL_ID --remote NAME --password-file PATH --snapshot FULL_SNAPSHOT_ID --destination NEW_RESTORE_FOLDER
```

복원 폴더에는 PersonalVault/, originals/(선택 SHA 파일), manifest.json이 있다. 복원 시 정본 식별자, 완전한 파일 및 디렉터리 목록, 해시, 승인 DB 및 선택 원본의 완성 매니페스트를 검증한다. 검증되지 않은 데이터를 기존 위치에 적용하지 않는다. `NEW_RESTORE_FOLDER/PersonalVault`를 기존 personal-setup으로 연결하고 등록 ID 유지 확인. 운영 중인 볼트를 덮어쓰지 않는다.

원본 전체 RawStore는 같은 외장 디스크나 별도 백업에서 연결한다. 선택한 원본만 남아 있는 경우 다음 명령은 **새로운 별도 제한 RawStore**를 생성하여 선택 개인 원본의 정본 해시·route를 복구한다. 기존 RawStore에 병합하지 않고, 일반/프로젝트 원본과 카탈로그가 복구되었다고 표시하지 않는다:

```sh
python3 system/tools/wiki_backup.py rebuild-selected --bundle NEW_RESTORE_FOLDER --new-rawstore NEW_LIMITED_RAWSTORE
```

기존 일반/프로젝트 원본 복구가 별도로 필요한 상황에서는 원본 저장소를 새 것으로 조용히 전환하지 않는다. 개인 ID가 맞아도 권한/동기화 상태를 실제로 확인하고 사용한다. 이전 암호화 스냅샷은 사용자 승인 없이는 삭제하지 않는다.
