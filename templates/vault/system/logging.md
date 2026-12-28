# 위키 MAIN 작업 로그

Vault 루트의 [log.md](../log.md)는 MAIN이 다음 세션에서 최근 작업과 결과·근거 위치를 찾는 시간순 기록이다. 진행 중인 일과 재개 조건은 [state.md](./state.md)에, 상세 판단과 검증은 프로젝트 기록·배포 PR에 남긴다.

## 사례에서 가져온 규칙

- 카파시는 내용 목차와 별개로 작업 종류와 날짜가 일정한 시간순 로그를 권한다. 인제스트·질의·점검의 최근 이력을 에이전트가 일정한 접두어로 찾도록 한다. [카파시 LLM Wiki 원문](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)
- Astro-Han의 구현 예시는 원본과 갱신된 대상, 인제스트 판정, 보존한 질의 답변, 점검 결과를 로그에서 확인할 수 있게 한다. [Astro-Han 로그 예시](https://github.com/Astro-Han/karpathy-llm-wiki/blob/main/examples/log-sample.md)
- Claude Obsidian은 저장·인제스트에서 페이지·목차와 로그를 함께 검증하고 기존 항목을 보존한다. Hermes는 재개할 때 최근 로그만 훑고 오래된 이력은 연도별로 보관한다. [Claude Obsidian 작업 검증](https://github.com/AgriciDaniel/claude-obsidian/blob/main/docs/workflow-acceptance.md) · [Hermes LLM Wiki](https://hermesagent.com/docs/user-guide/skills/optional/research/research-llm-wiki)

## 기록과 재개

1. MAIN은 실제 결과를 확인한 뒤 다음 줄에 기록한다. 원본 접수·반영, 프로젝트 첫 페이지나 기록 갱신, 질의 답변 저장, 요청 상태 변경, 점검 결과 저장 또는 수리, 운영 배포·복구를 주요 작업으로 본다. 같은 작업에서 여러 노트를 고쳤다면 결과를 한 줄에 요약한다. 단순 조회는 읽기 전용 흐름으로 두고, 저장하거나 상태가 바뀐 때에 기록한다.
2. 날짜와 시간은 서울 시각의 ISO 8601 형식으로 적는다. 대상은 Vault 루트 기준 경로나 PR·이슈 번호, 결과는 한 구절을 쓴다. 배치 ID·요청 ID·PR·커밋처럼 다시 확인할 수 있는 추적 근거를 사용한다. 아래 두 번째 줄은 형식 예시다.

   ```text
   - YYYY-MM-DDTHH:mm:ss+09:00 | 행위 | 대상 | 결과 | 추적 근거
   - 2026-04-02T14:35:22+09:00 | ingest | llm_wiki_project/project/example-project/index.md | 원본 반영과 결정 기록 연결 | example-project/rag-study-01
   ```

3. 작업이 재시도되면 같은 행위·대상·추적 근거와 그때의 결과가 이미 있는지 확인한다. 새로운 결과나 상태 변화가 확인되면 그 사실을 새 줄에 남긴다. 앞선 사실을 정정할 때도 이전 항목의 추적 근거를 가진 정정 줄을 추가한다. Git으로 반영할 작업은 관련 변경과 로그를 같은 PR에서 검토한다. 연계와 QA의 처리 결과는 MAIN에 전달한다.
4. 작업을 이어갈 때 `rg '^- [0-9]{4}-' log.md | tail -n 10`으로 최근 행을 확인하고, 필요한 경우 대상 노트나 이전 이력으로 들어간다. 이력이 길어지면 종료 연도의 행을 기존 순서로 `system/logs/YYYY.md`에 보관하고 루트 로그에 보관본을 링크한다. QMD·Graphify의 기본 지식 범위에는 운영 로그를 포함하지 않는다.
