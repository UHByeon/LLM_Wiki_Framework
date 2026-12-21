## 15-A.3. 공통 Hook 엔진 및 플랫폼 Adapter

Windows, macOS, Codex, Claude Code, Orca 및 일반 ChatGPT 환경에서 동일한 운영 정책을 활용할 수 있도록 공통 Hook 엔진과 플랫폼별 Adapter를 분리한다.

권장 구조:

```text
.ops/hooks/
├── dispatcher.py
├── registry.json
├── policy.json
├── adapters/
│   ├── codex.py
│   ├── claude.py
│   ├── orca.py
│   └── manual.py
├── handlers/
│   ├── usage.py
│   ├── quota_estimator.py
│   ├── checkpoint.py
│   ├── security.py
│   ├── quality_gate.py
│   ├── agent_handoff.py
│   ├── skill_metrics.py
│   └── task_lifecycle.py
└── tests/
```

위 구조는 초기 설계 예시이다.

프로젝트의 규모 및 실행 환경에 따라 모듈을 통합하거나 다른 실행 언어를 선택할 수 있다.

공통 Hook 엔진의 역할은 다음과 같다.

- 플랫폼별 이벤트 정규화
- 에이전트 역할 및 프로젝트 식별
- 작업 ID 및 이벤트 ID 관리
- 이벤트 중복 제거
- 정책 확인
- 적절한 Handler 선택 및 실행
- 실행 순서 관리
- 상태 및 결과 기록
- 오류 처리
- 재시도 및 복구

플랫폼별 Adapter는 해당 플랫폼의 공식 Hook 입력과 출력 형식을 공통 데이터 구조로 변환한다.

Hook 관련 설계와 운영 방법은 docs/HOOKS.md에 기록한다.

AGENTS.md 및 CLAUDE.md에는 Hook 전체 구현 내용을 삽입하지 않고 관련 스킬 및 문서 경로만 안내한다.

