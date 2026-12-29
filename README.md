# LLM Wiki Framework

LLM Wiki Framework는 사용 승인을 받은 원본을 서로 연결된 Markdown 지식 노트와 프로젝트 기록으로 정리하는 절차를 제공한다. 기본 Obsidian Vault 템플릿, 재사용 가능한 MAIN·위키 연계 에이전트(Liaison)·QA 프롬프트, 원본 접수 검증, 로컬 검색과 그래프 구성 방법을 포함한다. 프레임워크 저장소에는 공통 규칙과 빈 Vault 템플릿을 둔다. 실제로 사용하는 Vault는 별도 저장소에 두고 내용에 맞는 접근 권한을 설정한다.

## 시작하기

1. 이 저장소를 복제하거나 내려받고 Python 3.10 이상을 사용한다.
2. `python3 .ops/scripts/vault_structure.py setup`을 실행한다. 기기별 RawStore와 KnowledgeVault의 루트를 입력한다. 기존 Vault는 검사하고 그대로 사용하며, 새 폴더 생성은 확인 후 진행한다.
3. Obsidian에서 선택한 KnowledgeVault를 열고 [Vault 최초 실행 안내](templates/vault/bootstrap/FIRST_RUN.md)를 따른다. 의존성 확인과 기존 Vault 연결은 [초기 구성 안내](bootstrap/README.md)를 참고한다.
4. `python3 .ops/scripts/vault_structure.py check ../KnowledgeVault`를 실행해 Vault 구조를 확인한다. 이 명령은 파일을 읽기 전용으로 검사한다.

`python3 -m unittest discover -s tests`, `python3 -m unittest discover -s templates/vault/tests`, `python3 -m unittest discover -s examples/wiki-review`로 템플릿, 기기별 경로, 지식 처리, 기존 원본 접수 및 예제를 검증한다. [Vault 표준](docs/VAULT_STRUCTURE.md), [아키텍처](docs/ARCHITECTURE.md), [현재 버전](VERSION)을 참고한다.

## 새 검토판

[세컨드브레인 운영](docs/SECOND_BRAIN.md)은 증분 접수, 사용자 승인, 통합 검색, 로컬 Dashboard를 연결한다. 설치된 Vault를 옮기거나 갱신할 때는 [마이그레이션 안내](docs/MIGRATION.md)에서 기존 파일과 승인 기록의 보존 절차를 확인한다. 공개 Framework의 [예약과 클라우드 검증](docs/AUTOMATION.md) 및 [검증 범위](docs/RELEASE_CHECKLIST.md)는 별도로 확인할 수 있다.

## PersonalVault와 원본 중앙 보관

[PersonalVault·RawStore 설치/운영](docs/PERSONAL_RAWSTORE.md)을 참고하여 기존 두 경로 설정 후 별도 개인 볼트를 등록한다. 원본과 개인 관측은 자동 GitHub 게시하지 않는다.


## PersonalVault 전용 백업 (선택)

[개인 백업 및 복원](docs/PERSONAL_BACKUP.md)으로 PersonalVault만 Google Drive 암호화 백업을 선택할 수 있다. RawStore 전체 및 일반·프로젝트 지식은 클라우드 백업 대상이 아니다. 선택 원본, 무결성 검증, 새 기기 복원, 예약은 운영자 승인 후 사용한다.
