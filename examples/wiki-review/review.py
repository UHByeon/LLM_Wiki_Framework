"""Read-only wiki review. Run from a vault root using Python 3.10+."""
from pathlib import Path
from collections import Counter
import argparse, hashlib, json, re

def check(root):
    root = Path(root).resolve()
    notes, ids, queue, errors, counts = {}, {}, [], [], Counter()
    axes = {k:set() for k in ("index","topic","category")}
    def safe(p):
        return p.resolve().is_relative_to(root) and not p.is_symlink()
    def exists(rel):
        return isinstance(rel,str) and safe(root/rel) and (root/rel).is_file()
    for domain in ("llm_wiki_knowledge","llm_wiki_project"):
        folder=root/domain/"wiki"
        if not safe(folder) or not folder.is_dir():
            errors.append(f"missing or unsafe: {domain}/wiki")
            continue
        for p in sorted(folder.rglob("*.md")):
            if not safe(p): continue
            rel=p.relative_to(root).as_posix()
            body=p.read_text(encoding="utf-8-sig")
            m=re.search(r"^<!-- wiki-review-v1\s*\n(.*?)\n-->",body,re.M|re.S)
            if not m:
                counts["unregistered"]+=1
                if "wiki-review-v1" in body: errors.append(rel)
                continue
            try:
                d=json.loads(m[1])
                if not isinstance(d,dict) or not isinstance(d.get("id"),str) or not d["id"]: raise ValueError()
                for key in (*axes,"links","uses","claims"):
                    if not isinstance(d.get(key,[]),list) or any(not isinstance(x,dict if key=="claims" else str) for x in d.get(key,[])): raise ValueError()
                if d["id"] in ids: errors.append("duplicate id: "+d["id"])
                ids[d["id"]]=rel
                notes[rel]=d
            except ValueError: errors.append("invalid record: "+rel)
    incoming=set()
    for rel,d in notes.items():
        reasons=[]
        for key in axes: axes[key].update(d.get(key,[]))
        for x in d.get("links",[]):
            if x not in ids: reasons.append("broken link "+x)
            elif x!=d["id"]: incoming.add(x)
        if not d.get("index") or not d.get("topic"): reasons.append("missing classification")
        if d.get("author") not in ("human","ai","hybrid"): reasons.append("unknown author")
        if d.get("status")=="stub": counts["stubs"]+=1
        claims=d.get("claims",[])
        if not claims and d.get("kind","concept") not in ("map","index"): reasons.append("missing claims")
        for c in claims:
            if c.get("disputed"): reasons.append("disputed")
            if not all(c.get(x) for x in ("text","source","location","scope","type","confidence")): reasons.append("incomplete evidence")
            src=c.get("source")
            if not exists(src): reasons.append("source unavailable")
            elif not c.get("sha256") or hashlib.sha256((root/src).read_bytes()).hexdigest()!=c["sha256"]: reasons.append("source fingerprint")
            if c.get("review")!="verified" or not c.get("by") or not c.get("date"): reasons.append("needs verification")
        if claims and not reasons: counts["documented_checks"]+=1
        if d.get("read") is True and exists(d.get("human_evidence")):
            counts["read"]+=1
            if d.get("understanding")=="explainable": counts["explainable"]+=1
        elif d.get("read") or d.get("understanding")=="explainable": reasons.append("missing human evidence")
        if any(exists(x) for x in d.get("uses",[])): counts["applied"]+=1
        if any(not exists(x) for x in d.get("uses",[])): reasons.append("broken usage reference")
        if reasons: queue.append(dict(path=rel,priority=1 if any(x in reasons for x in ("disputed","source fingerprint","source unavailable")) else 2,reasons=sorted(set(reasons))))
    counts["registered"]=len(notes)
    return dict(counts=counts,distinct={k:sorted(v) for k,v in axes.items()},errors=errors,
                review=sorted(queue,key=lambda x:x["priority"]),no_registered_inbound=sorted(set(ids)-incoming),
                agents_lines=len((root/"AGENTS.md").read_text(encoding="utf-8").splitlines()) if exists("AGENTS.md") else None)
if __name__=="__main__":
    a=argparse.ArgumentParser()
    a.add_argument("root",nargs="?",default=".")
    report=check(a.parse_args().root)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    raise SystemExit(2 if report["errors"] else 1 if report["review"] else 0)
