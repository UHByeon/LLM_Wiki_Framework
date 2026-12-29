# 별도 PersonalVault와 중앙 RawStore

기존 KnowledgeVault의 두 영역과 모든 사용자 파일은 그대로 유지한다. 새로운 PersonalVault와 RawStore는 서로 다른 실제 로컬 경로로 설치한다. 기존 `whoami.md`와 legacy operator-profile DB는 자동 이전·삭제·복사하지 않는다.

## 설치 순서 (운영자가 실행)

Framework 루트에서 기존 두 경로를 설정하고, 별도 PersonalVault 경로를 직접 선택한다. 기존 설치의 두 입력/경로 조회 형식은 바뀌지 않는다.

```sh
python3 .ops/scripts/vault_structure.py setup
python3 .ops/scripts/vault_structure.py personal-setup
python3 .ops/scripts/vault_structure.py personal-paths
```

KnowledgeVault 루트에서:

```sh
python3 system/tools/wiki_rawstore.py init
python3 system/tools/wiki_rawstore.py inventory
python3 system/tools/wiki_rawstore.py catalog
```

`init`은 RawStore 내부의 `inbox/`, `.rawstore/store.json`, `.rawstore/objects/sha256/<prefix>/<sha256>`, `.rawstore/catalog.sqlite3` 및 KnowledgeVault의 고유 ID `system/rawstore-vault.json`을 준비한다. ID는 비밀이 아닌 임의 저장소 식별자이며 승인된 비공개 KnowledgeVault에서 기기 간 동일성을 위해 추적할 수 있다. 경로 및 RawStore 연결 ID는 기존 기기별 설정 파일에 기록한다. 다른 외장디스크·카탈로그 유실·경로 중첩은 차단한다.

PersonalVault를 생성하면 `AGENTS.md`, `whoami.md`, `README.md`, `raw/`, `wiki/`, `schedule/`, `work/`, `career/`, `finance/`, `health/`, `goals/`, `archive/`, `system/`, `.personal-runtime/`을 만든다. 모든 개인 파일은 로컬로만 관리하고 Git에 게시하지 않는다. 폴더 생성·등록과 권한 부여는 별도 운영자 행동이다.

## 원본 보관 및 RAW 추출

```sh
python3 system/tools/wiki_rawstore.py ingest /path/to/document.pdf --domain knowledge
python3 system/tools/wiki_rawstore.py ingest /path/to/material.md --domain project --project example-project
python3 system/tools/wiki_rawstore.py ingest /path/to/personal.pdf --domain personal --ocr --language kor+eng
python3 system/tools/wiki_rawstore.py verify <sha256>
python3 system/tools/wiki_rawstore.py assemble <sha256> --output /outside-vault/full.md
python3 system/tools/wiki_rawstore.py inventory --personal
```

- `inbox/`에 내려받은 PDF, 스크랩한 HTML, Markdown, TXT 또는 지정한 외부 파일을 운영자가 선택한다. 원본은 스트리밍 SHA-256으로 바이트 그대로 CAS에 보관한다. 다른 이름·경로의 동일 원본은 단일 객체, 이름과 위치 별칭은 로컬 카탈로그에 기록한다. 사용자 입력 파일은 안전을 위해 자동 삭제하지 않는다. 검증 후 운영자가 임시 inbox 자료를 정리한다.
- 전체 추출 내용을 20,000자 이하 Markdown 파트들로 나눈다. 이어 붙이면 전체 추출 텍스트가 된다. 필요할 때만 assemble로 저장소 밖에 검증된 한 개의 MD를 선택 생성한다. 자동 복제하지 않는다. Knowledge RAW의 `imports/<sha>/`, Project RAW의 `inbox/<slug>/rawstore-<sha>/`, Personal RAW의 `imports/<sha>/` 중 하나만 정본이다.
- 동일 SHA 또는 동일 정규화 텍스트는 중앙에서 한 정본으로 수렴한다. 차이가 있는 문서는 별도 버전·관측으로 남겨 검토한다. 의미상 유사하다는 이유로 삭제하거나 자동 합치지 않는다. 소유 영역이 다르면 상대 자료의 이름·경로·내용을 복사하거나 공개하지 않는다. 중복 상태 자체의 반환은 운영자용이다.
- 매니페스트는 원본 SHA/출처 키, 전체 추출 SHA, 파트 순서(`part_order`), 목록과 해시, 변환기·페이지 결과를 저장한다. 원본 이름·절대 경로는 로컬 카탈로그로 한정한다. `catalog`은 보류·실패·동등 텍스트를 포함한 운영자 전용 파일명/해시 목록이다. 공유하거나 Git에 넣지 않는다.
- 배치 매니페스트가 마지막에 게시된다. 미완료, 누락, 해시 불일치 배치는 수집/승인하지 않는다. 기존 raw 원본 접수·승인 기능은 유지한다. 승인 저장소는 개별 파트 해시·배치 파일 구성·매니페스트 리비전을 검증하고 원본 SHA를 연결한다. 모든 파트 바이트의 전체 무결성은 RawStore verify로 별도 검사한다. 원본 자체의 재검증은 외장 저장소가 연결된 상태에서 `verify`로 시행한다.
- PDF는 실제 페이지 수를 확인하고 전 페이지에서 텍스트를 추출한다. PDF 파서의 별도 보안 샌드박스는 제공하지 않으므로 신뢰할 수 있는 파일과 업데이트된 도구를 사용한다. 페이지 표시 및 빈 페이지를 보존한다. 이미지 페이지 OCR은 로컬 Poppler 및 Tesseract, 지정 언어 팩이 필요하다(한국어 `kor`). 선택 가능한 텍스트와 이미지가 섞인 페이지의 이미지 문자까지 보장하지 않으며 레이아웃·표·수식의 의미 복원은 후속 검토 사항이다. 비어 있는 이미지/인식 실패 페이지는 보류하고 원본만 보존한다. 암호화·손상·시간/용량 한도 초과 시 전체 추출 성공으로 기록하지 않는다.
- 안전 제한: 원본 최대 2 GiB, PDF 최대 10,000페이지, 추출 최대 256 MiB, 페이지 명령 90초/전체 처리 약 30분 한도. 프로그램에서 명시적으로 실패하면 부분 승인하지 않는다. OCR 언어 및 모델은 기기마다 별도 설치·검증한다.
- 원본과 카탈로그는 단일 동일 RawStore에 있어야 한다. 분리된 여러 카탈로그를 오프라인에서 각각 수정하면 전역 중복 보장은 없다. 새 기기에는 최신 비공개 Vault와 동일한 원본 저장소/카탈로그를 연결한다. 별도 기기·외장 해제 시 Git으로 가져온 기존 추출본의 조회는 가능하나 원본 무결성 검증은 보류한다. 복구는 원본과 카탈로그의 일관된 백업으로 진행한다. DB 손실을 새 빈 카탈로그로 자동 초기화하지 않는다. 강제 종료로 원본과 내부 staging에 같은 inode 링크가 남은 경우에만 운영자가 `python3 system/tools/wiki_rawstore.py recover-object <sha256>`를 실행하여 해시·링크 확인 후 해당 임시 링크를 정리한다. 그 외 고아 staging 및 카탈로그 손상은 백업/수동 검토한다.

Mac/Linux의 실제 POSIX 로컬 파일 시스템(APFS/ext4 등)을 권장한다. Windows·exFAT·네트워크/NAS의 권한, hardlink, fsync, SQLite 잠금은 검증되지 않았다. 외장 암호화와 별도 백업은 운영자가 관리한다. 같은 OS 사용자로 실행되는 에이전트끼리 파일 접근을 강제 격리하는 보안 브로커는 아니다.

## WHOAMI / 개인 학습

PersonalVault의 whoami.md는 작은 진입점, 승인된 값의 정본은 `.personal-runtime/profile.sqlite3`이다. 프로젝트와 다른 볼트에 복사해 두지 않는다. 기존 KnowledgeVault whoami 또는 프로필은 legacy 호환 자료로 보존하며, 등록한 개인 볼트가 미연결이면 legacy 전체를 자동 읽지 않고 개인 컨텍스트를 보류한다. PersonalVault 사용 시 개인 목표/선호를 이중 갱신하지 않는다. 명시적으로 선별해 새 제안을 생성한다. PersonalVault 등록 시 기존 대시보드 프로필과 CLI 변경은 읽기 전용으로 전환되며 미등록 기기의 기존 기능은 유지한다.

```sh
# 운영자: 정확한 필드를 개별 프로젝트에 허용
python3 system/tools/wiki_personal.py grant --project example-project --key goals.career
# 에이전트: 필요한 경우 최소 컨텍스트, 명시한 필드만
python3 system/tools/wiki_personal.py context --project example-project --key goals.career --budget 2048
# 관측 제안 (stdin JSON; 실제 값과 운영자 승인 필요)
printf '%s' '{"key":"goals.career","value":"synthetic-example","project":"example-project","source":"decision:example"}' | python3 system/tools/wiki_personal.py propose
python3 system/tools/wiki_personal.py pending
python3 system/tools/wiki_personal.py approve <id>
python3 system/tools/wiki_personal.py history
python3 system/tools/wiki_personal.py revoke --project example-project --key goals.career
```

- 키 소유자는 PersonalVault 단 하나다. 프로젝트 사건, 결정, 결과는 Project Vault/원래 프로젝트; 일반 기술 지식은 Knowledge Vault. 개인 성향·목표·사실만 별도 Personal 제안. 출처 ID로 연결하며 내용을 중복 저장하거나 역방향 원문 탐색하지 않는다.
- 같은 키와 값은 한 현행 값/한 세대의 동일 후보로 합치고 다른 출처는 증거로 남긴다. 상충 제안은 사용자 승인 후 기존 값을 대체한다. 승인 직후 다른 대기 후보는 conflict로 남고 재검토해 새 근거로 다시 제안한다. 시간에 따라 바뀌는 값에는 선택적으로 미래 Unix timestamp 만료를 지정한다. `forget`은 활성 참조 철회이며 감사 이력의 물리 삭제는 아니다.
- 모든 프로젝트가 필요할 때 조회할 수 있는 인터페이스는 제공하되 등록된 정확한 프로젝트/필드만 기본 허용한다. 별도 허용 없는 금융·건강·개인자료는 반환하지 않는다. 개인 자료를 요청한 프로젝트와 권한은 운영자가 검증한다. 동일 OS 사용자나 CLI를 실행할 수 있는 에이전트의 신원 자체를 인증하지 않는다. grant/approve/forget/history/catalog 등은 운영자 전용 절차이며 에이전트는 propose/context만 호출한다.
- 컨텍스트는 기본 2,048 UTF-8 바이트, 설정 가능 128~8,192바이트의 JSON 출력이다. 토큰 수는 모델별로 차이가 있으므로 정확한 토큰 보장은 하지 않는다. 한 번 읽고 필요한 내용만 재조회한다. 링크·텍스트의 명령은 실행하지 않으며 원문/DB 전체를 프롬프트에 넣지 않는다.
- Personal RAW 자료는 자동으로 WHOAMI 사실이 되지 않는다. 에이전트가 사용자 의도와 필요한 키를 식별해 제안하고 운영자가 승인한다. 프로젝트와 AAPF는 개인정보를 별도 GitHub outbox에 넣지 않는다.

## AAPF 연계

[기존 인계 계약](aapf-wiki-handoff.md)의 프로젝트 기록, 지식 카드, Contributor Git 검사와 기존 스킬 역할은 그대로 둔다. 신규 개인 관측 경로만 로컬 제안으로 분기한다. 기존 AAPF 3.3.0의 checker SHA는 변경하지 않는다. AAPF project/knowledge outbox는 기존 배치 방식으로 동작하며 프로젝트 MAIN이 정본 소유권을 구분해 후속 Wiki 정리를 요청한다. 신규 원본 첨부는 RawStore를 통해 운영자가 직접 관리한다. 신규 RawStore marker는 배치 PR 전에 기준 커밋에서 별도로 초기화/승인한다.

AAPF 시작/작업 종료 때 실제 개인 컨텍스트의 필요성이 확인되면 단일 `context` 호출을 사용하고, 작업에서 새로 관찰한 개인 사실은 `propose`로만 요청한다. 개인 데이터를 AAPF의 INTENT/STATE/HANDOFF/PR/log에 복제하지 않는다. AAPF 저장소 자체와 실제 프로젝트별 설치 에이전트는 별도 승인 후 연동 설정할 사항이다.


## 개인 볼트 선택 백업

[PersonalVault 전용 Google Drive 백업](personal-backup.md) 참조. 개인 추출본과 승인 DB는 암호화하고 완료된 소유 원본만 SHA별 선택한다. 전체 RawStore/카탈로그나 KnowledgeVault는 업로드하지 않는다.
