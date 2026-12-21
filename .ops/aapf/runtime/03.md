# 3. 최초 공식 자료 조사 및 근거 기반 설계

## 3.1. 공식 자료 조사

최초 실행 시 프로젝트에 적용할 운영 방식을 결정하기 위해 최신 자료를 조사한다.

최우선 조사 대상은 다음과 같다.

### OpenAI

- Codex 공식 문서
- Codex 설정 및 사용 방법
- AGENTS.md 공식 사용 방식
- 스킬 및 Hook 공식 사용 방식
- 멀티 에이전트 및 서브에이전트 운영 방법
- 모델별 컨텍스트 및 추론 수준
- 사용량 및 API 과금 정책
- 공식 엔지니어링 블로그
- 공식 발표 및 YouTube 영상

### Anthropic

- Claude Code 공식 문서
- Claude.md, CLAUDE.md 및 메모리 관리 방식
- 스킬 및 Hook 운영 방법
- 에이전트 및 오케스트레이션 관련 공식 자료
- 컨텍스트 엔지니어링 관련 자료
- 평가 및 피드백 루프 관련 자료
- 공식 엔지니어링 블로그
- 공식 발표 및 YouTube 영상

### 기타

- 현재 사용 중인 오케스트레이션 플랫폼의 공식 문서
- 관련 학술 논문 및 기술 보고서
- Agent Skills 공식 표준
- Matt Pocock의 에이전트 운영 및 스킬 관련 자료
- Vercel Labs의 스킬 관련 자료
- 신뢰할 수 있는 전문가 발표 및 실제 사례

반드시 다음 자료를 검토한다.

- Anthropic: The AI-native SDLC playbook
- Anthropic: How we built our multi-agent research system
- Matt Pocock: grill-me 및 관련 스킬
- Vercel Labs: find-skills
- Skills.sh

참조 URL:

- https://claude.com/resources/articles/the-ai-native-sdlc-playbook
- https://academy.claude.com/courses/ai-native-sdlc-playbook
- https://www.anthropic.com/research/multi-agent-research-system
- https://developers.openai.com/codex/
- https://github.com/mattpocock/skills
- https://github.com/vercel-labs/skills
- https://skills.sh/

## 3.2. 자료 신뢰도 및 근거 관리

자료의 우선순위는 다음과 같다.

1. 공식 기술 문서 및 공식 설정 명세
2. 공식 연구 및 엔지니어링 발표
3. 검증 가능한 학술 논문 및 기술 보고서
4. 실제 오픈소스 구현 및 재현 가능한 실험
5. 전문가 발표 및 YouTube 영상
6. 커뮤니티 의견 및 경험담

다음 사항을 기록한다.

- 자료 제목
- 출처 및 URL
- 발표일 및 확인일
- 적용 가능한 모델 및 플랫폼 버전
- 핵심 주장
- 실험 조건
- 프로젝트에 적용할 수 있는 사항
- 적용하기 어려운 사항
- 한계 및 불확실성

자료를 SOURCES.md에 저장한다.

확인되지 않은 정보를 사실처럼 기록하지 않는다.

기존 공식 자료보다 새로운 공식 자료가 존재하는지 확인한다.

공식 연구에서 특정 작업에 효과가 있었다는 사실을 모든 프로젝트에 일반화하지 않는다.

---

