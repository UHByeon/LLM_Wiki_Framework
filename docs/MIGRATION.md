# Framework 업데이트와 Vault 복구

1. 현재 Framework와 Vault 버전·체크아웃 경로를 확인한다. Vault MAIN은 자기 저장소의 커밋, 미커밋 파일과 로컬 운영 DB의 보존본을 비공개로 남긴다.
2. Framework에서 `python3 .ops/scripts/vault_structure.py check VAULT`를 실행한다. 기기별 기존 설정과 원본 위치를 확인한다.
3. 로컬 릴리스 체크아웃에서 `python3 .ops/scripts/vault_update.py VAULT --from-ref REF`로 변경 대상을 검토한다. `REF`는 실제 적용한 Framework 이전 리비전이다. 사용자가 수정한 파일과 운영 데이터는 별도로 검토한다.
4. 적용은 명시적으로 `--apply`를 지정한다. 생성된 기록 ID로 `--rollback UPDATE_ID`를 먼저 확인한 뒤 필요한 경우 `--apply`를 붙인다. 적용 뒤 사용자가 수정한 경로는 복구 프로그램이 충돌로 표시한다.
5. 현행 승인 정책을 사용자에게 확인하고, 기존 위키는 필요한 문서만 `wiki_candidate.py migrate`로 검토 후보에 올린다. 개별 결정 후 검색을 재구축한다.
6. 구조·링크·회귀와 실제 범위의 승인 취소를 확인한다. 초기화 또는 복구에 영향을 준 하위 경로만 재실행한다.

[KnowledgeVault MAIN용 적용 프롬프트](../bootstrap/KNOWLEDGEVAULT_UPDATE.md)

## 1.3.0-rc.1

기존 Vault의 구조 버전은 그대로이며 사용자 whoami/프로필·raw 원문은 자동 이전하지 않는다. 관리 파일 업데이트 후 [신규 저장소 계약](PERSONAL_RAWSTORE.md)에 따라 별도 경로와 ID를 등록한다. RawStore/Personal DB의 복구점과 실제 원본을 별도 백업한다.


## 1.3.1-rc.1

기존 적용 rev/tag의 복구지점 확보 후 업데이트 계획에서 개인 백업 도구만 추가·갱신하고 사용자 수정은 보존한다. [PersonalVault 전용 백업](PERSONAL_BACKUP.md)은 기본 미활성. 기존 PersonalVault/RawStore를 다시 만들지 않는다. 계정 등록·예약·암호 설정·실제 백업은 운영자 승인 시에만 진행한다.
