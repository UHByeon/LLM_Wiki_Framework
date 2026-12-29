"""Validate AAPF and completed RawStore batch receipts from the Vault."""
from pathlib import PurePosixPath
import hashlib
import json
import re
from wiki_local import read_json, digest, regular, subdir, json_bytes
SHA=re.compile(r"[0-9a-f]{64}")
PART=re.compile(r"part-[0-9]{4,9}\.md")
def batch_path(relative):
    p=PurePosixPath(relative); parts=p.parts
    if len(parts)>=4 and parts[:3]==("llm_wiki_knowledge","raw","imports") and SHA.fullmatch(parts[3]):
        if len(parts)!=5: raise ValueError("RawStore 관리 배치에 중첩 경로를 허용하지 않습니다.")
        return parts[:-1],parts[3],None
    if len(parts)>=5 and parts[:3]==("llm_wiki_project","raw","inbox") and parts[4].startswith("rawstore-"):
        if len(parts)!=6 or not SHA.fullmatch(parts[4][9:]): raise ValueError("RawStore 프로젝트 배치 경로 오류")
        return parts[:-1],parts[4][9:],parts[3]
    return None
def metadata(root,relative,expected_hash=None,*,allow_incomplete=False):
    batch=batch_path(relative)
    if not batch:
        from wiki_aapf import metadata as aapf_metadata
        return aapf_metadata(root,relative,expected_hash,allow_incomplete=allow_incomplete)
    parts,sha,project=batch
    path=PurePosixPath(relative); folder=subdir(root,*parts)
    if not PART.fullmatch(path.name): raise ValueError("RawStore 파트 이름 오류")
    mf=folder/"manifest.json"
    if not mf.exists() and not mf.is_symlink() and allow_incomplete: return None
    with regular(mf) as f:
        data=f.read(16*1024*1024+1)
    if len(data)>16*1024*1024: raise ValueError("RawStore 매니페스트 한도 초과")
    m=json.loads(data)
    if (not isinstance(m,dict) or m.get("schema_version")!=1 or m.get("project")!=project
        or m.get("batch_id")!=parts[-1] or m.get("source")!={"locator":"rawstore:sha256:"+sha,"revision":sha}
        or not isinstance(m.get("files"),dict) or not isinstance(m.get("extraction"),dict)
        or m["extraction"].get("status") not in {"all-pages-text","all-text"}):
        raise ValueError("완료된 RawStore 매니페스트가 아닙니다.")
    files=m["files"]
    if (not files or any(not isinstance(k,str) or not PART.fullmatch(k) or not isinstance(v,str)
                         or not SHA.fullmatch(v) for k,v in files.items())
        or set(p.name for p in folder.iterdir())!=set(files)|{"manifest.json"}
        or path.name not in files or m.get("part_order")!=sorted(files)):
        raise ValueError("RawStore 배치 구성 오류")
    actual=expected_hash if expected_hash is not None else digest(folder/path.name)
    if actual!=files[path.name]: raise ValueError("RawStore 파트 해시 불일치")
    result={"original_sha256":sha,"rawstore_manifest_hash":hashlib.sha256(data).hexdigest(),
            "source_location":"rawstore:sha256:"+sha}
    if project: result["project"]=project
    return result
