# 운영 검증

- AAPF 참조 파일의 해시, 사용자 승인, GUI 역할 수와 경로, 문서 인수인계를 확인한다.
- `python3 -m unittest discover -s tests`는 격리된 Hook 입력, 중복 제거, 범위 및 사용량 누적을 검증한다. Vault 구조ㆍ링크ㆍraw 접수 시험도 포함한다.
- `python3 .ops/scripts/qa_review.py weekly`와 `monthly`는 체크아웃의 버전·상태와 생성 참조 무결성을 조회한다.
- 런타임 Hook 신뢰, 지원하지 않는 이벤트, 토큰·구독 사용량의 시점/혼입, 예약의 실제 실행 상태를 구분해 남긴다.
