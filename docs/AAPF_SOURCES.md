# AAPF 초기 공식 근거

검토일 2026-12-21. 다음은 현재 호스트 검증과 함께 사용한 근거다.

| 근거 | 적용과 제한 |
|---|---|
| [AI-native SDLC playbook](https://claude.com/resources/articles/the-ai-native-sdlc-playbook), 2026-08-21 | 사용자 검토를 수반한 의도 문서, SPEC 및 PLAN 연결을 적용했다. 조직 전체 자동 배포를 요구하는 근거로 사용하지 않는다. |
| [Anthropic multi-agent research](https://www.anthropic.com/research/multi-agent-research-system), 2025-06-13 | 독립적인 조사 분기를 병렬 처리할 수 있다는 근거다. 제공자의 내부 연구 평가 수치를 Wiki 업무의 예상 효과로 환산하지 않는다. |
| [Codex models](https://learn.chatgpt.com/docs/models), [config](https://learn.chatgpt.com/docs/config-file/config-reference), [Hooks](https://learn.chatgpt.com/docs/hooks) | 프로젝트 신뢰와 Hook 신뢰가 필요하고 사용량은 계측된 값만 기록한다. 설치된 버전의 동작을 우선 확인한다. |
| [Claude Hook 계약](https://code.claude.com/docs/en/hooks), [Agent Skills](https://agentskills.io/specification) | 플랫폼별 이벤트와 설치 위치가 다르다. 설치되어 있지 않은 CLI에는 Hook을 등록하지 않는다. |
| [Orca 상태 Hooks](https://orca.dev/docs/agents/hooks-memory), [시간별 사용 한도](https://orca.dev/docs/agents/usage-tracking), [자동화 CLI](https://orca.dev/docs/cli/automations) | 현재 호스트의 상태 Hook과 프로젝트 AAPF Hook 검증을 구분한다. 네이티브 자동화의 실행 권한은 CLI에서 확인한다. |
| [grill-me](https://www.skills.sh/mattpocock/skills/grill-me), [grilling](https://www.skills.sh/mattpocock/skills/grilling), [grill-with-docs](https://www.skills.sh/mattpocock/skills/grill-with-docs), [find-skills](https://www.skills.sh/vercel-labs/skills/find-skills) | 공식 grill-me는 grilling에 위임한다. 영역 문서 동시 편집은 이번 인터뷰의 필수 요구가 아니다. find-skills 기존 설치를 재사용했다. |
| [OpenAI API 단가](https://developers.openai.com/api/docs/pricing), [Claude API 단가](https://platform.claude.com/docs/en/about-claude/pricing) | 실제 모델에 일치하는 API 단가만 환산한다. 구독 금액 및 계정 한도와 분리한다. |
