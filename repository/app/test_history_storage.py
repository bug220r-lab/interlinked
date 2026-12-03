"""Owned storage selection and privacy boundaries; synthetic files only."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import interlinked_configuration as files
import interlinked_history_runtime as runtime
import interlinked_ai_workspaces as workspaces
import interlinked_ai_ipc as ipc


class StorageSelection(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='history-storage-fixture-')
        self.top = Path(self.temp.name).resolve()
        self.kit = self.top / 'kit'
        self.base = self.top / 'private'
        self.state = self.kit / 'INTERLINKED-GUI-State'
        self.locator = self.state / 'history-storage.json'
        self.sid = 'S-1-5-21-1-2-3-1001'
        self.gen = '1' * 32
        self.receipt = '2' * 64
        self.replica = self.base / 'History/replica'
        self.generation = self.replica / 'generations' / self.gen
        self.dependencies = self.base / 'HistoryRuntime' / ('py%d%d' % runtime.sys.version_info[:2])
        for path in (self.state, self.generation, self.dependencies, self.base / 'HistoryRuntime/git-2.56.0.4'):
            path.mkdir(parents=True)
        self.write(self.state / 'OWNER.json', dict(format='interlinked-gui-state-v1', kit=str(self.kit), demo=False))
        self.value = dict(format='interlinked-history-storage-locator-v1', computer='THIS-MACHINE', sid=self.sid,
                          kit=str(self.kit), base=str(self.base), migrationReceiptSha256=self.receipt)
        self.write(self.locator, self.value)
        self.owner = dict(self.value, format='interlinked-history-storage-owner-v1', root=str(self.base))
        self.owner.pop('base')
        self.write(self.base / 'OWNER.json', self.owner)
        self.write(self.replica / 'OWNER.json', dict(format='interlinked-history-owner-v1', root=str(self.replica), role='replica'))
        self.write(self.replica / 'ACTIVE.json', dict(generationId=self.gen, snapshotId='3' * 64))
        self.info = dict(format='interlinked-history-generation-v1', generationId=self.gen, complete=True, semantic=True)
        self.write(self.generation / 'generation.json', self.info)
        for path in (self.replica / 'controls.sqlite3', self.generation / 'index.sqlite3', self.generation / 'vectors.npy',
                     self.dependencies / 'DEPENDENCIES.json', self.base / 'HistoryRuntime/git-2.56.0.4/GIT-CHECKSUMS.json'):
            path.write_bytes(b'SYNTHETIC NOT A DATABASE OR RUNTIME')
        self.security_calls = []
        self.stack = ExitStack()
        for name, value in (('DESKTOP_KIT', self.kit), ('DESKTOP_PRIVATE', self.base), ('_storage_pin', None),
                            ('__file__', str(self.kit / 'INTERLINKED-App/interlinked_history_runtime.py'))):
            self.stack.enter_context(mock.patch.object(runtime, name, value))
        self.stack.enter_context(mock.patch.object(runtime.socket, 'gethostname', return_value='THIS-MACHINE'))
        self.stack.enter_context(mock.patch.object(runtime, '_owned', side_effect=lambda path, sid, private=False: self.security_calls.append((path, sid, private))))
        ipc = SimpleNamespace(process_identity=lambda: dict(sid=self.sid))
        self.stack.enter_context(mock.patch.object(runtime, '_sibling', side_effect=lambda name: files if name=='interlinked_configuration' else ipc))
        # Windows executes the actual final-handle path query on ordinary synthetic files.
        if os.name != 'nt':
            self.stack.enter_context(mock.patch.object(runtime.os, 'name', 'nt'))
            self.stack.enter_context(mock.patch.object(runtime, '_physical_path', side_effect=lambda path: files.ordinary(path)))

    def tearDown(self):
        self.stack.close()
        self.temp.cleanup()

    def write(self, path, value):
        path.write_text(json.dumps(value), encoding='utf-8')

    def test_initialized_root_selected_without_qa_creation(self):
        paths = runtime.storage_paths()
        self.assertEqual(paths['history'], self.base / 'History')
        self.assertEqual(paths['runtime'], self.base / 'HistoryRuntime')
        self.assertFalse(paths['acceptance'].exists())
        self.assertIn((self.locator, self.sid, True), self.security_calls)
        self.assertIn((self.state, self.sid, False), self.security_calls)

    def test_environment_cannot_redirect_selected_root(self):
        with mock.patch.dict(os.environ, LOCALAPPDATA=str(self.top / 'foreign'), USERPROFILE=str(self.top / 'foreign')):
            self.assertEqual(runtime.history_root(), self.base / 'History')

    def test_missing_locator_fails_before_any_empty_store(self):
        self.locator.unlink()
        before = sorted(str(p.relative_to(self.top)) for p in self.top.rglob('*'))
        with self.assertRaises((ValueError, OSError)):
            runtime.storage_paths()
        self.assertEqual(before, sorted(str(p.relative_to(self.top)) for p in self.top.rglob('*')))

    def test_foreign_machine_sid_kit_base_and_schema_refused(self):
        for key, value in (('computer','MSI'), ('sid','S-1-0'), ('kit',str(self.top)), ('base',str(self.top / 'other')), ('migrationReceiptSha256','invalid')):
            self.write(self.locator, dict(self.value, **{key:value}))
            with self.assertRaisesRegex(ValueError, 'locator identity'):
                runtime.storage_paths()
        self.write(self.locator, dict(self.value, extra=True))
        with self.assertRaises(ValueError):runtime.storage_paths()

    def test_gui_owner_and_private_owner_must_match(self):
        self.write(self.state / 'OWNER.json', dict(format='interlinked-gui-state-v1', kit=str(self.kit), demo=True))
        with self.assertRaisesRegex(ValueError, 'another installation'):runtime.storage_paths()
        self.write(self.state / 'OWNER.json', dict(format='interlinked-gui-state-v1', kit=str(self.kit), demo=False))
        self.write(self.base / 'OWNER.json', dict(self.owner, migrationReceiptSha256='4'*64))
        with self.assertRaisesRegex(ValueError, 'ownership differs'):runtime.storage_paths()

    def test_owner_acl_failure_is_not_fallback(self):
        with mock.patch.object(runtime, '_owned', side_effect=ValueError('wrong_owner')):
            with self.assertRaisesRegex(ValueError, 'wrong_owner'):runtime.storage_paths()

    def test_in_process_locator_change_requires_restart(self):
        runtime.storage_paths()
        self.locator.write_text(json.dumps(self.value, indent=2), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'selection changed'):runtime.storage_paths()

    def test_missing_initialized_files_refused_without_creation(self):
        for path in (self.replica / 'OWNER.json', self.replica / 'ACTIVE.json', self.replica / 'controls.sqlite3',
                     self.dependencies / 'DEPENDENCIES.json', self.generation / 'vectors.npy'):
            raw = path.read_bytes();path.unlink()
            with self.assertRaises((ValueError, OSError)):runtime.storage_paths()
            self.assertFalse(path.exists());path.write_bytes(raw)

    def test_active_and_generation_identity_checked(self):
        self.write(self.replica / 'ACTIVE.json', dict(generationId='../foreign',snapshotId='3'*64))
        with self.assertRaisesRegex(ValueError, 'verified active'):runtime.storage_paths()
        self.write(self.replica / 'ACTIVE.json', dict(generationId=self.gen,snapshotId='3'*64))
        for key, value in (('generationId','4'*32), ('complete',False), ('semantic',False)):
            self.write(self.generation / 'generation.json', dict(self.info, **{key:value}))
            with self.assertRaisesRegex(ValueError, 'generation is incomplete'):runtime.storage_paths()

    def test_duplicate_metadata_keys_refused(self):
        self.locator.write_text('{"format":1,"format":2}',encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Duplicate'):runtime.storage_paths()

    def test_generation_receipt_keeps_existing_metadata_limit(self):
        self.write(self.generation / 'generation.json',dict(self.info,receipt={'synthetic':'x'*100000}))
        self.assertEqual(runtime.storage_paths()['history'],self.base/'History')

    def test_git_ancestor_refused(self):
        (self.top / '.git').mkdir()
        with self.assertRaisesRegex(ValueError, 'cloud, Git or managed cache'):runtime.storage_paths()

    def test_unexpected_final_path_refused(self):
        with mock.patch.object(runtime, '_physical_path', side_effect=ValueError('unexpected location')):
            with self.assertRaisesRegex(ValueError, 'unexpected location'):runtime.storage_paths()
        self.assertTrue(runtime._same_path(r'\\?\C:\Users\Jude\INTERLINKED-Private',r'C:\Users\Jude\INTERLINKED-Private'))
        self.assertFalse(runtime._same_path(r'C:\Users\Jude\INTERLINKED-Private',r'C:\Users\Jude\AppData\Local\Packages\other'))

    def test_links_cloud_and_offline_attributes_keep_common_guard(self):
        original = files.os.lstat
        for attributes in (0x400, 0x1000, 0x40000, 0x400000):
            def changed(path, *args, **kwargs):
                stat = original(path,*args,**kwargs)
                if runtime._same_path(path,self.base):
                    return SimpleNamespace(st_file_attributes=attributes,st_mode=stat.st_mode,st_nlink=stat.st_nlink)
                return stat
            # The cloud recall bit is refreshed by the native attributes guard.
            if attributes==0x40000:continue
            with mock.patch.object(files.os,'lstat',side_effect=changed):
                with self.assertRaises(ValueError):runtime.storage_paths()

    def test_msi_root_selection_unchanged_without_desktop_locator(self):
        self.locator.unlink()
        with mock.patch.object(runtime.socket,'gethostname',return_value='MSI'), mock.patch.dict(os.environ,LOCALAPPDATA=str(self.top/'msi-local')):
            self.assertEqual(runtime.storage_paths()['history'],self.top/'msi-local/INTERLINKED/History')
            self.assertEqual(runtime.storage_paths()['runtime'],self.top/'msi-local/INTERLINKED/HistoryRuntime')

    def test_other_installed_host_cannot_select_legacy_by_environment(self):
        with mock.patch.object(runtime.socket,'gethostname',return_value='UNREVIEWED'), self.assertRaisesRegex(ValueError,'not configured for this computer'):
            runtime.storage_paths()

    def test_source_fixture_behavior_remains_explicit(self):
        with mock.patch.object(runtime,'__file__',str(self.top/'repository/app/interlinked_history_runtime.py')), mock.patch.dict(os.environ,LOCALAPPDATA=str(self.top/'fixture-local')):
            self.assertEqual(runtime.storage_paths()['history'],self.top/'fixture-local/INTERLINKED/History')

    def test_loaded_dependencies_do_not_bypass_changed_locator(self):
        runtime.storage_paths()
        self.locator.unlink()
        with mock.patch.object(runtime,'_loaded',True), self.assertRaises((ValueError,OSError)):
            runtime.load_dependencies()

    def test_git_and_python_use_same_selector(self):
        with mock.patch.object(runtime,'storage_paths',side_effect=ValueError('selector refused')):
            with self.assertRaisesRegex(ValueError,'selector refused'):runtime.load_git()
            with self.assertRaisesRegex(ValueError,'selector refused'):runtime.load_dependencies()


class PrivacyBoundaries(unittest.TestCase):
    def test_new_legacy_physical_logical_qa_and_parents(self):
        for root in runtime.private_storage_roots():
            for path in (root,root/'nested/passages.json'):
                self.assertTrue(runtime.private_storage_path(path))
                self.assertTrue(workspaces.private_history_path(path))
            self.assertTrue(runtime.private_storage_path(root.parent,ancestors=True))
        self.assertFalse(runtime.private_storage_path(Path(r'C:\Users\Jude\Documents\Codex\INTERLINKED')))

    def test_dotdot_alias_is_still_private(self):
        path=runtime.DESKTOP_PRIVATE/'untrusted'/'..'/'History'/'record.json'
        self.assertTrue(runtime.private_storage_path(path))
        self.assertTrue(workspaces.private_history_path(path))

    def test_owner_marker_boundary_retained(self):
        with tempfile.TemporaryDirectory(prefix='history-storage-marker-') as temporary:
            root=Path(temporary);(root/'OWNER.json').write_text(json.dumps(dict(format='interlinked-history-other-v1')))
            self.assertTrue(workspaces.private_history_path(root/'record.json'))

    def test_registered_ancestor_refused_without_opening_private_files(self):
        service=workspaces.Workspaces.__new__(workspaces.Workspaces)
        service.projects=lambda:[dict(id='fixture',root=str(runtime.DESKTOP_PRIVATE.parent))]
        with mock.patch.object(workspaces,'ordinary',side_effect=lambda p:p), mock.patch.object(workspaces,'private_history_path',return_value=False):
            with self.assertRaisesRegex(ValueError,'cannot be registered'):service._project('fixture',False)


@unittest.skipUnless(os.name=='nt','Windows owner/ACL contract')
class NativeOwnership(unittest.TestCase):
    def test_existing_owner_and_new_private_acl_are_distinct(self):
        with tempfile.TemporaryDirectory(prefix='history-storage-owner-') as temporary:
            path=Path(temporary).resolve()/'synthetic.json';path.write_text('{}')
            sid=ipc.process_identity()['sid']
            runtime._owned(path,sid,private=False)
            with self.assertRaises((ValueError,RuntimeError)):runtime._owned(path,'S-1-0-0',private=False)
            ipc.protect_file(path,sid)
            runtime._owned(path,sid,private=True)


if __name__=='__main__':unittest.main()
