"""Run one pinned native-launcher script without taking over its cleanup policy.

The parent owns the private spec and chooses the subprocess environment. Secrets
are never fields in this contract. A matching stop request raises KeyboardInterrupt
on this process's main thread; the upstream script retains its normal finally
cleanup. This helper never kills a process or signals an unrelated console.
"""
from __future__ import annotations

import _thread
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import stat
import sys
import threading
import uuid


FORMAT = "interlinked-native-worker-v1"
ROLES = frozenset(("verify", "server", "protocol", "monitor", "client"))
FIELDS = frozenset(("format", "sessionId", "role", "script", "args", "cwd",
                    "pins", "statusPath", "stopPath", "stopToken"))
MAX_SPEC_BYTES = 1024 * 1024
MAX_STOP_BYTES = 4096
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
SESSION = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")


class WorkerBlocked(RuntimeError):
    """A deliberately detail-free validation failure."""


def need(condition):
    if not condition:
        raise WorkerBlocked("Native launch validation failed.")


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def ordinary_path(value, *, kind=None, absent=False):
    """Require an absolute path with ordinary existing ancestors, without resolve."""
    need(isinstance(value, str) and value and "\x00" not in value)
    path = Path(value)
    need(path.is_absolute() and ".." not in path.parts)
    for member in reversed((path, *path.parents)):
        try:
            info = member.lstat()
        except FileNotFoundError:
            need(member == path and absent)
            continue
        need(not stat.S_ISLNK(info.st_mode))
        need(not getattr(info, "st_file_attributes", 0) & 0x400)
        if member != path:
            need(stat.S_ISDIR(info.st_mode))
        elif absent:
            raise WorkerBlocked("Native launch validation failed.")
        elif kind == "file":
            need(stat.S_ISREG(info.st_mode))
        elif kind == "directory":
            need(stat.S_ISDIR(info.st_mode))
    return path


def bounded_read(path, limit):
    ordinary_path(str(path), kind="file")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    need(len(raw) <= limit)
    return raw


def digest(path):
    ordinary_path(str(path), kind="file")
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def read_spec(path_value, expected_sha256):
    need(isinstance(expected_sha256, str) and SHA256.fullmatch(expected_sha256))
    path = ordinary_path(path_value, kind="file")
    raw = bounded_read(path, MAX_SPEC_BYTES)
    need(hashlib.sha256(raw).hexdigest() == expected_sha256)
    value = json.loads(raw.decode("utf-8"))
    need(type(value) is dict and set(value) == FIELDS)
    need(value["format"] == FORMAT)
    need(isinstance(value["sessionId"], str) and SESSION.fullmatch(value["sessionId"]))
    need(value["role"] in ROLES)
    need(isinstance(value["stopToken"], str) and 1 <= len(value["stopToken"]) <= 256)
    need(not any(ord(c) < 32 for c in value["stopToken"]))
    script = ordinary_path(value["script"], kind="file")
    need(script.suffix.lower() == ".py")
    ordinary_path(value["cwd"], kind="directory")
    need(type(value["args"]) is list and len(value["args"]) <= 256)
    need(all(isinstance(arg, str) and len(arg) <= 32768 and "\x00" not in arg
             for arg in value["args"]))
    need(type(value["pins"]) is list and 1 <= len(value["pins"]) <= 4096)
    paths = set()
    for pin in value["pins"]:
        need(type(pin) is dict and set(pin) == {"path", "sha256"})
        pinned = ordinary_path(pin["path"], kind="file")
        need(isinstance(pin["sha256"], str) and SHA256.fullmatch(pin["sha256"]))
        key = os.path.normcase(str(pinned))
        need(key not in paths)
        paths.add(key)
    need(os.path.normcase(str(script)) in paths)
    status = ordinary_path(value["statusPath"], absent=True)
    stop = ordinary_path(value["stopPath"], absent=True)
    # The parent allocates this private directory. No arbitrary write destination
    # is accepted through the spec, including any of the executable inputs.
    need(status.parent == path.parent and stop.parent == path.parent)
    need(len({os.path.normcase(str(p)) for p in (path, status, stop)}) == 3)
    need(os.path.normcase(str(status)) not in paths and os.path.normcase(str(stop)) not in paths)
    return value


class Status:
    """Create one status file, then replace only the bytes this worker wrote."""

    def __init__(self, spec):
        self.path = Path(spec["statusPath"])
        self.session_id = spec["sessionId"]
        self.role = spec["role"]
        self.started = utc_now()
        self.previous = None
        self.identity = None

    def write(self, state, exit_code, message):
        need(state in ("running", "exited", "blocked"))
        body = {"sessionId": self.session_id, "role": self.role, "pid": os.getpid(),
                "state": state, "exitCode": exit_code, "message": message,
                "startedUtc": self.started,
                "finishedUtc": None if state == "running" else utc_now()}
        raw = (json.dumps(body, sort_keys=True) + "\n").encode("utf-8")
        ordinary_path(str(self.path.parent), kind="directory")
        if self.previous is None:
            ordinary_path(str(self.path), absent=True)
        else:
            ordinary_path(str(self.path), kind="file")
            info = self.path.stat()
            need((info.st_dev, info.st_ino) == self.identity)
            need(bounded_read(self.path, MAX_STOP_BYTES) == self.previous)
        temporary = self.path.with_name(self.path.name + "." + uuid.uuid4().hex + ".tmp")
        try:
            fd = os.open(str(temporary), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            if self.previous is None:
                # An exclusive hard-link creation publishes a complete first JSON
                # document and cannot overwrite a status created by another worker.
                os.link(str(temporary), str(self.path))
            else:
                os.replace(str(temporary), str(self.path))
            info = self.path.stat()
            self.identity = (info.st_dev, info.st_ino)
            self.previous = raw
        finally:
            if temporary.exists():
                temporary.unlink()


def stop_requested(spec):
    try:
        path = ordinary_path(spec["stopPath"], kind="file")
        request = json.loads(bounded_read(path, MAX_STOP_BYTES).decode("utf-8"))
        return (type(request) is dict and set(request) == {"sessionId", "role", "token"}
                and request["sessionId"] == spec["sessionId"]
                and request["role"] == spec["role"]
                and request["token"] == spec["stopToken"])
    except (WorkerBlocked, OSError, ValueError, TypeError, UnicodeError):
        return False


def watch_stop(spec, finished):
    while not finished.wait(0.05):
        if stop_requested(spec):
            # One interrupt only. A slow native call may defer delivery; the
            # parent must retain ownership instead of force-killing this process.
            _thread.interrupt_main()
            return


def execute(spec):
    status = Status(spec)
    try:
        for pin in spec["pins"]:
            need(digest(Path(pin["path"])) == pin["sha256"])
    except (WorkerBlocked, OSError, ValueError, TypeError):
        status.write("blocked", 2, "Pinned launch inputs could not be verified.")
        return 2
    status.write("running", None, "Running the selected launcher.")
    finished = threading.Event()
    watcher = threading.Thread(target=watch_stop, args=(spec, finished), daemon=True)
    previous_argv = sys.argv
    previous_path = sys.path[:]
    previous_cwd = Path.cwd()
    previous_cache = sys.pycache_prefix
    previous_bytecode = sys.dont_write_bytecode
    code = 1
    message = "The selected launcher failed. Inspect its private console."
    try:
        os.chdir(spec["cwd"])
        sys.argv = [spec["script"], *spec["args"]]
        # Isolated Python (-I, or a portable interpreter's ._pth policy) omits
        # this helper's directory. Its first entry may be the stdlib ZIP and
        # must not be dropped. Remove only this helper's actual path entry.
        inherited_path = previous_path
        helper_directory = os.path.normcase(str(Path(__file__).resolve().parent))
        if inherited_path and os.path.normcase(os.path.abspath(inherited_path[0])) == helper_directory:
            inherited_path = inherited_path[1:]
        sys.path[:] = [str(Path(spec["script"]).parent), *inherited_path]
        # Prevent unpinned stale bytecode from replacing source checked above,
        # without writing cache files into any sealed launcher or project folder.
        sys.pycache_prefix = str(Path(spec["statusPath"]).parent / ("pycache-" + uuid.uuid4().hex))
        sys.dont_write_bytecode = True
        watcher.start()
        runpy.run_path(spec["script"], run_name="__main__")
        code = 0
        message = "The selected launcher exited normally."
    except SystemExit as exc:
        code = exc.code if type(exc.code) is int else (0 if exc.code is None else 1)
        message = "The selected launcher exited normally." if code == 0 else "The selected launcher returned a nonzero exit code."
    except KeyboardInterrupt:
        code = 130
        message = "The selected launcher received a normal interrupt."
    except BaseException:
        # Do not persist arbitrary exception messages, which could include a
        # credential, a private path, or captured request contents.
        code = 1
    finally:
        finished.set()
        if watcher.ident is not None:
            watcher.join(timeout=1)
        sys.argv = previous_argv
        sys.path[:] = previous_path
        sys.pycache_prefix = previous_cache
        sys.dont_write_bytecode = previous_bytecode
        os.chdir(previous_cwd)
        status.write("exited", code, message)
    return code


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise WorkerBlocked("Native launch arguments are invalid.")


def main(argv=None):
    parser = Parser(description="Run one private, pinned native-launcher specification.")
    parser.add_argument("--spec", required=True)
    parser.add_argument("--sha256", required=True)
    try:
        args = parser.parse_args(argv)
        return execute(read_spec(args.spec, args.sha256))
    except (WorkerBlocked, OSError, ValueError, TypeError, KeyError, UnicodeError):
        print("Native launch blocked: private specification or state validation failed.", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
