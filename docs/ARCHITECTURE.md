# Architecture

| Boundary | Responsibilities |
|---|---|
| Framework | Reusable bootstrap policy, ingestion and coverage, search, graph scope, role prompts, tests, templates and the versioned structure contract. |
| Vault | Private user goals, approved raw material, curated notes, project registration and records, decision evidence, release pin and local configuration. |
| External libraries | Store large originals and citations at their existing approved location. Raw manifests retain stable IDs, locators, hashes and source versions. |
| Device | Rebuild QMD or SQLite FTS5 lookup and scoped Graphify output. Obsidian and Zotero state are device-dependent. |

Ingest uses approved raw evidence to update notes. Search returns candidate notes and reopens original evidence. Graphify provides scoped relationship candidates for follow-up. Lint compares sources, duplicates, conflicts, coverage and stale links. [Coverage](../templates/vault/system/coverage.md) · [Raw submission](../templates/vault/system/github-sync.md)

MAIN manages acceptance and publishing. Liaison receives scoped questions and prepares approved raw submissions. QA checks reproducibility and rollback. AAPF remains a separate execution and skill development system. [Project roles](../templates/vault/system/project-roles.md)
