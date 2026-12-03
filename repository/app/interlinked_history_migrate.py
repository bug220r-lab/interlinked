"""Guarded THIS-MACHINE History private-root migration."""
from __future__ import annotations
import argparse
from contextlib import ExitStack, contextmanager
import hashlib, json, os, re, shutil, sqlite3, sys, time, uuid
from pathlib import Path
import interlinked_ai_ipc as ipc
import interlinked_configuration as config
import interlinked_history_runtime as runtime
PLAN_FORMAT='interlinked-history-storage-migration-plan-v1'; JOURNAL_FORMAT='interlinked-history-storage-migration-journal-v1'; RECEIPT_FORMAT='interlinked-history-storage-migration-receipt-v1'
GEN=re.compile(r'^[a-f0-9]{32}$'); HEX=re.compile(r'^[a-f0-9]{64}$'); LOCKS=('writer.lock','build.lock','export.lock','sync.lock')
def need(v,m):
    if not v: raise ValueError(m)
def canonical(v): return json.dumps(v,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(',',':')).encode()
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''): h.update(b)
    return h.hexdigest()
def read_json(p,limit=16777216): return runtime._metadata(Path(p),limit)[0]
def atomic_json(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_name(p.name+'.pending-'+uuid.uuid4().hex)
    with t.open('xb') as f:f.write(canonical(v));f.flush();os.fsync(f.fileno())
    os.replace(t,p)
def files(root,exclude=()):
    out=[]
    for p in sorted((x for x in Path(root).rglob('*') if x.is_file()),key=lambda x:x.relative_to(root).as_posix().casefold()):
        rel=p.relative_to(root).as_posix()
        if rel in exclude or rel.endswith(('.lock','-wal','-shm')):continue
        out.append({'path':rel,'bytes':p.stat().st_size,'sha256':sha(p)})
    return out
def inv(rows):return hashlib.sha256(canonical(rows)).hexdigest()
def copy_verified(src,dst,rows):
    src,dst=Path(src),Path(dst);need(not dst.exists(),'Migration destination payload already exists.');dst.mkdir(parents=True)
    for row in rows:
        s=src/Path(row['path']);need(s.is_file() and s.stat().st_size==row['bytes'] and sha(s)==row['sha256'],'Prepared source payload changed.')
        d=dst/Path(row['path']);d.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(s,d)
    need(files(dst)==rows,'Restored payload inventory differs.')
def sqlite_backup(src,dst):
    src,dst=Path(src),Path(dst);dst.parent.mkdir(parents=True,exist_ok=True)
    s=sqlite3.connect('file:'+src.as_posix()+'?mode=ro',uri=True);d=sqlite3.connect(dst)
    try:
        s.execute('PRAGMA trusted_schema=OFF');s.backup(d);need(d.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Controls backup failed integrity verification.');d.commit()
    finally:
        d.close();s.close()
def db_state(p):
    d=sqlite3.connect('file:'+Path(p).as_posix()+'?mode=ro',uri=True)
    try:
        d.row_factory=sqlite3.Row;tables={r[0] for r in d.execute("select name from sqlite_master where type='table'")};req={'exclusions','memories','project_assignments','exclusion_meta','exclusion_outbox','exclusion_unresolved','exclusion_receipts','exclusion_pairings'};need(req<=tables,'Controls database schema is incomplete.')
        m=d.execute('select replica_id,ordinal,migrated,policy_revision from exclusion_meta where id=1').fetchone();need(m and GEN.fullmatch(m['replica_id']),'Replica control identity is invalid.')
        return {'replicaId':m['replica_id'],'ordinal':m['ordinal'],'migrated':m['migrated'],'policyRevision':m['policy_revision'],'pendingExclusions':d.execute('select count(*) from exclusion_outbox').fetchone()[0],'unresolvedExclusions':d.execute('select count(*) from exclusion_unresolved').fetchone()[0],'enabledExclusions':d.execute('select count(*) from exclusions where enabled=1').fetchone()[0],'memories':d.execute('select count(*) from memories').fetchone()[0],'projects':d.execute('select count(*) from project_assignments').fetchone()[0]}
    finally:
        d.close()
@contextmanager
def leases(root):
    import msvcrt
    with ExitStack() as stack:
        for name in LOCKS:
            f=stack.enter_context(open(Path(root)/name,'a+b'))
            if f.tell()==0:f.write(b'0');f.flush()
            f.seek(0)
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as e:raise ValueError('History migration requires fresh quiescence; a writer lock is held.') from e
            def unlock(x=f):x.seek(0);msvcrt.locking(x.fileno(),msvcrt.LK_UNLCK,1)
            stack.callback(unlock)
        yield
def protect_tree(root,sid):
    for p in (Path(root),*sorted(Path(root).rglob('*'),key=lambda x:len(x.parts))):ipc.protect_file(p,sid);ipc.verify_file(p,sid)
def source_layout(base):
    base=Path(base);config.ordinary(base);history=base/'History';rt=base/'HistoryRuntime';rep=history/'replica';active=read_json(rep/'ACTIVE.json');need(GEN.fullmatch(active.get('generationId','')) and HEX.fullmatch(active.get('snapshotId','')),'Source replica has no verified active snapshot.')
    gen=rep/'generations'/active['generationId'];info=read_json(gen/'generation.json');need(info.get('format')=='interlinked-history-generation-v1' and info.get('generationId')==active['generationId'] and info.get('complete') is True and info.get('semantic') is True,'Source generation is incomplete.')
    owner=read_json(rep/'OWNER.json');need(owner.get('format')=='interlinked-history-owner-v1' and owner.get('role')=='replica','Source replica ownership differs.');owner_root=Path(owner.get('root',''));need(owner_root.name=='replica' and owner_root.parent.name=='History','Source replica ownership differs.');controls=rep/'controls.sqlite3';state=db_state(controls);py=rt/('py%d%d'%sys.version_info[:2]);git=rt/'git-2.56.0.4';need(sha(py/'DEPENDENCIES.json')==runtime.EXPECTED_MANIFESTS[sys.version_info[:2]],'Source Python dependency manifest differs.');need(sha(git/'GIT-CHECKSUMS.json')==runtime.GIT_MANIFEST_SHA256,'Source Git dependency manifest differs.')
    return {'base':base,'replica':rep,'runtime':rt,'active':active,'info':info,'controls':controls,'state':state,'py':py,'git':git,'owner':owner}
def assert_machine(kit,dst):
    need(os.name=='nt' and os.environ.get('COMPUTERNAME','').upper()=='THIS-MACHINE','Run on THIS-MACHINE.');need(Path(kit).resolve()==runtime.DESKTOP_KIT.resolve() and Path(dst).resolve()==runtime.DESKTOP_PRIVATE.resolve(),'History migration target differs from selector contract.');return ipc.process_identity()['sid']
def prepare(plan_path,source_base=runtime.LEGACY_PACKAGE,destination=runtime.DESKTOP_PRIVATE,kit=runtime.DESKTOP_KIT):
    sid=assert_machine(kit,destination);kit,destination=Path(kit),Path(destination);state=kit/'INTERLINKED-GUI-State';need(read_json(state/'OWNER.json')=={'format':'interlinked-gui-state-v1','kit':str(kit),'demo':False},'GUI state ownership differs.');locator=state/'history-storage.json';need(not locator.exists(),'History storage locator is already published; reconcile instead.');need(destination.is_dir() and not any(destination.iterdir()),'Private destination must exist and be empty.');src=source_layout(source_base);rr=files(src['replica'],{'controls.sqlite3'});pr,gr=files(src['py']),files(src['git']);required=sum(x['bytes'] for x in rr+pr+gr)+src['controls'].stat().st_size;free=shutil.disk_usage(destination).free;need(free>=required*2+1073741824,'Insufficient free space for guarded History migration.')
    v={'format':PLAN_FORMAT,'planId':uuid.uuid4().hex,'preparedUtc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'computer':'THIS-MACHINE','sid':sid,'kit':str(kit),'destination':str(destination),'sourceBase':str(src['base']),'locator':str(locator),'generationId':src['active']['generationId'],'snapshotId':src['active']['snapshotId'],'records':src['info'].get('records'),'chunks':src['info'].get('chunks'),'controlsState':src['state'],'controlsSha256':sha(src['controls']),'replicaFiles':rr,'replicaInventorySha256':inv(rr),'pythonDirectory':src['py'].name,'pythonManifestSha256':runtime.EXPECTED_MANIFESTS[sys.version_info[:2]],'pythonFiles':pr,'pythonInventorySha256':inv(pr),'gitDirectory':src['git'].name,'gitManifestSha256':runtime.GIT_MANIFEST_SHA256,'gitFiles':gr,'gitInventorySha256':inv(gr),'requiredBytes':required,'freeBytes':free,'recovery':'Before locator publication remove only this transaction owned unused destination; after publication or use reconcile forward.'};v['planSha256']=hashlib.sha256(canonical(v)).hexdigest();atomic_json(plan_path,v);return v
def validate(plan_path):
    p=read_json(plan_path);u=dict(p);digest=u.pop('planSha256',None);need(p.get('format')==PLAN_FORMAT and digest==hashlib.sha256(canonical(u)).hexdigest(),'History migration plan identity differs.');need(assert_machine(p['kit'],p['destination'])==p['sid'],'History migration identity changed.');s=source_layout(p['sourceBase']);need((s['active']['generationId'],s['active']['snapshotId'])==(p['generationId'],p['snapshotId']),'Active source generation changed.');need(sha(s['controls'])==p['controlsSha256'] and s['state']==p['controlsState'],'Mutable source controls changed; prepare again.');need(inv(files(s['replica'],{'controls.sqlite3'}))==p['replicaInventorySha256'] and inv(files(s['py']))==p['pythonInventorySha256'] and inv(files(s['git']))==p['gitInventorySha256'],'Source payload changed.');return p,s
def apply(plan_path,journal_path,receipt_path):
    p,s=validate(plan_path);dst,locator=Path(p['destination']),Path(p['locator']);need(dst.is_dir() and not any(dst.iterdir()) and not locator.exists(),'Destination or locator changed.');j={'format':JOURNAL_FORMAT,'transactionId':uuid.uuid4().hex,'planId':p['planId'],'status':'APPLYING','phase':'REVALIDATED','phases':['REVALIDATED'],'locatorPublished':False,'destinationUsed':False,'failure':None}
    def phase(n):j['phase']=n;j['phases'].append(n);atomic_json(journal_path,j)
    atomic_json(journal_path,j)
    try:
      with leases(s['replica']):
        p,s=validate(plan_path);phase('QUIESCENCE_ACQUIRED');history,rt=dst/'History',dst/'HistoryRuntime';rep=history/'replica';history.mkdir();rt.mkdir();owner={'format':'interlinked-history-storage-owner-v1','computer':'THIS-MACHINE','sid':p['sid'],'kit':p['kit'],'root':p['destination'],'migrationReceiptSha256':'0'*64};atomic_json(dst/'OWNER.json',owner);phase('PROTECTED_ROOT_CREATED');copy_verified(s['replica'],rep,p['replicaFiles']);atomic_json(rep/'OWNER.json',{'format':'interlinked-history-owner-v1','root':str(rep),'role':'replica'});backup=dst/'Migration'/j['transactionId']/'controls.sqlite3';sqlite_backup(s['controls'],backup);shutil.copyfile(backup,rep/'controls.sqlite3');need(db_state(rep/'controls.sqlite3')==p['controlsState'],'Restored controls state differs.');phase('REPLICA_RESTORED');copy_verified(s['py'],rt/p['pythonDirectory'],p['pythonFiles']);copy_verified(s['git'],rt/p['gitDirectory'],p['gitFiles']);phase('DEPENDENCIES_RESTORED');protect_tree(dst,p['sid']);phase('DESTINATION_PROTECTED');receipt={'format':RECEIPT_FORMAT,'transactionId':j['transactionId'],'planId':p['planId'],'computer':'THIS-MACHINE','sid':p['sid'],'kit':p['kit'],'destination':p['destination'],'sourceBase':p['sourceBase'],'generationId':p['generationId'],'snapshotId':p['snapshotId'],'controlsState':p['controlsState'],'replicaInventorySha256':p['replicaInventorySha256'],'pythonManifestSha256':p['pythonManifestSha256'],'gitManifestSha256':p['gitManifestSha256'],'completedPhases':j['phases']+['SELECTOR_READY'],'completedUtc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'status':'COMPLETED'};raw=canonical(receipt);rh=hashlib.sha256(raw).hexdigest();owner['migrationReceiptSha256']=rh;atomic_json(dst/'OWNER.json',owner);ipc.protect_file(dst/'OWNER.json',p['sid']);Path(receipt_path).parent.mkdir(parents=True,exist_ok=True);Path(receipt_path).write_bytes(raw);ipc.protect_file(receipt_path,p['sid']);phase('SELECTOR_READY');loc={'format':'interlinked-history-storage-locator-v1','computer':'THIS-MACHINE','sid':p['sid'],'kit':p['kit'],'base':p['destination'],'migrationReceiptSha256':rh};atomic_json(locator,loc);ipc.protect_file(locator,p['sid']);ipc.verify_file(locator,p['sid']);j['locatorPublished']=True;phase('LOCATOR_PUBLISHED');runtime._storage_pin=None;paths=runtime._desktop_storage();need(paths['history']==history and paths['runtime']==rt,'Installed selector chose another root.');j['status']='COMPLETED';phase('COMPLETED');return receipt
    except BaseException as e:j['status']='RECOVERY_REQUIRED';j['failure']=type(e).__name__+': '+str(e);atomic_json(journal_path,j);raise
def reconcile(journal_path,locator=runtime.DESKTOP_KIT/'INTERLINKED-GUI-State/history-storage.json'):
    j=read_json(journal_path);need(j.get('format')==JOURNAL_FORMAT,'Invalid migration journal.');published=Path(locator).exists();used=(runtime.DESKTOP_PRIVATE/'History/replica/writer.lock').exists() or j.get('destinationUsed') is True;return {'transactionId':j['transactionId'],'status':j['status'],'phase':j['phase'],'locatorPublished':published,'destinationUsed':used,'recoveryAction':'resume_forward' if published or used else 'safe_to_remove_unpublished_attempt','warning':'Never restore prepared controls over destination writes.' if published or used else None}
def main(argv=None):
    q=argparse.ArgumentParser();s=q.add_subparsers(dest='command',required=True);p=s.add_parser('prepare');p.add_argument('--plan',required=True);p.add_argument('--source-base',default=str(runtime.LEGACY_PACKAGE));a=s.add_parser('apply');a.add_argument('--plan',required=True);a.add_argument('--journal',required=True);a.add_argument('--receipt',required=True);r=s.add_parser('reconcile');r.add_argument('--journal',required=True);x=q.parse_args(argv);v=prepare(x.plan,x.source_base) if x.command=='prepare' else apply(x.plan,x.journal,x.receipt) if x.command=='apply' else reconcile(x.journal);print(json.dumps(v,sort_keys=True));return 0
if __name__=='__main__':raise SystemExit(main())
