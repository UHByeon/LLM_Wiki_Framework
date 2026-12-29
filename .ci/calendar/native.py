"""Offline synthetic AAPF / Wiki test. Use clean pinned source trees. No remote writes."""
import argparse, hashlib, json, os, platform, runpy, shutil, sqlite3, subprocess, sys
from pathlib import Path
from unittest.mock import patch
from contextlib import closing

if not __debug__:
    raise RuntimeError("Do not disable assertions")
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('aapf',type=Path)
p.add_argument('framework',type=Path)
p.add_argument('output',type=Path,help='New local directory outside both source trees')
p.add_argument('--native-qa',action='store_true',help='Run reviewed synthetic fixtures with the official POSIX runner')
args=p.parse_args()
here=Path(__file__).resolve().parent
a=args.aapf.resolve(strict=True)
fw=args.framework.resolve(strict=True)
out=args.output.resolve()
assert not out.exists() and not any(out.is_relative_to(k) for k in (a,fw,here))
assert (a/'VERSION').read_text().strip()=='3.4.1'
assert (fw/'VERSION').read_text().strip()=='1.3.1-rc.2'
sha=lambda b:hashlib.sha256(b).hexdigest()
q=a/'skills/aapf-qa/verify.py'
w=a/'skills/aapf-knowledge/wiki.py'
template=fw/'templates/vault'
builder=fw/'.ops/scripts/vault_structure.py'
for f,expected in [(q,'666aaf3c777e02eed8a4b4683e04c097b7958714ed076786ebadaa46381510a0'),
 (w,'edb92db91ea86612f04c5f33e25cc5c929cc50ea1301fc81ad9b635db990e8a3'),
 (builder,'697277679f8d7b23315aead742e063145528d24095d8f703c0f4e2667e2351f0'),
 (template/'system/tools/wiki_intake.py','076b5b4ea24b3aa4a4fd46e5097e58ba613afe0c94abc1e48045bc25a39fa7d1')]:
    assert sha(f.read_bytes())==expected,f
out.mkdir()
home=out/'profile'
home.mkdir()
for key in list(os.environ):
    if key.startswith('GIT_') or key in ('PYTHONPATH','PYTHONHOME'):
        os.environ.pop(key)
os.environ.update(HOME=str(home),USERPROFILE=str(home),PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',
 GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL=os.devnull,GIT_ALLOW_PROTOCOL='file',GIT_TERMINAL_PROMPT='0',
 GIT_CONFIG_COUNT='2',GIT_CONFIG_KEY_0='core.autocrlf',GIT_CONFIG_VALUE_0='false',
 GIT_CONFIG_KEY_1='core.hooksPath',GIT_CONFIG_VALUE_1=str(out/'no-hooks'))
sys.dont_write_bytecode=True
slug='calendar-sample'
results={'platform':platform.system(),'python':platform.python_version(),'scope':'synthetic offline','checks':[]}
def record(label,ok,**info):
    results['checks'].append({'case':label,'ok':bool(ok),**info})
    (out/'report.json').write_text(json.dumps(results,indent=2,ensure_ascii=False),encoding='utf8')
    print(label,'ok' if ok else 'FAIL',flush=True)
    assert ok,(label,info)
def run(cwd,*cmd,expected=0,stdin=None):
    r=subprocess.run([str(t) for t in cmd],cwd=cwd,input=stdin,capture_output=True,timeout=90)
    raw=r.stdout or r.stderr
    try:
        msg=raw.decode('utf-8').strip()
    except UnicodeDecodeError:
        # Isolated Windows Python ignores PYTHONUTF8 and may use the system code page.
        if os.name!='nt': raise
        msg=raw.decode('mbcs').strip()
    assert r.returncode==expected,(cmd,r.returncode,msg[-500:])
    return msg
def git(cwd,*cmd):
    return run(cwd,'git','-c','user.name=Local lab','-c','user.email=lab@example.invalid',*cmd)
def commit(cwd,files,desc):
    git(cwd,'add','--',*files)
    git(cwd,'commit','--only','-qm',desc,'--',*files)
    return git(cwd,'rev-parse','HEAD')
def dump(data):
    return (json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode()
py=sys.executable
qa=runpy.run_path(str(q))
wiki=runpy.run_path(str(w))
repo=out/'example'
repo.mkdir()
git(repo,'init','-q','-b','main')
(repo/'tests').mkdir()
(repo/'INTENT.md').write_bytes(b'# Local synthetic calendar test\n')
plan=json.loads((here/'plan.json').read_bytes())
def version(name,desc,plan):
    (repo/'review.py').write_bytes((here/name).read_bytes())
    (repo/'tests/aapf-verification.json').write_bytes(dump(plan))
    return commit(repo,['review.py','tests/aapf-verification.json','INTENT.md'],desc)
bad=version('mutant.py','Exercise a leap-day regression',plan|dict(cases=plan['cases'][:-1]))
good=version('calendar_example.py','Restore calendar arithmetic',plan)
def verify(*cmd,expected=0):
    return json.loads(run(repo,py,q,'--project',repo,*cmd,expected=expected))
analyses=[verify('inspect','--revision',rev) for rev in (bad,good)]
assert analyses[0]['plan']['cases']==analyses[1]['plan']['cases'][:-1]
assert [x['plan_sha256'] for x in analyses]==['df9a1d5c40f48fc241d1e494836b2a27a5b0fe087ff0142193c8f0284fcdb1a7', '6be20abd6c8c4c578041aa54e18646555542a05d6553e80e76d94d7ed8c07784']
for rev in [bad,good]:
    d=out/rev[:7]
    d.mkdir()
    qa['snapshot'](repo,rev,d,qa['tree'](repo,rev))
    failed=[]
    for case in analyses[1]['plan']['cases']:
        assert case['argv'][:2]==['python3','review.py']
        r=subprocess.run([py,*case['argv'][1:]],cwd=d,capture_output=True,timeout=case['timeout'])
        outcome=qa['evaluate'](case,{'status':'EXECUTED','exit':r.returncode},r.stdout)
        if outcome!='PASS' or r.stderr or r.stdout.decode().strip()!=case['expect']['stdout_contains']:
            failed.append(case['id'])
    record('direct-'+rev[:7],failed==(['leap','leap-sequence'] if rev==bad else []),failed_ids=failed,compared=9)
results['official_qa']='not run'
if args.native_qa:
    if os.name!='posix':
        raise SystemExit('POSIX required for --native-qa')
    native=[]
    for ins in analyses:
        rev=ins['revision']
        nr=verify('run','--revision',rev,'--approve-plan',ins['plan_sha256'],'--backend','trusted-local',expected=int(rev==bad))
        native.append(nr)
        record('native-'+rev[:7],[c['id'] for c in nr['cases'] if c['status']!='PASS']==(['leap'] if rev==bad else []))
    assert verify('gate','--revision',good,'--run-id',native[1]['run_id'])['status']=='PASS'
    fixed=verify('record-fix','--failed',native[0]['run_id'],'--fixed',native[1]['run_id'],'--case','leap','--regression','leap-sequence')
    record('record-fix',fixed['status']=='FIX_VERIFIED')
    results['official_qa']='fixture gate passed'
queue=home/'.aapf/wiki'/slug
for k,t in [('project','decision'),('knowledge','lesson')]:
    target=queue/k
    target.mkdir(parents=True)
    meta=dict(type=t,locator='review.py',revision=good,evidence='9 synthetic checks',value='calendar regression',
        verified=True,shareable=True,significant=True,reusable=True)
    (target/'case.md').write_bytes((json.dumps(meta)+'\n윤일 연속 날짜 회귀 시험 '+k+'\n').encode())
assert not (queue/'policy.json').exists()
found=run(out,py,w,slug).splitlines()
cards={}
for kind in ('project','knowledge'):
    card,=(queue/kind).glob('*.md')
    cards[kind]=wiki['select'](card,kind)
    assert cards[kind][2]==dict(locator='review.py',revision=good)
record('outbox',sorted(found)==sorted('READY '+v[0] for v in cards.values()),lines=found)
path=next((queue/'project').glob('*.md'))
h,body=path.read_text(encoding='utf8').split('\n',1)
def edit_header(name,fields):
    file=path.with_name(name+'.md')
    file.write_bytes((json.dumps(json.loads(h)|fields,ensure_ascii=False)+'\n'+body).encode())
edit_header('new-version',dict(revision='version-only'))
edit_header('no-evidence',dict(evidence=''))
edit_header('no-share',dict(shareable=False))
checked=run(out,py,w,slug).splitlines()
record('hold-and-deduplicate',sorted(checked)==sorted(found+['REVIEW no-evidence.md','REVIEW no-share.md']),lines=checked)
vault=out/'synthetic-vault'
run(out,py,builder,'create',vault)
tools=vault/'system/tools'
checker=tools/'check-raw-intake.py'
review=tools/'wiki_review.py'
record('intake-contract',sha(checker.read_bytes())==wiki['CHECKER']=='7415fcb603bb17173d07e903e6dbaf7b35bbf865e677871b1a5ae539cae06c9e' and sha(review.read_bytes())=='940f1281761946ba0003e6ad2282fa20c7cc5243d829b147b7ef0f2ec7305b95')
reg='system/projects.json'
git(vault,'init','-q','-b','main')
before=commit(vault,['.gitignore',reg,'system/vault-structure-version.txt'],'fixture baseline')
roles=json.loads((vault/reg).read_bytes())
assert slug not in roles['projects']
roles['projects'][slug]='Contributor'
(vault/reg).write_bytes(dump(roles))
registered=commit(vault,[reg],'fixture-only role assignment')
def check(label,base,head,valid,pattern):
    msg=run(vault,py,'-I',checker,'--project',slug,'--base',base,'--head',head,expected=0 if valid else 1)
    record(label,pattern in msg,accepted=valid,detail=msg)
paths={}
for kind in ('project','knowledge'):
    base=git(vault,'rev-parse','HEAD')
    folder=wiki['stage'](vault,slug,*cards[kind])
    doc=vault/folder/(kind+'.md')
    paths[kind]=doc.relative_to(vault).as_posix()
    original=doc.read_bytes()
    if kind=='project':
        doc.write_bytes(original+b'\nchanged')
        damaged=commit(vault,[folder],'synthetic mismatch')
        check('hash-rejected',base,damaged,False,'해시')
        doc.write_bytes(original)
    final=commit(vault,[folder],'validated '+kind)
    if kind=='project':
        check('role-not-in-base',before,final,False,'Contributor')
    check(kind+'-accepted',base,final,True,'통과')
    manifest=json.loads((doc.parent/'manifest.json').read_bytes())
    assert manifest['files'][doc.name]==sha(doc.read_bytes()) and manifest['source']['revision']==good
    try:
        wiki['stage'](vault,slug,*cards[kind])
    except FileExistsError:
        record(kind+'-no-overwrite',doc.read_bytes()==original)
    else:
        raise AssertionError('overwrote previous batch')
check('two-batches-rejected',registered,final,False,'배치 하나')
run(out,py,builder,'check',vault)
scope='llm_wiki_project/raw/inbox/'+slug
sys.path.insert(0,str(tools))
from wiki_intake import Intake
from wiki_store import Store,StoreError,path_parts,TARGET_AREAS
runtime=vault/'.wiki-runtime'
if os.name=='nt':
    runtime.mkdir(exist_ok=True)
intake=Intake(vault)
try:
    intake.scan('local',scope)
except ValueError as e:
    record('disabled-scope','활성화' in str(e))
else:
    raise AssertionError('unexpected acceptance')
intake.configure('local',scope,True)
new=intake.scan('local',scope)
again=intake.scan('local',scope)
record('scan-repeat',new==2 and again==0 and intake.state()['counts']=={'pending':2},first=new,repeat=again)
with closing(intake.connect()) as db:
    rows=[dict(r) for r in db.execute('SELECT * FROM queue ORDER BY id')]
assert set(row['path'] for row in rows)==set(paths.values())
record('queue-bytes',all(row['hash']==sha((vault/row['path']).read_bytes()) for row in rows))

routes={
    paths['project']:f"llm_wiki_project/project/{slug}/records/{cards['project'][0]}.md",
    paths['knowledge']:f"llm_wiki_project/wiki/shared/{slug}-{cards['knowledge'][0]}.md"
}
from wiki_aapf import metadata,proposal_target
chosen={row['path']:proposal_target(metadata(vault,row['path'],row['hash'])) for row in rows}
record('verified-routing',chosen==routes,actual=chosen)
def filter_cli(action,payload):
    return json.loads(run(vault,py,review,action,stdin=dump(payload)))
items=[dict(source='local',id=row['path'],revision=row['hash']) for row in rows]
pending=filter_cli('intake',dict(enabled=['local'],items=items+items))
record('review-pending',len(pending)==2 and all(i['state']=='pending' for i in pending))
def visible(docs):
    return filter_cli('views',dict(documents=docs,views=[dict(name='lab',filters={})]))[0]['versions']
docs=[dict(id=i['id'],revision=i['revision'],approved_revision=i['revision'],readable=True,status='pending',
           comment='',summary='fixture',updated='2026-12-29') for i in pending]
assert not visible(docs)
sim=docs[0]|dict(status='approved',comment='synthetic approval filter input only')
single=visible([sim,docs[1]])
assert single=={sim['id']:sim['revision']}
exclusions=[{'readable':False},{'status':'revoked'},{'revision':'changed'},{'comment':' '},{'status':'held'}]
record('simulated-view-filter',not any(visible([sim|delta]) for delta in exclusions),pending=0,simulated_visible=len(single),excluded_conditions=len(exclusions))

from contextlib import nullcontext
from wiki_search import Search
if os.name=='nt':
    from fixture_io import fixture_io
    try:
        Store(vault)
    except StoreError as exc:
        assert 'POSIX' in str(exc)
    else: raise AssertionError('unexpected native Windows backend')
    outcome=intake.process()
    record('unsupported-store-retry',outcome=={'proposed':0,'failed':2} and intake.state()['counts']=={'retry':2})
    for row in rows:
        intake.retry(row['id'])
    record('requeue',intake.state()['counts']=={'pending':2} and not (runtime/'wiki-store.sqlite3').exists())
    driver=fixture_io(vault,routes)
    results['file_backend']='Windows disposable test files; real SQLite, decisions, intake and search functions. POSIX publisher untested.'
else:
    driver=nullcontext(Store(vault))
    results['file_backend']='Native POSIX Store'
with driver as store:
    search=Search(vault,vectors=False)
    def ids():
        data=search.query('윤일','exact')
        assert not data['limitations'],data['limitations']
        return {d['id'] for d in data['results']}
    outcome=intake.process()
    assert outcome=={'proposed':2,'failed':0},(outcome,intake.state())
    options=store.candidates()
    record('pending-hidden',len(options)==2 and all(x['status']=='pending' for x in options)
        and not store.approved_documents() and not ids() and not search.relationships()['nodes'])
    record('automatic-separation',{x['source']:x['target'] for x in options}==routes,
           targets=sorted(x['target'] for x in options))
    one=next(x for x in options if x['source']==paths['project'])
    two=next(x for x in options if x['source']==paths['knowledge'])
    try:
        store.decide(one['id'],'approve',' ',one['revision'])
    except StoreError:
        record('blank-comment-refused',not ids() and not (vault/one['target']).exists())
    else: raise AssertionError('blank comment accepted')
    changed=store.add_comment(one['id'],'sample review',one['revision'])
    try:store.decide(one['id'],'approve','old revision',one['revision'])
    except StoreError:record('stale-revision-refused',not ids())
    else:raise AssertionError('stale revision accepted')
    approved=store.decide(one['id'],'approve','synthetic decision',changed['revision'])
    record('fixture-publish',approved['status']=='approved' and len(store.approved_documents())==1
        and (vault/one['target']).read_bytes()==one['content'].encode() and not (vault/two['target']).exists())
    record('fixture-search',ids()=={one['id']} and len(search.relationships()['nodes'])==1)
    approved2=store.decide(two['id'],'approve','synthetic knowledge',two['revision'])
    record('second-approval',ids()=={one['id'],two['id']} and (vault/two['target']).read_bytes()==two['content'].encode())
    store.decide(one['id'],'revoke','synthetic revoke',approved['revision'])
    record('fixture-revoke',ids()=={two['id']} and len(store.approved_documents())==1 and (vault/one['target']).is_file())
    mf=(vault/two['source']).parent/'manifest.json'
    old=mf.read_bytes()
    try:
        mf.write_bytes(old+b' ')
        record('changed-manifest-hidden',not ids() and store.candidate(two['id'])['status']=='stale')
    finally:
        mf.write_bytes(old)
    record('stale-needs-new-review',not ids() and not store.approved_documents())
record('no-remote',not git(vault,'remote') and not (queue/'policy.json').exists())
results['status']='PASS' if os.name=='posix' and results['official_qa']!='not run' else 'PARTIAL'
(out/'report.json').write_bytes(dump(results))
print(results['status'],results['file_backend'])
if results['status']!='PASS':
    sys.exit(2)
