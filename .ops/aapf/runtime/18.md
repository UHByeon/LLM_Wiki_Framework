# 18. 범용 project-init 스킬 제작 및 재사용

초기화가 완료되면 본 프롬프트를 기반으로 범용 project-init 스킬을 제작한다.

프로젝트에 종속되는 정보와 범용 운영 규칙을 분리한다.

권장 구조:

```text
project-init/
├── SKILL.md
├── templates/
│   ├── INTENT.md
│   ├── SPEC.md
│   ├── PLAN.md
│   ├── AGENTS.md
│   ├── CLAUDE.md
│   ├── STATE.md
│   ├── TASKS.md
│   ├── DECISIONS.md
│   ├── HANDOFF.md
│   ├── ARCHITECTURE.md
│   ├── SOURCES.md
│   ├── EVALUATION.md
│   ├── SKILL_REGISTRY.md
│   ├── USAGE.md
│   └── REVIEW.md
├── scripts/
├── references/
├── policies/
├── adapters/
│   ├── windows/
│   ├── macos/
│   ├── codex/
│   ├── claude/
│   ├── orca/
│   └── chatgpt/
└── README.md
```

실제 구현 시 위 구조를 단순화하거나 조정할 수 있다.

다음 2가지 형태를 반드시 모두 제공한다.

### 형태 1. 독립 실행 가능한 범용 프롬프트

스킬을 설치할 수 없는 환경에서도 사용자가 복사하여 프로젝트 초기화를 수행할 수 있도록 한다.

플랫폼에 종속되는 경로와 기능을 자동 감지하거나 지원 여부를 확인하도록 한다.

### 형태 2. 재사용 가능한 project-init 스킬

Agent Skills 표준과 현재 플랫폼의 공식 스킬 규칙을 준수한다.

Windows ChatGPT/Codex, macOS Orca/Codex, Claude 및 일반 ChatGPT 환경에서 가능한 범위 내에서 재사용할 수 있도록 한다.

특정 기기의 절대 경로, 계정 정보, API Key 및 프로젝트 고유 정보를 범용 스킬에 포함하지 않는다.

스킬을 다른 환경으로 이동했을 때 필요한 초기 설정과 제한 사항을 README.md에 작성한다.

범용 프레임워크를 수정할 때 기존 프로젝트에서 사용 중인 버전과 구분하여 관리한다.

기존 프로젝트의 운영 규칙을 자동으로 덮어쓰지 않는다.

---

