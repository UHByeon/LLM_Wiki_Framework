# LLM Wiki Framework

LLM Wiki Framework provides repeatable procedures for turning approved sources into linked Markdown knowledge and project records. It includes a starter Obsidian Vault, reusable MAIN, Liaison and QA prompts, intake validation, and local search and graph setup. The framework repository contains the reusable rules and a clean starter. Keep the working Vault in its own repository with access appropriate to its contents.

## Start

1. Clone or download this repository and use Python 3.10 or newer.
2. Run `python3 .ops/scripts/vault_structure.py setup`. Enter the external **RawStore** directory and the **KnowledgeVault** root for this device. Confirm creation of missing folders only for a new setup. Existing Vaults are checked in place. See [device paths and recovery](bootstrap/README.md).
3. Open the selected KnowledgeVault folder in Obsidian and follow the [Vault first-run guide](templates/vault/bootstrap/FIRST_RUN.md). Use [bootstrap](bootstrap/README.md) to verify dependencies and connect an existing Vault.
4. Run `python3 .ops/scripts/vault_structure.py check ../KnowledgeVault` to verify a Vault in place. This command reads files without changing them.

Run `python3 -m unittest discover -s tests` to verify the template, schema and raw-intake behavior. See the [Vault standard](docs/VAULT_STRUCTURE.md), [architecture](docs/ARCHITECTURE.md) and [current version](VERSION).
