# AAPF 초기화 복구 지점

- Intent `FW-INIT-01`와 두 역할 확인, 정기 검토 등록 및 주간·월간 실행이 끝났다. 실제 Hook 신뢰와 발화는 확인 대기다.
- 재개 시 [상태](../../STATE.md), [작업](../../TASKS.md), [인수인계](../../HANDOFF.md)와 [검증](../../EVALUATION.md)을 선택적으로 읽는다. [AAPF manifest](../aapf/manifest.json)에서 단계와 읽기 증거를 확인한다.
- Git 복구는 초기화 직전 main과 병합 PR을 기준으로 수행한다. 장비별 예약과 사용량 기록은 Git 제외 영역에 보존한다.
