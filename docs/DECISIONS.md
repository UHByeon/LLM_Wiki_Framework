# Decisions

| Decision | Recorded reason and outcome |
|---|---|
| Separate the framework and Vault | Reusable operating rules can be shared while user data, cross-project evidence, source and conversation context remain under their existing access controls. |
| Separate raw, wiki and project records | Original evidence and interpreted notes have different lifecycles. Project-specific reasons and experiments belong with their project, while shared concepts receive their own canonical note. |
| Keep local SQLite FTS5 as an eligible searcher and use QMD when a conforming searcher is absent | An existing tool can be reused when it handles scope and edit, move and delete. Keyword and exact-path checks were tested. Semantic results remain candidates requiring source review. |
| Generate Graphify output on a selected scope | A structural run can be verified with a small non-sensitive test and approved Markdown. Semantic processing requires a verified backend and appropriate data handling. |
| Retain stable logical Vault domains | Numbered roots were changed to descriptive domains. The rename exposed stale absolute and relative index roots. Regenerate from the current path and verify representative notes. |
| Keep one Orca project per operating Vault | Moving files and adding a second Orca registration previously separated session context from the Vault. Confirm actual workspace binding and preserve history when creating a new registration. |
| Preserve the immutable source baseline before changing local structure | A clean fast-forward and a reversible archive were validated. Use a normal revert PR for released changes and rebuild runtime artifacts from the selected revision. |

AAPF concepts that overlap include project documents and skills, QA roles, validation and rollback, handoff and usage/review conventions, plus possible hook automation. Full AAPF integration, automated collection and semantic experiments remain separate work. [Handoff](HANDOFF.md)
