# Vault 운영 및 도구 목차

| 작업 | 파일 |
|---|---|
| 설치·연결·배치 | [환경 구성](setup.md), [폴더 규칙](layout.md), [프로젝트 역할](project-roles.md) |
| 자료 접수·승인 | [수집 입력](review-inputs.md), [자료 인제스트](%EC%9E%90%EB%A3%8C%20%EC%9D%B8%EC%A0%9C%EC%8A%A4%ED%8A%B8.md), [승인 규칙](approval.md) |
| 프로젝트의 근거와 기록 | [프로젝트 안내](project-records.md), [프로젝트 간 질의](cross-project-wiki.md), [Git 연계](github-sync.md), [AAPF 연결](aapf-wiki-handoff.md) |
| QA와 복구 | [주간 검토](weekly-review.md), [지식 범위](coverage.md), [배포와 복구](wiki-release.md), [로그 규칙](logging.md) |
| 로컬 환경 확인 | [doctor.py](tools/doctor.py), [search_setup.py](tools/search_setup.py), [wiki_profile.py](tools/wiki_profile.py) |
| 원본 접수, 후보·권한 | [wiki_intake.py](tools/wiki_intake.py), [wiki_sources.py](tools/wiki_sources.py), [wiki_candidate.py](tools/wiki_candidate.py), [wiki_store.py](tools/wiki_store.py) |
| AAPF 배치 구분과 원본 검증 | [wiki_aapf.py](tools/wiki_aapf.py), [wiki_managed_raw.py](tools/wiki_managed_raw.py), [분류 검사](../tests/test_aapf_intake.py) |
| 질의, 뷰와 평가 | [wiki_search.py](tools/wiki_search.py), [wiki_operations.py](tools/wiki_operations.py), [wiki_review.py](tools/wiki_review.py), [wiki_benchmark.py](tools/wiki_benchmark.py) |
| 대시보드 | [서버](tools/wiki_dashboard.py), [화면 구성](tools/dashboard/index.html) |
| 운영 버전 | [1.3.0-rc.1](releases/1.3.0-rc.1.md), [1.2.0-rc.2](releases/1.2.0-rc.2.md), [구조 1.0.0](releases/1.0.0.md) |

- [PersonalVault 및 RawStore 운영](personal-rawstore.md): 개인 컨텍스트, 원본 보관과 PDF 전체 추출, 로컬 승인.


- [개인 백업 및 복원](personal-backup.md), [wiki_backup.py](tools/wiki_backup.py), [1.3.1-rc.1](releases/1.3.1-rc.1.md)
