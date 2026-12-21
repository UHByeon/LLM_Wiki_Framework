# 현재 위키와 GitHub 비교

지금 Orca가 사용하는 실제 KnowledgeVault 폴더를 비공개 저장소 `<승인된 비공개 Vault origin>`의 `main`과 비교해. 사용자 파일을 보존하면서 다음 순서로 진행해.

1. 현재 Orca 프로젝트가 여는 폴더에서 Git 루트와 `origin`을 확인해. 해당 GitHub 저장소의 체크아웃을 찾지 못하면 확인한 경로와 이유를 알려줘.
2. `git fetch origin` 후 로컬 `HEAD`와 `origin/main`의 SHA, 브랜치, `git status --short`를 확인해. `git diff --name-status HEAD origin/main`으로 GitHub와 달라진 파일을 보고, 저장하지 않은 로컬 변경과 추적하지 않은 파일은 따로 알려줘.
3. 최신 변경 반영도 요청받았고, 로컬 `main`이 깨끗하며 원격보다 뒤에만 있으면 `git pull --ff-only origin main`으로 갱신해. 로컬 변경이나 분기가 있으면 해당 경로를 보존하고 차이를 보고해.
4. 최종 확인에서 `llm_wiki_knowledge/`와 `llm_wiki_project/`가 있는지 살펴봐. 로컬 SHA, GitHub SHA, 달라진 파일, 반영 여부를 짧게 알려줘. 캐시와 기기별 인덱스는 버전 관리 파일 비교와 구분해.
