# Framework Structure

AAPF project-init reference 2.0.0, package 1.0.0, section 5.1 defines the operating documents, 5.2 the recommended directories, and 5.3 the short Codex and Claude routers.

| Area | Owner and use |
|---|---|
| INTENT, SPEC, PLAN, STATE, TASKS, AGENTS, CLAUDE, intent | Framework maintainers record purpose, requirements, execution, current status and agent routing using AAPF document conventions. |
| docs | Maintainers maintain architecture, decision evidence, evaluation, handoff, sources, structure and skill registry. |
| .ops | Maintainers record optional metrics, checkpoints, reviews, policies and evaluations. The scripts directory contains the Vault create/check tool. |
| .agents and .claude | Platform wrappers bind to Wiki procedure sources in the reusable Vault template. Maintainers review provider-specific changes. |
| bootstrap, templates/vault, schemas and tests | Wiki-specific components under framework review. Keep the template and machine-readable contract aligned. |
| README, VERSION, CHANGELOG, skills-lock, .gitignore | Maintainers manage entry, release history, skill provenance and device data boundaries. |

## Complete release tree

<!-- tree -->

```text
LLM_Wiki_Framework/
├── .agents/
│   └── skills/
│       ├── wiki-ingest/
│       │   └── SKILL.md
│       ├── wiki-lint/
│       │   └── SKILL.md
│       └── wiki-query/
│           └── SKILL.md
├── .claude/
│   └── skills/
│       ├── wiki-ingest/
│       │   └── SKILL.md
│       ├── wiki-lint/
│       │   └── SKILL.md
│       └── wiki-query/
│           └── SKILL.md
├── .ops/
│   ├── aapf/
│   │   ├── archive/
│   │   │   └── FULL.md
│   │   ├── runtime/
│   │   │   ├── hooks/
│   │   │   │   ├── events/
│   │   │   │   │   ├── 00_header.md
│   │   │   │   │   ├── A.md
│   │   │   │   │   ├── B.md
│   │   │   │   │   ├── C.md
│   │   │   │   │   ├── D.md
│   │   │   │   │   ├── E.md
│   │   │   │   │   ├── F.md
│   │   │   │   │   ├── G.md
│   │   │   │   │   ├── H.md
│   │   │   │   │   ├── I.md
│   │   │   │   │   ├── J.md
│   │   │   │   │   ├── K.md
│   │   │   │   │   ├── L.md
│   │   │   │   │   └── M.md
│   │   │   │   ├── 00_header.md
│   │   │   │   ├── 01.md
│   │   │   │   ├── 02.md
│   │   │   │   ├── 03.md
│   │   │   │   ├── 04.md
│   │   │   │   ├── 05.md
│   │   │   │   ├── 06.md
│   │   │   │   ├── 07.md
│   │   │   │   ├── 08.md
│   │   │   │   ├── 09.md
│   │   │   │   ├── 10.md
│   │   │   │   ├── 11.md
│   │   │   │   ├── 12.md
│   │   │   │   ├── 13.md
│   │   │   │   ├── 14.md
│   │   │   │   └── 15.md
│   │   │   ├── 00.md
│   │   │   ├── 01.md
│   │   │   ├── 02.md
│   │   │   ├── 03.md
│   │   │   ├── 04.md
│   │   │   ├── 05.md
│   │   │   ├── 06.md
│   │   │   ├── 07.md
│   │   │   ├── 08.md
│   │   │   ├── 09.md
│   │   │   ├── 10.md
│   │   │   ├── 11.md
│   │   │   ├── 12.md
│   │   │   ├── 13.md
│   │   │   ├── 14.md
│   │   │   ├── 15-A.md
│   │   │   ├── 15.md
│   │   │   ├── 16.md
│   │   │   ├── 17.md
│   │   │   ├── 18.md
│   │   │   ├── 19.md
│   │   │   └── 20.md
│   │   ├── templates/
│   │   │   ├── AGENTS.md
│   │   │   ├── ARCHITECTURE.md
│   │   │   ├── CLAUDE.md
│   │   │   ├── DECISIONS.md
│   │   │   ├── EVALUATION.md
│   │   │   ├── HANDOFF.md
│   │   │   ├── INTENT.md
│   │   │   ├── PLAN.md
│   │   │   ├── REVIEW.md
│   │   │   ├── SKILL_REGISTRY.md
│   │   │   ├── SOURCES.md
│   │   │   ├── SPEC.md
│   │   │   ├── STATE.md
│   │   │   ├── TASKS.md
│   │   │   └── USAGE.md
│   │   ├── INDEX.md
│   │   ├── manifest.json
│   │   ├── SOURCE_MAP.json
│   │   └── START.md
│   ├── checkpoints/
│   │   ├── .gitkeep
│   │   └── initialization.md
│   ├── evals/
│   │   └── .gitkeep
│   ├── hooks/
│   │   ├── codex-hooks.json
│   │   ├── dispatcher.py
│   │   ├── policy.json
│   │   └── usage.py
│   ├── metrics/
│   │   └── .gitkeep
│   ├── policies/
│   │   └── .gitkeep
│   ├── reviews/
│   │   └── .gitkeep
│   ├── scripts/
│   │   ├── qa_review.py
│   │   └── vault_structure.py
│   ├── REVIEW.md
│   └── USAGE.md
├── bootstrap/
│   ├── AAPF_PROJECT_INIT.md
│   └── README.md
├── docs/
│   ├── AAPF_HOOKS.md
│   ├── AAPF_OVERLAP.md
│   ├── AAPF_SOURCES.md
│   ├── ARCHITECTURE.md
│   ├── DECISIONS.md
│   ├── EVALUATION.md
│   ├── FRAMEWORK_STRUCTURE.md
│   ├── HANDOFF.md
│   ├── SKILL_REGISTRY.md
│   ├── SOURCES.md
│   └── VAULT_STRUCTURE.md
├── intent/
│   └── .gitkeep
├── schemas/
│   └── vault-structure.json
├── templates/
│   └── vault/
│       ├── .agents/
│       │   └── skills/
│       │       ├── wiki-ingest/
│       │       │   └── SKILL.md
│       │       ├── wiki-lint/
│       │       │   └── SKILL.md
│       │       └── wiki-query/
│       │           └── SKILL.md
│       ├── .claude/
│       │   └── skills/
│       │       ├── wiki-ingest/
│       │       │   └── SKILL.md
│       │       ├── wiki-lint/
│       │       │   └── SKILL.md
│       │       └── wiki-query/
│       │           └── SKILL.md
│       ├── archive/
│       │   └── .gitkeep
│       ├── bootstrap/
│       │   ├── FIRST_RUN.md
│       │   ├── MAC_SETUP.md
│       │   ├── VERIFY_ORCA.md
│       │   ├── WIKI_LIAISON.md
│       │   └── WIKI_QA.md
│       ├── llm_wiki_knowledge/
│       │   ├── project/
│       │   │   └── .gitkeep
│       │   ├── raw/
│       │   │   └── .gitkeep
│       │   └── wiki/
│       │       └── .gitkeep
│       ├── llm_wiki_project/
│       │   ├── project/
│       │   │   ├── .gitkeep
│       │   │   └── index.md
│       │   ├── raw/
│       │   │   └── .gitkeep
│       │   └── wiki/
│       │       └── .gitkeep
│       ├── system/
│       │   ├── logs/
│       │   │   └── .gitkeep
│       │   ├── releases/
│       │   │   └── 1.0.0.md
│       │   ├── templates/
│       │   │   ├── project-index.md
│       │   │   ├── project-record.md
│       │   │   ├── project-structure.md
│       │   │   ├── raw-batch-manifest.json
│       │   │   └── wiki-request.md
│       │   ├── tools/
│       │   │   ├── check-raw-intake.py
│       │   │   └── doctor.py
│       │   ├── aapf-wiki-handoff.md
│       │   ├── coverage.md
│       │   ├── cross-project-wiki.md
│       │   ├── github-sync.md
│       │   ├── layout.md
│       │   ├── logging.md
│       │   ├── project-records.md
│       │   ├── project-roles.md
│       │   ├── projects.json
│       │   ├── setup.md
│       │   ├── state.md
│       │   ├── vault-structure-version.txt
│       │   ├── wiki-release.md
│       │   ├── wiki-version.txt
│       │   ├── 수집 목적 템플릿.md
│       │   └── 자료 인제스트.md
│       ├── .gitignore
│       ├── AGENTS.md
│       ├── CLAUDE.md
│       ├── log.md
│       ├── README.md
│       └── whoami.md
├── tests/
│   ├── test_aapf_hooks.py
│   └── test_framework.py
├── .gitignore
├── AGENTS.md
├── ARCHITECTURE.md
├── CHANGELOG.md
├── CLAUDE.md
├── DECISIONS.md
├── EVALUATION.md
├── HANDOFF.md
├── INTENT.md
├── PLAN.md
├── README.md
├── REVIEW.md
├── SKILL_REGISTRY.md
├── skills-lock.json
├── SOURCES.md
├── SPEC.md
├── STATE.md
├── TASKS.md
├── USAGE.md
└── VERSION
```
