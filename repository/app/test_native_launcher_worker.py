"""Isolated real-process tests; no native model or workstation access."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

import native_launcher_worker as worker


class NativeLauncherWorkerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="interlinked-worker-test-")
        self.root = Path(self.temporary.name).resolve()
        self.script = self.root / "fixture.py"
        self.spec_path = self.root / "spec.json"
        self.status_path = self.root / "status.json"
        self.stop_path = self.root / "stop.json"
        self.process = None

    def tearDown(self):
        if self.process is not None and self.process.poll() is None:
            # Only a test-created synthetic fixture is cleaned up on test failure.
            self.process.terminate()
            self.process.wait(timeout=5)
        if self.process is not None:
            self.process.communicate(timeout=5)
        self.temporary.cleanup()

    def prepare(self, source, **changes):
        self.script.write_text(source, encoding="utf-8")
        self.spec = {"format": worker.FORMAT, "sessionId": "fixture-session", "role": "server",
                     "script": str(self.script), "args": [], "cwd": str(self.root),
                     "pins": [{"path": str(self.script), "sha256": worker.digest(self.script)}],
                     "statusPath": str(self.status_path), "stopPath": str(self.stop_path),
                     "stopToken": "fixture-stop-token-never-a-credential"}
        self.spec.update(changes)
        self.write_spec()

    def write_spec(self):
        raw = json.dumps(self.spec).encode("utf-8")
        self.spec_path.write_bytes(raw)
        self.spec_sha = hashlib.sha256(raw).hexdigest()

    def start(self, *, isolated=False, **kwargs):
        flags = ["-I", "-B"] if isolated else ["-B"]
        self.process = subprocess.Popen(
            [sys.executable, *flags, str(Path(worker.__file__).resolve()), "--spec", str(self.spec_path),
             "--sha256", self.spec_sha], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs)
        return self.process

    def wait_for(self, predicate, timeout=8):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if predicate():
                return
            time.sleep(0.025)
        self.fail("Synthetic worker did not reach the expected bounded state")

    def read_status(self):
        return json.loads(self.status_path.read_text(encoding="utf-8"))

    def request_stop(self, token=None, **changes):
        body = {"sessionId": self.spec["sessionId"], "role": self.spec["role"],
                "token": token or self.spec["stopToken"]}
        body.update(changes)
        temporary = self.root / "stop-request.tmp"
        temporary.write_text(json.dumps(body), encoding="utf-8")
        os.replace(temporary, self.stop_path)

    def long_fixture(self):
        return ("from pathlib import Path\nimport time\n"
                "Path('entered').write_text('ready')\ntry:\n"
                "    while True:\n        time.sleep(0.02)\n"
                "finally:\n    Path('cleaned').write_text('finally ran')\n")

    def test_exact_stop_runs_upstream_finally(self):
        self.prepare(self.long_fixture())
        process = self.start()
        self.wait_for(lambda: (self.root / "entered").exists())
        self.request_stop()
        self.assertEqual(process.wait(timeout=8), 130)
        self.assertEqual((self.root / "cleaned").read_text(), "finally ran")
        status = self.read_status()
        self.assertEqual(status["state"], "exited")
        self.assertEqual(status["exitCode"], 130)
        self.assertEqual(status["pid"], process.pid)

    def test_wrong_token_and_wrong_role_do_not_stop(self):
        self.prepare(self.long_fixture())
        process = self.start()
        self.wait_for(lambda: (self.root / "entered").exists())
        self.request_stop(token="wrong")
        time.sleep(0.2)
        self.assertIsNone(process.poll())
        self.request_stop(role="client")
        time.sleep(0.2)
        self.assertIsNone(process.poll())
        self.request_stop()
        self.assertEqual(process.wait(timeout=8), 130)

    def test_malformed_stop_is_ignored(self):
        self.prepare(self.long_fixture())
        process = self.start()
        self.wait_for(lambda: (self.root / "entered").exists())
        self.stop_path.write_text("{broken", encoding="utf-8")
        time.sleep(0.2)
        self.assertIsNone(process.poll())
        self.request_stop()
        self.assertEqual(process.wait(timeout=8), 130)

    def test_altered_script_is_blocked_before_side_effect(self):
        self.prepare("from pathlib import Path\nPath('effect').write_text('unsafe')\n")
        self.script.write_text(self.script.read_text() + "# modified\n", encoding="utf-8")
        process = self.start()
        self.assertEqual(process.wait(timeout=8), 2)
        self.assertFalse((self.root / "effect").exists())
        self.assertEqual(self.read_status()["state"], "blocked")

    def test_extra_dependency_pin_is_verified(self):
        self.prepare("from pathlib import Path\nPath('effect').write_text('unsafe')\n")
        dependency = self.root / "dependency.py"
        dependency.write_text("VALUE = 1\n")
        self.spec["pins"].append({"path": str(dependency), "sha256": worker.digest(dependency)})
        self.write_spec()
        dependency.write_text("VALUE = 2\n")
        process = self.start()
        self.assertEqual(process.wait(timeout=8), 2)
        self.assertFalse((self.root / "effect").exists())

    def test_exit_code_argv_cwd_and_import_path_are_preserved(self):
        (self.root / "nearby.py").write_text("VALUE = 'sibling import'\n")
        self.prepare("import json, os, sys\nfrom pathlib import Path\nimport nearby\n"
                     "Path('observed.json').write_text(json.dumps([sys.argv, os.getcwd(), nearby.VALUE]))\n"
                     "raise SystemExit(7)\n", args=["literal space", "$(no-shell)"])
        self.spec["pins"].append({"path": str(self.root / "nearby.py"),
                                  "sha256": worker.digest(self.root / "nearby.py")})
        self.write_spec()
        process = self.start()
        self.assertEqual(process.wait(timeout=8), 7)
        values = json.loads((self.root / "observed.json").read_text())
        self.assertEqual(values, [[str(self.script), "literal space", "$(no-shell)"], str(self.root), "sibling import"])
        self.assertEqual(self.read_status()["exitCode"], 7)
        self.assertFalse((self.root / "__pycache__").exists())

    def test_upstream_can_handle_interrupt_and_exit_normally(self):
        self.prepare("from pathlib import Path\nimport time\nPath('entered').touch()\n"
                     "try:\n    while True:\n        time.sleep(0.02)\n"
                     "except KeyboardInterrupt:\n    pass\nfinally:\n    Path('cleaned').touch()\n")
        process = self.start()
        self.wait_for(lambda: (self.root / "entered").exists())
        self.request_stop()
        self.assertEqual(process.wait(timeout=8), 0)
        self.assertTrue((self.root / "cleaned").is_file())

    def test_isolated_worker_preserves_first_runtime_library_path(self):
        expected = json.loads(subprocess.check_output(
            [sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.path))"],
            text=True, timeout=8))
        self.prepare("from pathlib import Path\nimport json,sys,urllib.request\n"
                     "Path('paths.json').write_text(json.dumps(sys.path))\n")
        process = self.start(isolated=True)
        self.assertEqual(process.wait(timeout=8), 0)
        actual = json.loads((self.root / "paths.json").read_text())
        self.assertEqual(actual, [str(self.root), *expected])
        self.assertEqual(actual[1], expected[0], "An isolated interpreter's first library path must be retained")

    def test_spec_mismatch_and_unknown_fields_are_blocked(self):
        self.prepare("raise AssertionError('must not run')\n")
        with self.assertRaises(worker.WorkerBlocked):
            worker.read_spec(str(self.spec_path), "0" * 64)
        self.spec["credential"] = "must-never-be-a-spec-field"
        self.write_spec()
        process = self.start()
        self.assertEqual(process.wait(timeout=8), 2)
        self.assertFalse(self.status_path.exists())

    def test_existing_status_is_not_replaced(self):
        self.prepare("raise AssertionError('must not run')\n")
        self.status_path.write_text("prior evidence\n")
        process = self.start()
        self.assertEqual(process.wait(timeout=8), 2)
        self.assertEqual(self.status_path.read_text(), "prior evidence\n")

    def test_external_status_path_and_missing_script_pin_are_rejected(self):
        self.prepare("pass\n")
        self.spec["statusPath"] = str(self.root.parent / "wrong-status.json")
        self.write_spec()
        with self.assertRaises(worker.WorkerBlocked):
            worker.read_spec(str(self.spec_path), self.spec_sha)
        self.spec["statusPath"] = str(self.status_path)
        self.spec["pins"] = []
        self.write_spec()
        with self.assertRaises(worker.WorkerBlocked):
            worker.read_spec(str(self.spec_path), self.spec_sha)

    def test_symlink_input_and_stop_request_are_not_followed(self):
        self.prepare(self.long_fixture())
        link = self.root / "redirect.py"
        try:
            link.symlink_to(self.script)
        except (NotImplementedError, OSError):
            self.skipTest("This test host cannot create an isolated symbolic link")
        with self.assertRaises(worker.WorkerBlocked):
            worker.ordinary_path(str(link), kind="file")
        process = self.start()
        self.wait_for(lambda: (self.root / "entered").exists())
        foreign = self.root / "foreign-stop.json"
        foreign.write_text(json.dumps({"sessionId": self.spec["sessionId"], "role": self.spec["role"],
                                       "token": self.spec["stopToken"]}))
        self.stop_path.symlink_to(foreign)
        time.sleep(0.2)
        self.assertIsNone(process.poll())
        self.stop_path.unlink()
        self.request_stop()
        self.assertEqual(process.wait(timeout=8), 130)

    def test_exception_and_child_environment_are_not_logged(self):
        secret = "synthetic-fixture-secret-only"
        self.prepare("import os\nraise RuntimeError(os.environ['FIXTURE_SECRET'])\n")
        process = self.start(env={**os.environ, "FIXTURE_SECRET": secret})
        stdout, stderr = process.communicate(timeout=8)
        self.assertEqual(process.returncode, 1)
        self.assertNotIn(secret.encode(), stdout + stderr + self.status_path.read_bytes())


if __name__ == "__main__":
    unittest.main()
