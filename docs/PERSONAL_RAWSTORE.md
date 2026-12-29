# Personal Vault / RawStore 확장

[설치·운영·복구와 권한 계약](../templates/vault/system/personal-rawstore.md)을 따른다. 구조 버전 1.0.0의 KnowledgeVault는 유지하고 별도 생성하는 로컬 PersonalVault와 RawStore를 추가한다.

- RAW 정본: 원본 파일 = RawStore, 최대 하나의 정제 전 Markdown 배치 = 해당 소유 Vault.
- 개인 정본: 승인·만료·철회 가능한 개인 사실, 접근할 프로젝트/필드 범위를 별도 관리.
- 의미 유사도는 삭제 근거가 아니다. 기존 SQLite/Graphify와 검색 및 승인 경로는 그대로 이어진다.
- 기존 파일 변경·삭제 없이 새 도구를 추가한다. 이전 개인 기록/기존 raw의 자동 이동 및 Git 이력 삭제는 수행하지 않는다.
- 정식 배포 전 실제 Mac 외장 저장소, 한국어 OCR, 운영 Vault 및 AAPF 설치 프로젝트를 각각 검증한다.


## 선택 백업

PersonalVault는 [개인 전용 암호화 Google Drive 백업](PERSONAL_BACKUP.md)을 명시 opt-in으로 사용할 수 있다. 선택한 개인 원본만 포함 가능하며 전체 RawStore는 제외된다.
