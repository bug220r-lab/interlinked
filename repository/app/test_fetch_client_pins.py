"""Source-only checks for the reviewed Fetch client generations."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT / 'outputs/Project-Library-2026-10-29/Client'
LEGACY_ENGINE = '3d66f560abee179b861867d9ebea6c64bff21ae240c88712db957496f5d1109d'
LEGACY_SEAL = '362517385124df2ad6d55363fc0b39d072b4378c11e3f468b1bfebf8bc21f3fc'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class FetchPins(unittest.TestCase):
    def test_current_sources_match_the_complete_launcher_chain(self):
        base = load('fetch_base', 'work/magix-workspace-launcher/magix_workspace.py')
        launcher = load('fetch_launcher', 'work/magix-buddy/candidate/magix_projects.py')
        buddy = load('fetch_buddy', 'app/interlinked_buddy.py')
        gui = load('fetch_gui', 'app/interlinked_gui.py')
        seal = CLIENT / 'HELPER-CHECKSUMS.json'
        engine = CLIENT / 'project_library.py'
        manifest = json.loads(seal.read_bytes())
        row = next(item for item in manifest['files'] if item['path'] == engine.name)
        self.assertEqual((row['bytes'], row['sha256']), (engine.stat().st_size, digest(engine)))
        self.assertEqual(manifest['engineSha256'], base.ENGINE_SHA)
        self.assertEqual(base.ENGINE_SHA, digest(engine))
        for pin in (base.SEAL_SHA, buddy.CLIENT_SEAL_SHA, gui.CLIENT_SEAL_SHA):
            self.assertEqual(pin, digest(seal))
        self.assertEqual(launcher.BASE_SHA, digest(Path(base.__file__)))
        self.assertEqual(launcher.BUDDY_SHA, digest(Path(buddy.__file__)))
        self.assertEqual(gui.MAGIX_SHA, digest(Path(launcher.__file__)))
        self.assertEqual(gui.BASE_SHA, launcher.BASE_SHA)
        other_base = ROOT / 'work/magix-bootstrap-fix-2026-10-29/magix_workspace.py'
        self.assertEqual(digest(other_base), launcher.BASE_SHA)
        other_launcher = load('fetch_all_projects', 'work/magix-all-projects/candidate/magix_projects.py')
        self.assertEqual(other_launcher.BASE_SHA, launcher.BASE_SHA)
        preset_wrapper = (ROOT / 'deployment/Import-MAGIX-Presets.ps1').read_text()
        self.assertIn(digest(ROOT / 'deployment/import_magix_presets.py'), preset_wrapper)
        for engine_pin in (base.ENGINE_SHA, base.LEGACY_ENGINE_SHA):
            self.assertIn(engine_pin, preset_wrapper)
        for publisher in ('Publish-Interlinked-Desktop.ps1', 'Publish-Interlinked-Cooler.ps1'):
            script = (ROOT / 'deployment' / publisher).read_text()
            for pin in (base.SEAL_SHA, launcher.BASE_SHA, gui.MAGIX_SHA):
                self.assertIn(pin, script)

    def test_gui_accepts_only_launchers_from_the_matched_client_generation(self):
        gui = load('fetch_gui_generations', 'app/interlinked_gui.py')
        legacy_seal, legacy_launcher, legacy_base = gui.LEGACY_CLIENT_PINS
        current = (gui.MAGIX_SHA, gui.PREVIOUS_FETCH_LAUNCHER_SHA)
        legacy = (legacy_launcher, gui.LEGACY_CONTEXT_LAUNCHER_SHA)
        for seal, accepted, refused, base in ((gui.CLIENT_SEAL_SHA, current, legacy, gui.BASE_SHA),
                                              (legacy_seal, legacy, current, legacy_base)):
            for launcher in accepted:
                self.assertEqual(gui.reviewed_base_sha(seal, launcher), base)
            for launcher in (*refused, '0' * 64):
                with self.assertRaisesRegex(ValueError, 'Reviewed dependency differs'):
                    gui.reviewed_base_sha(seal, launcher)
        with self.assertRaisesRegex(ValueError, 'Reviewed client seal differs'):
            gui.reviewed_base_sha('0' * 64, current[0])

    def test_current_and_preserved_engines_load_and_mixed_pairs_fail(self):
        base = load('fetch_compat_base', 'work/magix-workspace-launcher/magix_workspace.py')
        verifier = load('fetch_compat_new_pc', 'work/new-pc-workflow/verify_new_pc_workflow.py')
        importer = load('fetch_compat_presets', 'deployment/import_magix_presets.py')
        current_engine = CLIENT / 'project_library.py'
        generations = ((current_engine, CLIENT / 'HELPER-CHECKSUMS.json'),
                       (ROOT / 'provenance' / LEGACY_ENGINE, ROOT / 'provenance' / LEGACY_SEAL))
        with tempfile.TemporaryDirectory() as tmp:
            kit = Path(tmp)
            engine = kit / current_engine.name
            for source, seal in generations:
                with self.subTest(generation=digest(source)):
                    engine.write_bytes(source.read_bytes())
                    sealed = json.loads(seal.read_bytes())
                    self.assertEqual(base.load_engine(engine, sealed['engineSha256']).reviewed_engine_sha256, digest(source))
                    self.assertIsNotNone(importer.load_engine(engine))
                    other = next(other for other in generations if other[0] != source)
                    (kit / 'HELPER-CHECKSUMS.json').write_bytes(other[1].read_bytes())
                    with self.assertRaisesRegex(RuntimeError, 'engine hash differs'):
                        base.verify_sealed_client(kit)
                    with self.assertRaisesRegex(RuntimeError, 'engine differs'):
                        verifier.verified_client(kit)
            engine.write_bytes(b'# not a reviewed client')
            with self.assertRaisesRegex(RuntimeError, 'engine hash differs'):
                base.load_engine(engine)
            with self.assertRaisesRegex(RuntimeError, 'dependency hash mismatch'):
                importer.load_engine(engine)

    def test_buddy_holds_the_files_of_the_matched_seal(self):
        buddy = load('fetch_compat_buddy', 'app/interlinked_buddy.py')
        with tempfile.TemporaryDirectory() as tmp:
            kit = Path(tmp)
            file = kit / 'project_library.py'
            file.write_bytes(b'fixture')
            seal = kit / 'HELPER-CHECKSUMS.json'
            rows = [{'path': file.name, 'bytes': file.stat().st_size, 'sha256': digest(file)}]
            seal.write_text(json.dumps({'format': 'project-library-client-checksums-v1', 'files': rows}), encoding='utf-8')
            expected = digest(seal)
            for current, legacy in ((expected, '0' * 64), ('0' * 64, expected)):
                with buddy._sealed_reads(kit, current, 1, legacy):
                    self.assertEqual(file.read_bytes(), b'fixture')
            file.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'Sealed client file differs'):
                with buddy._sealed_reads(kit, expected, 1):
                    self.fail('An altered client was accepted')
