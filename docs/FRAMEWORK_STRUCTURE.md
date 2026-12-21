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
│   ├── checkpoints/
│   │   └── .gitkeep
│   ├── evals/
│   │   └── .gitkeep
│   ├── metrics/
│   │   └── .gitkeep
│   ├── policies/
│   │   └── .gitkeep
│   ├── reviews/
│   │   └── .gitkeep
│   ├── scripts/
│   │   └── vault_structure.py
│   ├── REVIEW.md
│   └── USAGE.md
├── bootstrap/
│   └── README.md
├── docs/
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
│   └── test_framework.py
├── .gitignore
├── AGENTS.md
├── CHANGELOG.md
├── CLAUDE.md
├── INTENT.md
├── PLAN.md
├── README.md
├── skills-lock.json
├── SPEC.md
├── STATE.md
├── TASKS.md
└── VERSION
```
