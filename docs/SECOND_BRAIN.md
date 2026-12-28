# 세컨드브레인 검토판

LLM Wiki의 원본·위키·프로젝트 구조, 출처와 증거, Obsidian 및 기존 원본 접수 규격을 유지한다. 기존 배치는 변경 없이 저장하고, 신규 처리기는 증분 수집 결과를 검토 후보로 돌려준다. AAPF는 프로젝트 자료 선별과 전달, Framework는 수신 이후의 지식 처리, KnowledgeVault는 개인 원본과 실제 승인 기록을 맡는다.

## 구현 연결

| 기능 | 운영 흐름 |
|---|---|
| 최초 설정 | [최초 실행](../templates/vault/bootstrap/FIRST_RUN.md) 후 [로컬 환경](../templates/vault/system/setup.md)과 [프로필 도구](../templates/vault/system/tools/wiki_profile.py)를 사용한다. 기존 whoami와 Git 설정을 보존한다. |
| 입수와 승인 | [수집 입력](../templates/vault/system/review-inputs.md)과 [승인 규칙](../templates/vault/system/approval.md). 검토 후보는 일반 검색과 분리된다. |
| 검색 | FTS5/BM25, 정확 구문, 문서 절의 로컬 임베딩, sqlite-vec, RRF를 지원한다. 현재 승인 집합의 내용만 인덱스에 올린다. 모델, 확장 또는 승인 범위가 변하면 결과와 제한을 표시한다. |
| Dashboard | Vault 루트에서 `python3 system/tools/wiki_dashboard.py`를 실행하고 로컬 주소를 연다. 확장 검색 런타임을 사용하려면 해당 Python으로 실행하고 `--vectors`를 지정한다. 홈과 검토함에서 후보를 확인하고, 문서·관계도·QA 메뉴에서 실제 자료를 조회한다. |
| 컨텍스트와 점검 | 짧은 AGENTS에서 필요한 하위 지침과 프로필을 선택하고, 뷰→문단→원문 순서로 확인한다. 반복 실행은 [예약 안내](AUTOMATION.md)를 따른다. |

[Wiki 메타데이터 계약](../schemas/wiki-document.json)은 조회 응답의 `document_metadata`에 있는 ID, 출처와 리비전을 정의한다. 기존 Markdown과 후보의 입력 메타데이터를 호환 형식으로 유지한다. `revision-checked`는 현재 승인 기록과 바이트를 확인했다는 뜻이다.

## 참고 기능의 적용

| 기능 | 판단 | 적용 이유 |
|---|---|---|
| my-brain-setup | 변형 채택 | 기존 프로필, 기기 복원, 설정 보존 위에 로컬 부분 설정을 연결한다. |
| my-brain-daily | 변형 채택 | 기존 원본 접수와 변경 감지를 큐와 결합한다. 처리 자체는 승인이 아니다. |
| my-brain-find | 변형 채택 | 승인 범위 필터, 원문 인용, 여러 검색 경로를 독립 구현한다. |
| my-brain-check | 변형 채택 | 실제 정적 검사와 미검사 판정, 가변 임계값을 도입한다. |
| mav Dashboard | 변형 채택 | 로컬 위키 전용 화면을 새로 구현한다. |
| 외부 원문 자동 전송·개인 생활 관리 | 제외 | 위키 근거와 승인 흐름 범위를 유지한다. |
| 클라우드 의미 평가·선택형 Reranker | 보류 | 실제 모델·권한·결과 검증이 별도로 필요하다. |

[공개 참고 저장소](https://github.com/chatdaeri/my-brain-find)에서 라이선스 파일·SPDX 표기를 확인할 수 없었다. 구현은 통합 요구사항과 공개 설명에서 확인한 아이디어를 사용했다.

## 컨텍스트 원칙의 근거

짧고 안정적인 목차와 연결 검사, 실행 이정표·재개 근거, 작업에 필요한 범위의 조회를 사용한다. Claude Code의 길이 지침은 너비와 사용성 안내로 반영한다. 주간 도구는 AGENTS.md 줄 수를 측정하고, 실제 경로 누락과 중복된 본문을 확인한다. [OpenAI Harness Engineering](https://openai.com/index/harness-engineering/) · [Anthropic 컨텍스트 엔지니어링](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents) · [Claude Code 메모리](https://code.claude.com/docs/en/memory)

## 검색 실행

```sh
python3 system/tools/wiki_search.py query '예시 식별자' --mode keyword
python3 system/tools/wiki_search.py rebuild
python3 system/tools/wiki_benchmark.py --limit 5
```

BGE-M3와 확장 의존성은 [설치 안내](../templates/vault/system/setup.md)에서 확인한다. Graphify와 QMD는 기존 도구를 유지할 수 있다. 개인 자료 전체를 색인하거나 기존 색인에서 읽기 제한을 우회하지 말고, 조회 때마다 현재 승인 및 문서 버전을 적용한다.
