## 15-A.8. 이벤트 데이터 및 중복 방지

모든 Hook 이벤트는 가능한 경우 다음 공통 데이터 구조로 기록한다.

- Event ID
- Event Type
- Project ID
- Provider
- Platform
- Platform Version
- Session ID
- Turn ID
- Task ID
- Agent ID
- Parent Agent ID
- Agent Role
- Model
- Reasoning Effort
- Timestamp
- Handler Version
- Execution Status
- Error Code
- Duration
- Data Source

같은 이벤트가 여러 번 전달되거나 재시도되더라도 실제 업무 및 사용량이 중복 처리되지 않도록 Idempotency를 적용한다.

플랫폼이 제공하는 고유 ID를 우선 사용한다.

고유 ID가 없는 경우 안정적인 복합 식별자 및 중복 검증 방식을 사용한다.

로그 형식 변경 및 플랫폼 업데이트에도 대응할 수 있도록 데이터 스키마를 버전 관리한다.

