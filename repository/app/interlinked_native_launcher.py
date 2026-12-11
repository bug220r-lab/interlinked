"""Registered native sessions for INTERLINKED; never an arbitrary-command API.

The installed, reviewed Qwen launcher remains responsible for model/resource
admission, runtime integrity, protocol checks and Codex approvals. Profiles are
registered locally, never supplied by the browser. No model is loaded on read.
"""
from __future__ import annotations

import argparse
import base64
import copy
import ctypes
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit
import uuid

import interlinked_gui as g

PROFILE_FORMAT = 'interlinked-native-profile-v1'
SESSION_FORMAT = 'interlinked-native-session-v1'
TERMINAL = {'COMPLETED', 'FAILED', 'BLOCKED', 'CANCELLED'}
PHASES = TERMINAL | {'VERIFYING', 'STARTING', 'WAITING_READY', 'PROTOCOL', 'MONITOR',
                     'CLIENT', 'RUNNING', 'STOPPING', 'RECOVERY_REQUIRED'}
WORKSPACES = {'all-read', 'development', 'blender', 'mapping', 'documentation', 'all'}
GITHUB_WORKSPACES = {'all-read', 'development', 'documentation', 'all'}
SECRET_NAME = 'GITHUB_PAT_TOKEN'
STEPS = [('verify', 'Verify registered launchers'), ('server', 'Start admitted server'),
         ('ready', 'Wait for verified readiness'), ('protocol', 'Check native protocol'),
         ('monitor', 'Open live monitor'), ('client', 'Open local Codex client')]


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha(path):
    value = hashlib.sha256()
    with open(g.ordinary(Path(path)), 'rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def text(value, length=160):
    g.need(isinstance(value, str) and 0 < len(value) <= length and
           all(ord(c) >= 32 and ord(c) != 127 for c in value), 'Invalid profile text.')
    return value


def ident(value):
    g.need(isinstance(value, str) and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,63}', value),
           'Choose a registered profile or workspace.')
    return value


def local_path(value, *, missing=False):
    text(value, 4096)
    g.need(not value.startswith(('\\\\', '//')), 'Native launch paths must be local.')
    return g.ordinary(Path(value), allow_missing=missing)


def validate_profile(value, *, check_files=False):
    """Validate a server-only profile. Hashes are rechecked at each execution."""
    keys = {'format', 'id', 'label', 'description', 'kind', 'qualification', 'python',
            'endpoint', 'registryPath', 'packageId', 'candidateReceiptSha256',
            'pins', 'commands', 'workspaces', 'timeouts'}
    g.need(isinstance(value, dict) and set(value) == keys and
           value['format'] == PROFILE_FORMAT, 'Native profile schema differs.')
    ident(value['id']); text(value['label']); text(value['description'], 400)
    g.need(value['kind'] in ('v5', 'violet'), 'Unknown native model kind.')
    g.need(value['qualification'] in ('exploratory', 'qualified-candidate'),
           'A source profile cannot authorize production promotion.')
    python = local_path(value['python'], missing=not check_files)
    if check_files:
        g.need(python.is_file(), 'Registered Python interpreter is unavailable.')
    endpoint = urlsplit(value['endpoint'])
    g.need(endpoint.scheme == 'http' and endpoint.hostname == '127.0.0.1' and
           endpoint.port is not None and 1 <= endpoint.port <= 65535 and
           not endpoint.username and not endpoint.password and
           endpoint.path in ('', '/') and not endpoint.query and not endpoint.fragment,
           'Use the reviewed numeric loopback endpoint.')
    local_path(value['registryPath'], missing=True)
    text(value['packageId'])
    g.need(re.fullmatch(r'[a-f0-9]{64}', value['candidateReceiptSha256']) is not None,
           'A candidate build receipt digest is required.')
    pins = value['pins']
    g.need(isinstance(pins, list) and 2 <= len(pins) <= 512, 'Profile pins are incomplete.')
    paths = set()
    for pin in pins:
        g.need(isinstance(pin, dict) and set(pin) == {'path', 'sha256'} and
               isinstance(pin['sha256'], str) and re.fullmatch(r'[a-f0-9]{64}', pin['sha256']),
               'Invalid source pin.')
        path = local_path(pin['path'], missing=not check_files)
        key = os.path.normcase(str(path))
        g.need(key not in paths, 'Duplicate source pin.'); paths.add(key)
        if check_files:
            g.need(path.is_file() and sha(path) == pin['sha256'],
                   'Registered source changed. Review and register a new profile.')
    g.need(os.path.normcase(str(python)) in paths, 'The interpreter must be pinned.')
    commands = value['commands']
    g.need(isinstance(commands, dict) and {'verify', 'server', 'protocol', 'client'} <= set(commands)
           and set(commands) <= {'verify', 'server', 'protocol', 'client', 'monitor'},
           'Register the existing verify, serve, protocol and client commands.')
    for name, command in commands.items():
        g.need(isinstance(command, dict) and set(command) == {'script', 'args', 'cwd'},
               'Invalid registered launcher command.')
        script = local_path(command['script'], missing=not check_files)
        cwd = local_path(command['cwd'], missing=not check_files)
        g.need(script.suffix.lower() == '.py' and os.path.normcase(str(script)) in paths,
               'Every Python entrypoint must have a source pin.')
        g.need(isinstance(command['args'], list) and len(command['args']) <= 100 and
               all(isinstance(a, str) and len(a) <= 4096 and '\0' not in a for a in command['args']),
               'Invalid registered argument list.')
        if check_files:
            g.need(script.is_file() and cwd.is_dir(), 'Registered command paths are unavailable.')
        allowed = {'{project}', '{workspace}'} if name == 'client' else set()
        for arg in command['args']:
            g.need(('{' not in arg and '}' not in arg) or arg in allowed,
                   'Only exact project/workspace client placeholders are supported.')
    client_args = commands['client']['args']
    g.need(client_args.count('{project}') == 1 and client_args.count('{workspace}') == 1 and
           '--project' in client_args and '--workspace' in client_args,
           'The client must select a project and explicit MCP workspace.')
    g.need(client_args.index('{project}') == client_args.index('--project') + 1 and
           client_args.index('{workspace}') == client_args.index('--workspace') + 1,
           'Client workspace placeholders must be bound to their options.')
    rows = value['workspaces']
    g.need(isinstance(rows, list) and 1 <= len(rows) <= 32, 'Register at least one workspace.')
    seen = set()
    for row in rows:
        g.need(isinstance(row, dict) and set(row) == {'id', 'label', 'project', 'workspace'},
               'Invalid workspace registration.')
        ident(row['id']); text(row['label'])
        g.need(row['id'] not in seen and row['workspace'] in WORKSPACES, 'Unknown or duplicate workspace.')
        seen.add(row['id']); project = local_path(row['project'], missing=not check_files)
        if check_files:
            g.need(project.is_dir(), 'The selected project directory is unavailable.')
    limits = value['timeouts']
    g.need(isinstance(limits, dict) and set(limits) == {'verify', 'ready', 'protocol', 'stop'},
           'Explicit bounded launch timeouts are required.')
    for name, limit in limits.items():
        g.need(type(limit) is int and 1 <= limit <= (3600 if name != 'stop' else 120),
               'Invalid launch timeout.')
    return copy.deepcopy(value)


def endpoint_free(endpoint):
    parsed = urlsplit(endpoint)
    try:
        with socket.create_connection((parsed.hostname, parsed.port), timeout=.3):
            return False
    except ConnectionRefusedError:
        return True
    except OSError as exc:
        # A timeout or failed probe cannot establish an available endpoint.
        if getattr(exc, 'winerror', None) == 10061:
            return True
        raise ValueError('The native endpoint could not be checked.') from None


def process_exists(pid):
    g.need(type(pid) is int and pid > 0, 'Invalid retained process identity.')
    if os.name == 'nt':
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        kernel.OpenProcess.restype = ctypes.c_void_p
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            if ctypes.get_last_error() == 87:
                return False
            raise ValueError('Retained process identity is unavailable.')
        try:
            code = ctypes.c_uint32()
            kernel.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
            g.need(kernel.GetExitCodeProcess(handle, ctypes.byref(code)), 'Process state unavailable.')
            return code.value == 259
        finally:
            kernel.CloseHandle.argtypes = [ctypes.c_void_p]; kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


class Credentials:
    """Presence-only UI; PATs enter only the selected client environment."""
    def __init__(self, root, *, protector=None, environment=None, user_reader=None):
        self.path = root / 'github-credential.json'
        self.protector = protector
        self.environment = os.environ if environment is None else environment
        self.user_reader = user_reader or self._windows_user
        self.secret = None
        self.lock = threading.RLock()

    @staticmethod
    def _windows_user():
        if os.name != 'nt':
            return None
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as key:
                value, kind = winreg.QueryValueEx(key, SECRET_NAME)
                return value if kind == winreg.REG_SZ else None
        except FileNotFoundError:
            return None

    def _protect(self, data, decrypt=False):
        protector = self.protector or g.load_companion('interlinked_ai_node').protect
        return protector(data, decrypt=decrypt)

    def resolve(self):
        with self.lock:
            for getter, source in ((lambda: self.secret, 'process'),
                                   (lambda: self.environment.get(SECRET_NAME), 'process'),
                                   (self.user_reader, 'windows-user')):
                value = getter()
                if value:
                    self.validate(value)
                    return value, source
            if self.path.exists():
                row = g.read_json(self.path, 16384)
                g.need(set(row) == {'format', 'protected'} and row['format'] == 'interlinked-native-github-v1',
                       'The saved launcher credential needs local review.')
                value = self._protect(base64.b64decode(row['protected'], validate=True), decrypt=True).decode('utf-8')
                self.validate(value)
                return value, 'protected-store'
            return None, None

    @staticmethod
    def validate(value):
        g.need(isinstance(value, str) and 1 <= len(value) <= 4096 and
               all(32 < ord(c) < 127 for c in value), 'Enter the existing GitHub token without whitespace.')

    def view(self):
        try:
            value, source = self.resolve()
            return dict(name=SECRET_NAME, available=bool(value), source=source)
        except Exception:
            return dict(name=SECRET_NAME, available=False, source=None,
                        error='The saved credential could not be opened. Enter it again locally.')

    def set(self, value, remember):
        self.validate(value)
        g.need(type(remember) is bool, 'Choose whether to remember this credential.')
        with self.lock:
            if remember:
                try:
                    encrypted = self._protect(value.encode('utf-8'))
                    g.write_json(self.path, dict(format='interlinked-native-github-v1',
                                                protected=base64.b64encode(encrypted).decode('ascii')))
                except Exception:
                    raise ValueError('Windows credential protection failed; the token was not saved.') from None
            self.secret = value


class OwnedWorker:
    def __init__(self, process, directory, session_id, role, token):
        self.process, self.directory = process, directory
        self.session_id, self.role, self.token = session_id, role, token

    @property
    def pid(self):
        return self.process.pid

    def poll(self):
        return self.process.poll()

    def stop(self):
        if self.poll() is None:
            g.write_json(self.directory / 'stop.json',
                         dict(sessionId=self.session_id, role=self.role, token=self.token))

    def confirmed_exit(self):
        code = self.poll()
        if code is None:
            return False
        try:
            row = g.read_json(self.directory / 'status.json', 8192)
            return (row.get('sessionId') == self.session_id and row.get('role') == self.role and
                    row.get('pid') == self.pid and row.get('state') in ('exited', 'blocked') and
                    row.get('exitCode') == code)
        except (OSError, ValueError):
            return False


class WorkerRunner:
    def __init__(self):
        self.worker = Path(__file__).resolve().with_name('native_launcher_worker.py')
        self.worker_sha256 = sha(self.worker)

    def start(self, profile, workspace, role, directory, session_id, secret=None):
        command = profile['commands'][role]
        worker = self.worker
        g.need(sha(worker) == self.worker_sha256, 'The installed process helper changed; restart from verified source.')
        args = [workspace['project'] if a == '{project}' else workspace['workspace']
                if a == '{workspace}' else a for a in command['args']]
        directory.mkdir()
        token = secrets.token_hex(32)
        spec = dict(format='interlinked-native-worker-v1', sessionId=session_id, role=role,
                    script=command['script'], args=args, cwd=command['cwd'], pins=profile['pins'],
                    statusPath=str(directory / 'status.json'), stopPath=str(directory / 'stop.json'),
                    stopToken=token)
        path = directory / 'spec.json'; g.write_json(path, spec)
        env = dict(os.environ)
        env.pop(SECRET_NAME, None)
        if role == 'client' and secret:
            env[SECRET_NAME] = secret
        interactive = role in ('server', 'client', 'monitor')
        flags = getattr(subprocess, 'CREATE_NEW_CONSOLE', 0) if interactive else getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        process = subprocess.Popen([profile['python'], '-I', '-B', str(worker), '--spec', str(path), '--sha256', sha(path)],
                                   cwd=str(directory), env=env, shell=False,
                                   stdin=None if interactive else subprocess.DEVNULL,
                                   stdout=None if interactive else subprocess.DEVNULL,
                                   stderr=None if interactive else subprocess.DEVNULL,
                                   creationflags=flags if os.name == 'nt' else 0)
        return OwnedWorker(process, directory, session_id, role, token)


class ServiceLease:
    """One registry writer/session controller per owned private state directory."""
    def __init__(self, path):
        g.ordinary(path, allow_missing=True)
        fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        self.stream = os.fdopen(fd, 'r+b')
        try:
            info = os.fstat(fd); current = os.lstat(path)
            g.need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and
                   (info.st_dev, info.st_ino) == (current.st_dev, current.st_ino),
                   'Native session lock is not an ordinary private file.')
            if os.name == 'nt':
                import msvcrt
                if info.st_size == 0:
                    self.stream.write(b'\0'); self.stream.flush()
                self.stream.seek(0); msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except Exception:
            self.stream.close()
            raise ValueError('Another INTERLINKED native controller owns this state. Close it normally before registration.') from None

    def close(self):
        self.stream.close()


class NativeLauncherService:
    def __init__(self, runtime, controller=None, ai=None, *, runner=None,
                 free_probe=endpoint_free, pid_probe=process_exists, credentials=None):
        self.runtime, self.controller, self.ai = runtime, controller, ai
        self.local_slot = getattr(runtime, 'native_inference_slot', None)
        self.root = g.ordinary(runtime.state / 'native-launcher', allow_missing=True)
        self.root.mkdir(exist_ok=True)
        self.owner = dict(format='interlinked-native-owner-v1', kit=str(runtime.kit), demo=runtime.demo)
        marker = self.root / 'OWNER.json'
        if marker.exists():
            g.need(g.read_json(marker) == self.owner, 'Native session state belongs to another installation.')
        else:
            g.need(not any(self.root.iterdir()), 'Unowned native session state was preserved.')
            g.write_json(marker, self.owner)
        self.runner = runner or WorkerRunner()
        self.free_probe, self.pid_probe = free_probe, pid_probe
        self.credentials = credentials or Credentials(self.root)
        self.lock = threading.RLock()
        self.cancel = threading.Event()
        self.handles = {}
        self.thread = None
        self.session = None
        self.slot = None
        self.reporting_failed = False
        self.selection = {}
        selection_file = self.root / 'selection.json'
        if selection_file.exists():
            self.selection = g.read_json(selection_file, 4096)
        journal = self.root / 'session.json'
        self.lease = ServiceLease(self.root / '.service.lock')
        try:
            if journal.exists():
                self.session = g.read_json(journal, 128 * 1024)
                row = self.session
                g.need(row.get('format') == SESSION_FORMAT and row.get('phase') in PHASES and
                       type(row.get('cleanupConfirmed')) is bool and
                       isinstance(row.get('id'), str) and re.fullmatch('[a-f0-9]{32}', row['id']) and
                       isinstance(row.get('processes'), dict) and
                       set(row['processes']) <= {'verify', 'server', 'protocol', 'monitor', 'client'} and
                       all(type(pid) is int and pid > 0 for pid in row['processes'].values()) and
                       isinstance(row.get('events'), list) and isinstance(row.get('steps'), list),
                       'Unknown or malformed native session journal.')
                endpoint = urlsplit(row.get('endpoint', ''))
                g.need(endpoint.scheme == 'http' and endpoint.hostname == '127.0.0.1' and
                       endpoint.port and not endpoint.username and not endpoint.password and
                       not endpoint.query and not endpoint.fragment and endpoint.path in ('', '/'),
                       'Retained native endpoint is invalid.')
                if row['cleanupConfirmed'] is not True or row['phase'] not in TERMINAL:
                    row['phase'] = 'RECOVERY_REQUIRED'
                    row['message'] = 'An earlier session was interrupted. Close its own consoles normally, then reconcile the retained session.'
                    self._reserve_local_slot()
                    self._save()
        except Exception:
            self._release_local_slot(); self.lease.close()
            raise

    def profiles(self):
        if self.runtime.demo:
            return []
        path = self.root / 'profiles.json'
        if not path.exists():
            return []
        data = g.read_json(path, 2 * 1024 * 1024)
        g.need(set(data) == {'format', 'profiles'} and data['format'] == 'interlinked-native-profiles-v1'
               and isinstance(data['profiles'], list) and len(data['profiles']) <= 32,
               'Native profile registry needs local review.')
        result = [validate_profile(p) for p in data['profiles']]
        g.need(len({p['id'] for p in result}) == len(result), 'Duplicate native profile registration.')
        return result

    def _selected(self, body, *, check=False):
        g.need(set(body) == {'profileId', 'workspaceId', 'monitor'} and type(body['monitor']) is bool,
               'Select a registered model, workspace and monitor preference.')
        ident(body['profileId']); ident(body['workspaceId'])
        profile = next((p for p in self.profiles() if p['id'] == body['profileId']), None)
        g.need(profile is not None, 'Choose a registered native profile.')
        workspace = next((w for w in profile['workspaces'] if w['id'] == body['workspaceId']), None)
        g.need(workspace is not None, 'Choose a registered workspace for this model.')
        g.need(not body['monitor'] or 'monitor' in profile['commands'], 'This profile has no registered monitor.')
        if check:
            validate_profile(profile, check_files=True)
        return profile, workspace

    def _reserve_local_slot(self):
        slot = self.local_slot
        if slot is None and self.ai is not None and hasattr(self.ai, 'slots'):
            slot = self.ai.slots.setdefault('local', threading.Lock())
        if slot is not None and self.slot is None:
            g.need(slot.acquire(blocking=False), 'INTERLINKED already has a local inference request. Finish it first.')
            self.slot = slot

    def _release_local_slot(self):
        if self.slot is not None:
            self.slot.release(); self.slot = None

    def blocks_quit(self):
        with self.lock:
            return bool(self.session and self.session.get('cleanupConfirmed') is not True) or bool(self.thread and self.thread.is_alive())

    def _save(self):
        g.write_json(self.root / 'session.json', self.session)

    def _phase(self, phase, message, step=None, state='running'):
        with self.lock:
            self.session.update(phase=phase, message=message)
            self.session['events'].append(dict(at=utc(), phase=phase, message=message))
            self.session['events'] = self.session['events'][-64:]
            if step:
                next(s for s in self.session['steps'] if s['id'] == step)['state'] = state
            try:
                self._save()
            except (OSError, ValueError):
                self.reporting_failed = True
                self.cancel.set()
                self.session.update(phase='RECOVERY_REQUIRED',
                                    message='Session receipt writing failed. Owned cleanup is required before further work.')

    def state(self):
        with self.lock:
            profiles = self.profiles()
            visible = [dict(id=p['id'], label=p['label'], description=p['description'], kind=p['kind'],
                            qualification=p['qualification'], monitorAvailable='monitor' in p['commands'],
                            workspaces=[dict(id=w['id'], label=w['label'],
                                             requiresGithub=w['workspace'] in GITHUB_WORKSPACES)
                                        for w in p['workspaces']]) for p in profiles]
            if self.runtime.demo:
                visible = [dict(id=name, label=label, description='Synthetic profile preview; no native runtime connected.',
                                kind=name, qualification='exploratory', monitorAvailable=True,
                                workspaces=[dict(id='development', label='Development project', requiresGithub=True)])
                           for name, label in (('v5', 'Qwen4 V5'), ('violet', 'VIOLET'))]
            session = None
            if self.session:
                session = {k: copy.deepcopy(self.session.get(k)) for k in
                           ('id', 'profileId', 'label', 'phase', 'message', 'startedUtc', 'events', 'steps')}
                client = self.handles.get('client')
                running = bool(client and client.poll() is None)
                session.update(clientRunning=running,
                               canStop=self.session['phase'] not in TERMINAL | {'RECOVERY_REQUIRED', 'STOPPING'} and not running,
                               canDismiss=self.session.get('cleanupConfirmed') is True or self.session['phase'] == 'RECOVERY_REQUIRED')
            return dict(available=True, demo=self.runtime.demo, profiles=visible, selection=dict(self.selection),
                        session=session, credential=self.credentials.view() if not self.runtime.demo else
                        dict(name=SECRET_NAME, available=False, source=None), busy=self.blocks_quit(),
                        error='Synthetic preview. Native execution and credential storage are disabled.' if self.runtime.demo else None)

    def select(self, body):
        with self.lock:
            g.need(not self.blocks_quit(), 'Finish the current native session before changing its selection.')
            self._selected(body)
            self.selection = dict(body); g.write_json(self.root / 'selection.json', self.selection)
            return self.state()

    def start(self, body):
        with self.lock:
            g.need(not self.runtime.demo, 'Synthetic preview cannot start native processes.')
            g.need(set(body) == {'profileId', 'workspaceId', 'monitor', 'requestId'}, 'Unexpected launch fields.')
            g.need(isinstance(body['requestId'], str), 'A launch request identity is required.')
            try:
                request_id = uuid.UUID(body['requestId']).hex
            except (ValueError, AttributeError):
                raise ValueError('A launch request UUID is required.') from None
            if self.session and self.session.get('requestId') == request_id:
                return self.state()
            g.need(self.session is None, 'Finish and dismiss the previous native session before starting another.')
            selection = {k: body[k] for k in ('profileId', 'workspaceId', 'monitor')}
            profile, workspace = self._selected(selection, check=True)
            required_secret = workspace['workspace'] in GITHUB_WORKSPACES
            secret, _ = self.credentials.resolve() if required_secret else (None, None)
            g.need(not required_secret or secret,
                   'Load the existing GitHub credential before launching this workspace.')
            g.need(self.controller is None or not self.controller.busy(),
                   'A managed application operation is active. Finish it before starting a model.')
            g.need(self.free_probe(profile['endpoint']),
                   'A server already owns this endpoint. Keep its work intact and close its own session normally first.')
            registry = Path(profile['registryPath'])
            previous_instance = None
            if registry.exists():
                previous_instance = g.read_json(registry, 512 * 1024).get('instance_id')
                g.need(previous_instance is None or isinstance(previous_instance, str),
                       'The previous native registry needs local review.')
            self._reserve_local_slot()
            try:
                self.selection = selection; g.write_json(self.root / 'selection.json', selection)
                session_id = uuid.uuid4().hex
                self.session = dict(format=SESSION_FORMAT, id=session_id, requestId=request_id,
                                    profileId=profile['id'], label=profile['label'], phase='VERIFYING',
                                    message='Verifying the registered launchers.', startedUtc=utc(),
                                    cleanupConfirmed=False, endpoint=profile['endpoint'],
                                    registryPath=profile['registryPath'], processes={}, nativePid=None,
                                    previousInstanceId=previous_instance,
                                    events=[], steps=[dict(id=i, label=l, state='pending') for i, l in STEPS])
                self.reporting_failed = False
                self.cancel.clear(); self.handles = {}; self._save()
                self.thread = threading.Thread(target=self._run, args=(profile, workspace, secret),
                                               name='INTERLINKED native session', daemon=True)
                self.thread.start()
            except Exception:
                if self.session:
                    self.session.update(phase='BLOCKED', message='Launch preparation failed.', cleanupConfirmed=True)
                    self._save()
                self._release_local_slot()
                raise ValueError('Launch preparation failed; no native workload was authorized.') from None
            return self.state()

    def _spawn(self, profile, workspace, role, secret=None):
        validate_profile(profile, check_files=True)
        if self.cancel.is_set():
            raise InterruptedError()
        parent = self.root / 'runs' / self.session['id']
        g.ordinary(parent, allow_missing=True); parent.mkdir(parents=True, exist_ok=True)
        handle = self.runner.start(profile, workspace, role, parent / role, self.session['id'], secret)
        with self.lock:
            self.handles[role] = handle
            self.session['processes'][role] = handle.pid
            self._save()
        return handle

    def _wait(self, handle, seconds):
        limit = time.monotonic() + seconds
        while handle.poll() is None:
            if self.cancel.is_set():
                raise InterruptedError()
            if time.monotonic() >= limit:
                raise ValueError('A bounded launch stage timed out; its owned cleanup was requested.')
            time.sleep(.1)
        g.need(handle.poll() == 0, 'The registered launcher refused this stage. Inspect its existing native receipt.')

    def _ready(self, profile, handle):
        limit = time.monotonic() + profile['timeouts']['ready']
        path = Path(profile['registryPath'])
        while time.monotonic() < limit:
            if self.cancel.is_set():
                raise InterruptedError()
            g.need(handle.poll() is None, 'The owned server launcher exited before readiness.')
            if path.exists():
                active = g.read_json(path, 512 * 1024)
                if (active.get('status') == 'ready' and active.get('launcher_pid') == handle.pid and
                        active.get('instance_id') != self.session.get('previousInstanceId')):
                    g.need(active.get('package_id') == profile['packageId'] and
                           active.get('candidate_build_receipt_sha256') == profile['candidateReceiptSha256'] and
                           active.get('endpoint', '').rstrip('/') == profile['endpoint'].rstrip('/') and
                           active.get('vision_smoke_passed') is True and
                           type(active.get('server_pid')) is int and active['server_pid'] > 0 and
                           isinstance(active.get('instance_id'), str) and active['instance_id'],
                           'The ready registry does not match this registered candidate.')
                    with self.lock:
                        self.session['nativePid'] = active['server_pid']
                        self.session['instanceId'] = active['instance_id']; self._save()
                    return active
            time.sleep(.2)
        raise ValueError('The owned server did not reach verified readiness in time.')

    @staticmethod
    def protocol_pass(profile, active):
        runtime_receipt = local_path(active['runtime_receipt'])
        registry = Path(profile['registryPath'])
        g.need(runtime_receipt.parent.parent == registry.parent / 'sessions' and
               runtime_receipt.parent.name == active['instance_id'],
               'Protocol evidence is outside the selected runtime instance.')
        path = runtime_receipt.parent / 'protocol-check.json'
        if not path.exists():
            return False
        report = g.read_json(path, 1024 * 1024)
        g.need(report.get('status') == 'passed' and report.get('instance_id') == active['instance_id'] and
               report.get('server_pid') == active['server_pid'] and
               report.get('candidate_receipt_sha256') == profile['candidateReceiptSha256'] and
               report.get('synthetic_only') is True and report.get('real_tool_executed') is False,
               'The existing protocol receipt is not a matching PASS. It was preserved without a retry.')
        return True

    def _run(self, profile, workspace, secret):
        outcome, message = 'COMPLETED', 'The Codex client exited and the owned session stopped normally.'
        try:
            self._phase('VERIFYING', 'Checking sealed launchers before model startup.', 'verify')
            self._wait(self._spawn(profile, workspace, 'verify'), profile['timeouts']['verify'])
            self._phase('STARTING', 'Starting through the registered resource-admission wrapper.', 'verify', 'passed')
            g.need(self.free_probe(profile['endpoint']), 'Another server acquired the endpoint before startup.')
            server = self._spawn(profile, workspace, 'server')
            self._phase('WAITING_READY', 'Waiting for the owned instance and its image checks.', 'server')
            active = self._ready(profile, server)
            self._phase('PROTOCOL', 'Checking direct answers and native tool-call serialization.', 'server', 'passed')
            self._phase('PROTOCOL', 'Native readiness is bound to this launcher instance.', 'ready', 'passed')
            self._phase('PROTOCOL', 'Checking the retained protocol receipt.', 'protocol')
            if not self.protocol_pass(profile, active):
                self._wait(self._spawn(profile, workspace, 'protocol'), profile['timeouts']['protocol'])
                g.need(self.protocol_pass(profile, active), 'The protocol command did not produce a matching PASS.')
            self._phase('MONITOR', 'Synthetic protocol passed; real client approval still runs next.', 'protocol', 'passed')
            if self.selection['monitor']:
                self._spawn(profile, workspace, 'monitor')
                self._phase('MONITOR', 'The live monitor was opened in its own console.', 'monitor', 'started')
            else:
                self._phase('CLIENT', 'Live monitor is disabled for this session.', 'monitor', 'skipped')
            g.need(server.poll() is None, 'The server exited before the client could start.')
            self._phase('CLIENT', 'Opening the registered local Codex client and its existing approval checks.', 'client')
            client = self._spawn(profile, workspace, 'client', secret)
            secret = None
            self._phase('RUNNING', 'The client process is open. Exit Codex normally when finished; the server will then stop.', 'client', 'started')
            while client.poll() is None:
                if server.poll() is not None and self.session['phase'] != 'RECOVERY_REQUIRED':
                    self._phase('RECOVERY_REQUIRED', 'The server stopped while the client is open. Exit Codex normally before recovery.')
                    outcome, message = 'FAILED', 'The server exited before the Codex client.'
                time.sleep(.2)
            g.need(client.poll() == 0, 'The local Codex client exited unsuccessfully; its native preflight remains authoritative.')
        except InterruptedError:
            outcome, message = 'CANCELLED', 'Startup was cancelled; owned cleanup was requested.'
        except (OSError, ValueError, KeyError, TypeError):
            codes = ', '.join(role + '=' + str(handle.poll()) for role, handle in self.handles.items()
                              if handle.poll() is not None)
            outcome, message = 'FAILED', self.session['phase'] + ' failed' + (': ' + codes if codes else '') + '. Review the retained worker status and native receipts; later stages were held.'
            with self.lock:
                for step in self.session['steps']:
                    if step['state'] == 'running':
                        step['state'] = 'failed'
        except Exception:
            outcome, message = 'FAILED', 'The native session controller encountered an error; owned cleanup was requested.'
        finally:
            secret = None
            self._cleanup(profile, outcome, message)

    def _cleanup(self, profile, outcome, message):
        self._phase('STOPPING', 'Waiting for the registered launchers to run their normal cleanup.')
        # Never interrupt an interactive client that may still be writing files.
        client = self.handles.get('client')
        if client and client.poll() is None:
            self._phase('RECOVERY_REQUIRED', 'Exit the owned Codex client normally before stopping its server.')
            return
        for role in ('monitor', 'protocol', 'verify', 'server'):
            handle = self.handles.get(role)
            if handle and handle.poll() is None:
                try:
                    handle.stop()
                except (OSError, ValueError):
                    pass
        limit = time.monotonic() + profile['timeouts']['stop']
        while any(h.poll() is None for h in self.handles.values()) and time.monotonic() < limit:
            time.sleep(.1)
        try:
            clean = all(h.confirmed_exit() for h in self.handles.values()) and self.free_probe(profile['endpoint'])
            native = self.session.get('nativePid')
            clean = clean and (not native or not self.pid_probe(native))
        except (OSError, ValueError):
            clean = False
        with self.lock:
            self.session['cleanupConfirmed'] = bool(clean) and not self.reporting_failed
            if clean and not self.reporting_failed:
                self.session['finishedUtc'] = utc()
                self._phase(outcome, message)
                self._release_local_slot()
            else:
                self._phase('RECOVERY_REQUIRED', 'Cleanup could not be confirmed. Use the owned consoles to stop normally; no process was force-terminated.')

    def stop(self, body):
        with self.lock:
            g.need(set(body) == {'sessionId'} and self.session and body['sessionId'] == self.session['id'],
                   'This stop request is stale. Refresh the current session.')
            client = self.handles.get('client')
            g.need(not client or client.poll() is not None, 'Exit Codex normally first so its work and approvals can finish.')
            g.need(self.session['phase'] not in TERMINAL | {'RECOVERY_REQUIRED'},
                   'This session is terminal or needs explicit recovery.')
            self.cancel.set()
            self._phase('STOPPING', 'Cancellation requested for this owned session only.')
            return self.state()

    def dismiss(self, body):
        with self.lock:
            g.need(set(body) == {'sessionId'} and self.session and body['sessionId'] == self.session['id'],
                   'This dismissal is stale. Refresh the retained session.')
            g.need(not self.thread or not self.thread.is_alive(), 'Wait for the session controller to finish cleanup.')
            if self.session.get('cleanupConfirmed') is not True:
                g.need(self.session['phase'] == 'RECOVERY_REQUIRED', 'The native session is still active.')
                g.need(all(not self.pid_probe(pid) for pid in self.session.get('processes', {}).values()),
                       'A retained process still exists. Close its own console normally; it was not adopted.')
                for role, pid in self.session.get('processes', {}).items():
                    status_path = self.root / 'runs' / self.session['id'] / role / 'status.json'
                    record = g.read_json(status_path, 8192)
                    g.need(record.get('sessionId') == self.session['id'] and record.get('role') == role and
                           record.get('pid') == pid and record.get('state') in ('exited', 'blocked') and
                           type(record.get('exitCode')) is int,
                           'Normal worker exit is not evidenced. Preserve the journal for local runtime recovery.')
                native = self.session.get('nativePid')
                g.need(not native or not self.pid_probe(native), 'The retained native process still exists.')
                g.need(self.free_probe(self.session['endpoint']), 'The endpoint is still occupied; recovery is incomplete.')
                self.session.update(phase='CANCELLED', cleanupConfirmed=True,
                                    message='Explicit recovery confirmed retained processes and endpoint are released.')
            archive = self.root / 'completed'; archive.mkdir(exist_ok=True)
            g.write_json(archive / (self.session['id'] + '.json'), self.session)
            g.ordinary(self.root / 'session.json').unlink()
            self.session = None; self.handles = {}; self._release_local_slot()
            return self.state()

    def request(self, route, body):
        if route in ('start', 'stop', 'dismiss', 'select'):
            return getattr(self, route)(body)
        if route == 'credential':
            g.need(not self.runtime.demo and set(body) == {'value', 'remember'}, 'Credential updates are local explicit actions.')
            try:
                self.credentials.set(body['value'], body['remember'])
            except Exception:
                raise ValueError('The credential could not be loaded securely; no token was returned or recorded.') from None
            return self.state()
        raise ValueError('Unknown native launcher action.')

    def close(self):
        # An unexpected GUI close must not kill a live launcher or release its
        # reservation. The retained journal forces explicit recovery on restart.
        if not self.blocks_quit():
            self._release_local_slot()
            self.lease.close()
        self.credentials.secret = None


class UnavailableLauncher:
    def __init__(self, ai=None, local_slot=None):
        self.slot = None
        slot = local_slot
        if slot is None and ai is not None and hasattr(ai, 'slots'):
            slot = ai.slots.setdefault('local', threading.Lock())
        if slot is not None:
            if slot.acquire(blocking=False):
                self.slot = slot

    def state(self):
        return dict(available=False, demo=False, profiles=[], selection={}, session=None,
                    busy=True, credential=dict(name=SECRET_NAME, available=False, source=None),
                    error='Native launcher state needs local review. Existing application features remain available.')

    def request(self, route, body):
        raise ValueError('Native launcher state needs local review.')

    def blocks_quit(self):
        return False

    def close(self):
        if self.slot is not None:
            self.slot.release(); self.slot = None


def safe_service(runtime, controller=None, ai=None):
    try:
        return NativeLauncherService(runtime, controller, ai)
    except (OSError, ValueError, KeyError, TypeError):
        return UnavailableLauncher(ai, getattr(runtime, 'native_inference_slot', None))


def register(root, kit, profile):
    """Explicit local registration, never invoked through HTTP or model output."""
    root = local_path(str(root)); kit = local_path(str(kit))
    profile = validate_profile(profile, check_files=True)
    runtime = g.Runtime(kit, kit / 'NO_CACHE_ACCESS', root, Path(__file__).parent / 'web', {}, demo=False)
    service = NativeLauncherService(runtime)
    try:
        g.need(service.session is None, 'Finish and dismiss the existing native session before registration.')
        rows = service.profiles()
        g.need(not any(p['id'] == profile['id'] for p in rows), 'Profile IDs are immutable. Register an explicitly reviewed new ID.')
        rows.append(profile)
        g.write_json(service.root / 'profiles.json', dict(format='interlinked-native-profiles-v1', profiles=rows))
    finally:
        service.credentials.secret = None
        service.lease.close()
    return dict(status='REGISTERED', profileId=profile['id'], runtimeStarted=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('validate-profile', 'register'))
    parser.add_argument('--profile', type=Path, required=True)
    parser.add_argument('--state-root', type=Path)
    parser.add_argument('--kit', type=Path)
    args = parser.parse_args()
    profile = validate_profile(g.read_json(args.profile.absolute(), 2 * 1024 * 1024), check_files=True)
    if args.command == 'register':
        g.need(args.state_root is not None and args.kit is not None, 'Register against an explicit installed state root and kit.')
        result = register(args.state_root.absolute(), args.kit.absolute(), profile)
    else:
        result = dict(status='SOURCE_PROFILE_VALID', profileId=profile['id'], nativeQualification=False)
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError):
        print('Native profile validation blocked. Preserve the source and review its local paths and pins.', file=sys.stderr)
        raise SystemExit(2)
