# PersonalVault 전용 Google Drive 백업 (1.3.1-rc.1)

[실행·권한·복원 계약](../templates/vault/system/personal-backup.md)과 [기존 저장소 계약](PERSONAL_RAWSTORE.md)을 함께 사용한다.

- 개인 볼트의 개인 기록·RAW 추출본·Wiki·승인/권한 SQLite DB를 선택한 Google Drive에 restic으로 **암호화 백업**한다. 기본 비활성화. 사용자가 계정, 백업 경로 및 암호 파일을 직접 설정한다.
- 기존 KnowledgeVault, 프로젝트 저장소, Framework, RawStore 카탈로그·객체 전체는 백업 대상이 아니다. RawStore의 해당 PersonalVault 소유 완료 원본 중 운영자가 SHA-256으로 명시 선택한 것만 포함한다.
- 기존 승인, 등록 ID, 지식/프로젝트 GitHub 게시 및 원문 검증은 그대로 유지한다. 개인 자료/GitHub 공개 검토/중앙 QA의 경계는 변하지 않는다.
- 새 PC는 Google Drive의 암호화 저장소에서 검증된 스냅샷을 새 경로에 복원한 다음 기존 개인 볼트 등록 절차로 연결한다. 운영 중인 DB나 RawStore에 직접 덮어쓰지 않는다.
- 백업 정책과 예약은 운영자의 선택. 공개 GitHub Actions는 합성 fixture만 검사한다. Mac이 꺼져 있으면 새 로컬 자료 백업은 불가능하다.
- 실제 Google Drive 인증, restic 설치, macOS launchd 실행·알림, 운영 자료 복원은 현장 검증 항목이다.
