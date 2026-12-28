# 대상 환경 최초 구성

Vault 루트의 MAIN에서 수행한다. 이전 실행 상태는 [state.md](./state.md)를 확인한다. 이 절차는 새 환경 또는 관련 버전·경로가 달라졌을 때 사용한다.

## 1. 확인

[첫 실행](../bootstrap/FIRST_RUN.md)에서 먼저 `python3 system/tools/doctor.py paths`로 RawStore와 KnowledgeVault의 기기별 연결을 확인한다. 미설정이면 `python3 system/tools/doctor.py setup`으로 두 경로를 받는다. 도구 진단 명령 자체는 사용자 입력을 요구하지 않는다.

MAIN은 최초 실행마다 OS/CPU, Git, Python 3, 패키지 관리자, Obsidian, Zotero 및 브라우저용 Zotero Connector의 설치·실행 여부를 확인한다. 기존 정상 설치는 재사용하고 누락된 필수 도구만 공식 배포 경로에서 설치한다. 설치 권한이나 GUI 승인이 필요하면 해당 단계만 사용자에게 요청한다.

```sh
python3 system/tools/doctor.py
```

기존 `sqlite3`, QMD 또는 자체 FTS5 검색기, Graphify 위치·버전을 확인한다. SQLite가 있어도 FTS5 질의가 되는지 확인한다. 기존 SQLite 검색기가 색인, 수정·이동·삭제 반영, 범위 검색을 지원하면 검색기로 재사용한다. 정상 실행과 버전이 확인된 구성 요소는 그대로 사용한다.

## 2. 부족한 도구 설치

대상 Mac에서 아래 조치는 *각 항목이 없거나 호환성 검사에 실패할 때* 적용한다. `brew`가 없는 Mac과 Linux·Windows는 각 공식 설치 경로를 선택한다. 호스트의 패키지 권한이 필요한 경우 실행 위치와 해당 명령을 명확히 알린다.

- SQLite CLI와 FTS5 지원 또는 QMD의 macOS 확장 지원이 필요한 경우 `brew install sqlite`. 실행 파일 선택이 필요하면 `$(brew --prefix sqlite)/bin/sqlite3`로 테스트한다.
- 검색기가 없으면 QMD를 설치한다. 호환되는 Node 22 이상을 확인한다. 필요한 Mac에서는 `brew install node@24` 후 `$(brew --prefix node@24)/bin`을 현재 실행 환경의 PATH에 추가한다. `npm install -g @tobilu/qmd`로 설치한다.
- Graphify가 없으면 `uv`를 확인하고 Mac에서 필요할 때 `brew install uv`를 실행한다. `uv tool install graphifyy`로 설치하고 `graphify --version`을 실행한다. uv 설치 경로가 PATH에 없으면 `$(uv tool dir --bin)/graphify`로 검사한다. Codex에 별도 Graphify 스킬이 필요하면 Vault에서 `graphify install --project --platform codex`를 실행하고 변경 파일을 확인한다. 기존 `AGENTS.md`의 짧은 구조를 유지한다.

- Obsidian과 Zotero가 없으면 macOS에서 `brew install --cask obsidian zotero`를 사용하되 이미 설치된 앱은 제외한다. Homebrew가 없으면 공식 설치 경로를 확인한다. Windows/Linux는 지원되는 공식 설치 방법을 사용한다. Zotero Connector는 사용 중인 브라우저의 공식 확장 설치 화면에서 설치 여부를 확인하고 필요한 사용자 승인을 요청한다.
- Zotero는 원본 PDF·논문과 서지정보 관리용이다. 기존 라이브러리 및 첨부파일 위치를 보존하고 테스트 자료로 연결을 검증한다. Zotero DB와 대형 원본은 Git에 올리지 않는다. Wiki raw에는 변환된 Markdown, 출처 식별자 및 원본 위치·해시를 기록한다. Zotero 자체를 PDF→Markdown 변환기로 간주하지 않는다.
- PDF→Markdown 변환기는 별도 의존성으로 확인한다. 기존 변환기가 없으면 무료 로컬 변환 도구의 공식 설치법과 호환성을 확인하고, 사용자 자료 대신 작은 샘플로 검증한다. 유료 API나 외부 전송은 별도 승인 없이 활성화하지 않는다.

## 3. 사용할 범위 확인

통합 검색은 현재 승인 저장소가 반환한 문서와 버전을 적용한다. 기존 QMD 컬렉션은 이름과 경로를 먼저 확인한다. 승인 범위와 버전 검증을 적용할 수 있는 컬렉션만 사용자 조회에 연결한다. 검색 결과는 현재 Markdown의 근거와 승인 상태를 확인한 후 반환한다. 기존 Graphify 그래프에는 같은 조회 경계를 적용한다.

이전 번호 폴더를 사용하던 Mac은 기존 QMD 컬렉션의 이름과 범위는 확인한 상태에서 경로를 새 폴더로 갱신한다. Graphify의 입력 경로도 새 폴더에 맞추고 필요할 때 다시 구축한다. [폴더 변경 안내](./releases/1.0.0.md)

## 4. 검증하고 남길 것

1. `python3 system/tools/doctor.py`로 Python SQLite FTS5를 검사한다. 필요할 경우 설치한 SQLite CLI에 같은 FTS5 표 생성 및 `MATCH` 검사를 수행한다.
2. QMD를 사용하는 경우 버전과 상태를 확인하고, 실제 작은 Markdown 자료에서 고유 문구가 검색되는지 시험한다. 기존 SQLite를 쓰면 동일한 시험을 적용한다.
3. Graphify의 버전을 확인하고 작은 비민감 샘플에서 그래프를 만든다. Markdown 의미 분석을 쓸 경우 사용 백엔드와 문서 범위를 실제로 검증한다.
4. Obsidian의 실제 Vault 경로, Zotero 실행 및 Connector 연결, 원본 참조와 변환 테스트를 확인한다. 도구별 설치 전후 버전, 설치/재사용/실패/승인 대기 상태를 `.wiki-runtime/bootstrap-status.md`에 기록한다. 정상 도구는 재실행 때 재설치하지 않는다.
5. [state.md](./state.md)에 선택한 검색기, 사용 버전, 어떤 검사가 성공했는지와 남은 작업을 남긴다. 이전 설치 기록은 실제 버전 및 동작 확인으로 갱신한다. 지원 도구가 아직 준비되지 않은 동안에는 허용된 Markdown을 직접 검색해 가능한 작업을 이어간다.

공식 문서

- [SQLite FTS5 안내](https://www.sqlite.org/fts5.html)
- [QMD 설치와 명령](https://github.com/tobi/qmd)
- [Graphify 설치](https://docs.graphify.com/open-source/installation)


## 확장 검색 설치와 확인

신규 설치와 기존 기기 업데이트 모두 수행한다. 먼저 OS, CPU, 메모리, 디스크 여유, 패키지 관리자와 기존 가상환경을 확인한다. Mac에서는 SQLite 확장 로딩을 지원하는 Python 3.11 또는 3.12를 우선한다. 필요한 경우 brew install python@3.12 후 해당 인터프리터를 명시한다. SQLite CLI 설치만으로 Python 연동을 판단하지 않는다.

```sh
python3 system/tools/doctor.py
python3 system/tools/search_setup.py
# 위의 확장 검색 검사 실패 시에만 실행
python3 system/tools/search_setup.py --install
python3 system/tools/search_setup.py
```

일반 검사는 모델 다운로드 없이 FTS5/BM25, sqlite-vec 함수, 로컬 BAAI/bge-m3 한영 임베딩을 실제 실행한다. 설치 옵션은 정상 환경을 재사용하고 필요 시 사용자 홈의 .llm-wiki/search-v1 가상환경에서 sqlite-vec, sentence-transformers, PyTorch와 의존성을 설치하고 모델을 받는다. 최초 모델 다운로드에는 네트워크와 수 GB의 여유 공간이 필요하다. 모델에는 합성 문장만 사용한다. 패키지 버전과 모델 리비전을 확인한다. 전역 Python과 기존 환경은 덮어쓰지 않는다.

성공한 JSON의 python 경로를 실제 검색 런타임으로 지정한다. 오류가 남으면 원인과 키워드 대체 가능 여부를 표시한다. Graphify와 기존 검색기도 따로 검사한다. RRF는 애플리케이션 로직이며 선택적 재정렬 모델은 실제 구현과 자원 확인 후 별도로 설치한다. 이 검사는 완성된 통합 검색의 성능 검증을 대신하지 않는다.

## 원본 중앙 저장소와 개인 참조

[별도 저장소 설정](personal-rawstore.md)을 선택 실행한다. 기존 경로와 설치 항목은 유지하고 PDF/OCR 보조 도구는 명시적으로 검사한다.
