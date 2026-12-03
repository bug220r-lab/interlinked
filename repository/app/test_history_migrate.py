"""Synthetic transaction tests for the History private-root migrator."""
import json, os, sqlite3, sys, tempfile, unittest
from contextlib import ExitStack
from pathlib import Path
from unittest import mock
import interlinked_history_migrate as migrate
import interlinked_history_runtime as runtime

class Migration(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(prefix='history-migrate-');self.top=Path(self.tmp.name);self.kit=self.top/'kit';self.state=self.kit/'INTERLINKED-GUI-State';self.dst=self.top/'private';self.src=self.top/'source';self.plan=self.top/'plan.json';self.journal=self.top/'journal.json';self.receipt=self.top/'receipt.json';self.sid='S-1-5-21-1-2-3-1001';self.gen='1'*32;self.snap='2'*64
  for p in (self.state,self.dst,self.src/'History/replica/generations'/self.gen,self.src/'HistoryRuntime'/('py%d%d'%sys.version_info[:2]),self.src/'HistoryRuntime/git-2.56.0.4'):p.mkdir(parents=True)
  self.write(self.state/'OWNER.json',{'format':'interlinked-gui-state-v1','kit':str(self.kit),'demo':False});rep=self.src/'History/replica';self.write(rep/'OWNER.json',{'format':'interlinked-history-owner-v1','root':str(rep),'role':'replica'});self.write(rep/'ACTIVE.json',{'generationId':self.gen,'snapshotId':self.snap});self.write(rep/'generations'/self.gen/'generation.json',{'format':'interlinked-history-generation-v1','generationId':self.gen,'complete':True,'semantic':True,'records':7,'chunks':9});(rep/'generations'/self.gen/'index.sqlite3').write_bytes(b'index');(rep/'generations'/self.gen/'vectors.npy').write_bytes(b'vectors')
  db=sqlite3.connect(rep/'controls.sqlite3');db.executescript("create table exclusions(scope,value,enabled);create table memories(x);create table project_assignments(x);create table exclusion_meta(id integer primary key,replica_id,ordinal,migrated,policy_revision);insert into exclusion_meta values(1,'33333333333333333333333333333333',4,1,5);create table exclusion_outbox(x);insert into exclusion_outbox values(1);create table exclusion_unresolved(x);create table exclusion_receipts(x);create table exclusion_pairings(x);insert into exclusions values('source','secret',1);");db.commit();db.close()
  py=self.src/'HistoryRuntime'/('py%d%d'%sys.version_info[:2]);git=self.src/'HistoryRuntime/git-2.56.0.4';(py/'DEPENDENCIES.json').write_text('{}');(py/'payload.bin').write_bytes(b'python');(git/'GIT-CHECKSUMS.json').write_text('{}');(git/'cmd').mkdir();(git/'cmd/git.exe').write_bytes(b'git')
  self.stack=ExitStack();self.stack.enter_context(mock.patch.object(runtime,'DESKTOP_KIT',self.kit));self.stack.enter_context(mock.patch.object(runtime,'DESKTOP_PRIVATE',self.dst));self.stack.enter_context(mock.patch.object(runtime,'LEGACY_PACKAGE',self.src));self.stack.enter_context(mock.patch.object(runtime,'EXPECTED_MANIFESTS',{sys.version_info[:2]:migrate.sha(py/'DEPENDENCIES.json')}));self.stack.enter_context(mock.patch.object(runtime,'GIT_MANIFEST_SHA256',migrate.sha(git/'GIT-CHECKSUMS.json')));self.stack.enter_context(mock.patch.object(migrate.runtime,'DESKTOP_KIT',self.kit));self.stack.enter_context(mock.patch.object(migrate.runtime,'DESKTOP_PRIVATE',self.dst));self.stack.enter_context(mock.patch.object(migrate.runtime,'LEGACY_PACKAGE',self.src));self.stack.enter_context(mock.patch.object(migrate.runtime,'EXPECTED_MANIFESTS',{sys.version_info[:2]:migrate.sha(py/'DEPENDENCIES.json')}));self.stack.enter_context(mock.patch.object(migrate.runtime,'GIT_MANIFEST_SHA256',migrate.sha(git/'GIT-CHECKSUMS.json')));self.stack.enter_context(mock.patch.object(migrate,'assert_machine',return_value=self.sid));self.stack.enter_context(mock.patch.object(migrate.shutil,'disk_usage',return_value=type('D',(),{'free':10**12})()))
 def tearDown(self):self.stack.close();self.tmp.cleanup()
 def write(self,p,v):p.write_text(json.dumps(v),encoding='utf-8')
 def prepared(self):return migrate.prepare(self.plan,self.src,self.dst,self.kit)
 def test_prepare_is_non_mutating_and_records_state(self):
  p=self.prepared();self.assertFalse((self.dst/'History').exists());self.assertEqual(p['controlsState']['pendingExclusions'],1);self.assertEqual(p['generationId'],self.gen)
 def test_wrong_identity_and_conflicting_destination_refused(self):
  with mock.patch.object(migrate,'assert_machine',side_effect=ValueError('identity')):self.assertRaises(ValueError,migrate.prepare,self.plan,self.src,self.dst,self.kit)
  (self.dst/'unexpected').write_text('x');self.assertRaisesRegex(ValueError,'empty',migrate.prepare,self.plan,self.src,self.dst,self.kit)
 def test_source_drift_refused(self):
  self.prepared();(self.src/'History/replica/generations'/self.gen/'vectors.npy').write_bytes(b'changed');self.assertRaisesRegex(ValueError,'payload changed',migrate.validate,self.plan)
 def test_controls_backup_preserves_pending_exclusion(self):
  self.prepared();backup=self.top/'backup.db';migrate.sqlite_backup(self.src/'History/replica/controls.sqlite3',backup);self.assertEqual(migrate.db_state(backup)['pendingExclusions'],1);self.assertEqual(migrate.db_state(backup)['enabledExclusions'],1)
 def test_corrupt_runtime_refused(self):
  self.prepared();(self.src/'HistoryRuntime'/('py%d%d'%sys.version_info[:2])/'payload.bin').write_bytes(b'bad');self.assertRaisesRegex(ValueError,'payload changed',migrate.validate,self.plan)
 def test_lock_refusal(self):
  if os.name!='nt':self.skipTest('Windows lock contract')
  import msvcrt
  p=self.src/'History/replica/writer.lock';f=open(p,'a+b');f.write(b'0');f.flush();f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
  try:
   with self.assertRaisesRegex(ValueError,'quiescence'):
    with migrate.leases(self.src/'History/replica'):pass
  finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1);f.close()
 def test_reconcile_distinguishes_publication_and_use(self):
  self.write(self.journal,{'format':migrate.JOURNAL_FORMAT,'transactionId':'x','status':'RECOVERY_REQUIRED','phase':'REPLICA_RESTORED','destinationUsed':False});self.assertEqual(migrate.reconcile(self.journal,self.state/'history-storage.json')['recoveryAction'],'safe_to_remove_unpublished_attempt');self.write(self.state/'history-storage.json',{});self.assertEqual(migrate.reconcile(self.journal,self.state/'history-storage.json')['recoveryAction'],'resume_forward')
 def test_selector_acceptance_is_required_after_locator(self):
  self.prepared()
  def protect(p,sid):return None
  with mock.patch.object(migrate,'protect_tree'),mock.patch.object(migrate.ipc,'protect_file'),mock.patch.object(migrate.ipc,'verify_file'),mock.patch.object(migrate.runtime,'_desktop_storage',side_effect=ValueError('selector refused')):
   with self.assertRaisesRegex(ValueError,'selector refused'):migrate.apply(self.plan,self.journal,self.receipt)
   self.assertTrue((self.state/'history-storage.json').exists());self.assertEqual(migrate.read_json(self.journal)['status'],'RECOVERY_REQUIRED')
if __name__=='__main__':unittest.main()
