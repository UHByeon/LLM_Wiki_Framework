# 프로젝트 아키텍처

[프레임워크 구조와 운영 경계](docs/ARCHITECTURE.md)를 사용한다. 초기 팀은 MAIN과 독립 QA다. 단순 업무는 MAIN이 처리하고 중요한 변경은 별개 채팅에서 검증한다. 현재 Codex 구성을 사용할 때 실측 사용량으로 재평가한다.

승인 기록과 원본은 Vault가 관리한다. 수집, 검색, Dashboard 도구는 현재 승인 범위를 공통 저장소에서 확인한다. 공개 예약에는 고정 Git 트리와 합성 Vault만 사용한다. [실행 구성](docs/SECOND_BRAIN.md) · [예약 구성](docs/AUTOMATION.md)
