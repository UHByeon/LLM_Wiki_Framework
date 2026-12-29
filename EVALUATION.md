# 운영 검증

- AAPF 참조 파일의 해시, 사용자 승인, GUI 역할 수와 경로, 문서 인수인계를 확인한다.
- `python3 -m unittest discover -s tests`는 격리된 Hook 입력, 중복 제거, 범위 및 사용량 누적을 검증한다. Vault 구조ㆍ링크ㆍraw 접수 시험도 포함한다.
- `python3 .ops/scripts/qa_review.py weekly`와 `monthly`는 체크아웃의 버전·상태와 생성 참조 무결성을 조회한다. 모든 주기에서 참조 해시나 지침 트리 경로가 일치하지 않으면 JSON 근거를 출력하고 종료 코드 1을 반환한다.
- 런타임 Hook 신뢰, 지원하지 않는 이벤트, 토큰·구독 사용량의 시점/혼입, 예약의 실제 실행 상태를 구분해 남긴다.
- 차기 검토판은 `python3 -B -m unittest discover -s templates/vault/tests`로 합성 Vault를 검사한다. 전용 Python에서 로컬 모델을 사용한 실제 임베딩 테스트와 검색 벤치마크도 수행한다. [검증 체크리스트](docs/RELEASE_CHECKLIST.md)
