# Vault Structure

Structure 1.0.0 uses the two observed knowledge domains, the approved project intake path and the operations split. The root archive is provided from a clean starter even if no records are archived. Validate using the [contract](../schemas/vault-structure.json) and `python3 .ops/scripts/vault_structure.py check PATH`.

```text
KnowledgeVault/
├── .gitignore
├── AGENTS.md
├── CLAUDE.md
├── README.md
├── whoami.md
├── log.md
├── .agents/skills/ and .claude/skills/
├── bootstrap/
├── llm_wiki_knowledge/
│   ├── raw/
│   ├── wiki/
│   └── project/
├── llm_wiki_project/
│   ├── raw/inbox/<project-slug>/<batch-id>/
│   ├── raw/shared/
│   ├── wiki/
│   └── project/
│       ├── index.md
│       └── <project-slug>/
│           ├── index.md
│           └── records/
├── system/
│   ├── projects.json
│   ├── vault-structure-version.txt
│   ├── framework.json
│   ├── state.md
│   ├── wiki-version.txt
│   ├── templates/
│   ├── tools/
│   ├── releases/
│   ├── logs/
│   └── open-questions/
└── archive/
```

The schema lists required files and directories. Provider skill directories, `bootstrap/`, `system/` support folders, `framework.json`, and per-domain `system/` or `archive/` are optional. Empty required folders ship with placeholders. Project subdirectories, raw batches, shared records and open questions appear when needed.

- Put originals or source references in `raw/`; include locator, revision, evidence and SHA-256 for authorized batches. Keep external PDFs, Zotero and big originals at the approved source and connect by citation key or reference plus original hash.
- Put cross-domain concepts in `llm_wiki_knowledge/wiki/`. Its `project/` subtree is for learning exercises, reproductions and applied concept records. Project Wiki `project/<slug>/` stores work, decisions, tests and collaboration. Its `wiki/` stores synthesis and cross-project lessons.
- `system/` contains roles, policies, schema version, configuration pin, verification and release procedures. Root `archive/` retains retired notes or handoffs with date, reason and successor links where available. The validator enforces path types and local-only Git rules; the schema lists approved user extension roots for review.
- Use lowercase ASCII project slugs separated by hyphens. Batch IDs can also include underscores. Note titles may use the language of the evidence. Avoid path collisions under Unicode normalization and case folding. Decide placement by intended reuse, evidence ownership and project permission, then check for an existing canonical note.
- Track approved Markdown, safe manifests, source locators, hashes and generic project configuration in the private Vault. Keep Obsidian device state, Zotero databases, caches, generated graphs, indexes, secrets and large external originals on approved storage. See the [ignore policy](../templates/vault/.gitignore).
- For a migration, record old and new trees, count and hash files, preserve a rollback point, move only authorized files, repair relative links and rebuild indexes. For an existing Vault run `check` first. Use the [blank template](../templates/vault/README.md) to create a new folder.

## Complete starter tree

```text
KnowledgeVault/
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
├── archive/
│   └── .gitkeep
├── bootstrap/
│   ├── FIRST_RUN.md
│   ├── MAC_SETUP.md
│   ├── VERIFY_ORCA.md
│   ├── WIKI_LIAISON.md
│   └── WIKI_QA.md
├── llm_wiki_knowledge/
│   ├── project/
│   │   └── .gitkeep
│   ├── raw/
│   │   └── .gitkeep
│   └── wiki/
│       └── .gitkeep
├── llm_wiki_project/
│   ├── project/
│   │   ├── .gitkeep
│   │   └── index.md
│   ├── raw/
│   │   └── .gitkeep
│   └── wiki/
│       └── .gitkeep
├── system/
│   ├── logs/
│   │   └── .gitkeep
│   ├── releases/
│   │   └── 1.0.0.md
│   ├── templates/
│   │   ├── project-index.md
│   │   ├── project-record.md
│   │   ├── project-structure.md
│   │   ├── raw-batch-manifest.json
│   │   └── wiki-request.md
│   ├── tools/
│   │   ├── check-raw-intake.py
│   │   └── doctor.py
│   ├── aapf-wiki-handoff.md
│   ├── coverage.md
│   ├── cross-project-wiki.md
│   ├── github-sync.md
│   ├── layout.md
│   ├── logging.md
│   ├── project-records.md
│   ├── project-roles.md
│   ├── projects.json
│   ├── setup.md
│   ├── state.md
│   ├── vault-structure-version.txt
│   ├── wiki-release.md
│   ├── wiki-version.txt
│   ├── 수집 목적 템플릿.md
│   └── 자료 인제스트.md
├── .gitignore
├── AGENTS.md
├── CLAUDE.md
├── log.md
├── README.md
└── whoami.md
```
