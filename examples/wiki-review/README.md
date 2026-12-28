# Read-only wiki review prototype

Run `python review.py /path/to/vault` with Python 3.10+ on a trusted local workspace. Run `python test_review.py` in a writable directory to test against five synthetic cases. No installation, hooks or automatic edits.

The scanner checks Markdown in llm_wiki_knowledge/wiki and llm_wiki_project/wiki for a JSON record enclosed as shown below. Existing pages without this marker count as unregistered. Index tracks activity, category tracks domain, topic tracks subject. Links are IDs of registered pages. Source and usage paths are relative to the vault root.

```markdown
<!-- wiki-review-v1
{"id":"demo","author":"ai","kind":"concept","index":["research"],"category":["data"],"topic":["sampling"],"links":[],"claims":[{"text":"Example claim","type":"fact","source":"llm_wiki_knowledge/raw/example.txt","location":"section 1","scope":"example","confidence":"low","review":"pending"}]}
-->
```

A recorded check needs review set to verified, by, date and the local source SHA-256 in sha256. Read and explainable counters require a separate human_evidence file and explicit read flag. The scanner checks file presence and fingerprints only. It cannot authenticate a reviewer, establish truth or infer comprehension. Review the unregistered count even on exit 0. Exit 1 indicates queued records and 2 indicates structural errors. Keep reports private because paths and identifiers may be sensitive.
