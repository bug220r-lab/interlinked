"""Resolve development components or verify the complete installed GUI v11 or v12 seal."""
import ctypes
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat

MEMBERS = {
    'ai_bridge.py', 'interlinked_ai.py', 'interlinked_ai_bridge.py', 'interlinked_ai_context.py',
    'interlinked_ai_ipc.py', 'interlinked_ai_node.py', 'interlinked_ai_workspaces.py', 'interlinked_buddy.py',
    'interlinked_configuration.py', 'interlinked_controller.py', 'interlinked_gui.py',
    'interlinked_history_gateway.py', 'interlinked_history_import.py', 'interlinked_history_runtime.py',
    'interlinked_history_service.py', 'interlinked_history_store.py', 'interlinked_hub.py',
    'interlinked_jobs.py', 'interlinked_master.py', 'interlinked_mw5.py', 'interlinked_stats.py',
    'interlinked_stats_process.py', 'master_bridge.py', 'master_hook.py',
    'web/ai_context.js', 'web/app.js', 'web/index.html', 'web/style.css',
}
# Historical v11 is a closed baseline; v12 adds exactly the native launcher pair.
MEMBERS_V12 = MEMBERS | {'interlinked_native_launcher.py', 'native_launcher_worker.py'}
GUI_MEMBERS = {'interlinked-gui-checksums-v11': MEMBERS,
               'interlinked-gui-checksums-v12': MEMBERS_V12}
CONNECTOR_MEMBERS = {'interlinked_starnet.py', 'catalog_packet.py', 'load_components.py',
                     'README.md', 'interlinked-catalog.recipe.json', 'validate_recipe.js'}


def need(value, message):
    if not value:
        raise ValueError(message)


def ordinary(path):
    path = Path(path)
    need(path.is_absolute() and not str(path).startswith('\\\\') and
         ':' not in str(path)[len(path.anchor):] and not any(ord(c) < 32 for c in str(path)),
         'Component path must be ordinary, absolute and local.')
    for part in reversed((path, *path.parents)):
        st = part.lstat()
        attrs = getattr(st, 'st_file_attributes', 0)
        if os.name == 'nt' and attrs & 0x40000:
            kernel = ctypes.WinDLL('kernel32', use_last_error=True)
            kernel.GetFileAttributesW.argtypes = [ctypes.c_wchar_p]
            kernel.GetFileAttributesW.restype = ctypes.c_uint32
            current = kernel.GetFileAttributesW('\\\\?\\' + str(part))
            if current == 0xffffffff:
                raise ctypes.WinError(ctypes.get_last_error())
            attrs = (attrs & ~0x40000) | current
        need(not stat.S_ISLNK(st.st_mode) and not attrs & 0x441400 and
             (not stat.S_ISREG(st.st_mode) or st.st_nlink == 1), 'Linked, shared or offline component path refused.')
    return path


def read(path, limit=16 * 1024 * 1024):
    path = ordinary(path)
    before = path.stat()
    need(path.is_file() and before.st_size <= limit, 'Component file exceeds bound.')
    with path.open('rb') as stream:
        opened = os.fstat(stream.fileno())
        raw = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
    current = path.stat()
    fields = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_nlink)
    need(len(raw) <= limit and fields(before) == fields(opened) == fields(after) == fields(current),
         'Component changed during read.')
    ordinary(path)
    return raw


def object_pairs(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, 'Duplicate seal key.')
        result[key] = value
    return result


def verify_app(app):
    app = ordinary(Path(app))
    raw = read(app / 'GUI-CHECKSUMS.json', 65536)
    manifest = json.loads(raw, object_pairs_hook=object_pairs)
    need(set(manifest) == {'format', 'files', 'auditSha256'} and manifest['format'] in GUI_MEMBERS,
         'Installed GUI v11 or v12 seal required.')
    expected = GUI_MEMBERS[manifest['format']]
    need(isinstance(manifest['auditSha256'], str) and re.fullmatch('[a-f0-9]{64}', manifest['auditSha256']), 'Invalid audit pin.')
    need(hashlib.sha256(read(app.parent / 'MAGIX-Media-Audit.json', 128 * 1024 * 1024)).hexdigest() == manifest['auditSha256'],
         'Installed media audit differs from GUI seal.')
    need(isinstance(manifest['files'], dict) and set(manifest['files']) == expected,
         f'GUI seal must contain all {len(expected)} exact members.')
    for name, digest in manifest['files'].items():
        rel = PurePosixPath(name)
        need(name == rel.as_posix() and not rel.is_absolute() and '\\' not in name and ':' not in name and
             all(p not in ('', '.', '..') and not p.endswith((' ', '.')) for p in rel.parts), 'Unsafe GUI member path.')
        need(isinstance(digest, str) and re.fullmatch('[a-f0-9]{64}', digest), 'Invalid GUI member hash.')
        need(hashlib.sha256(read(app / Path(rel))).hexdigest() == digest, 'Installed GUI seal mismatch: ' + name)
    need(read(app / 'GUI-CHECKSUMS.json', 65536) == raw, 'GUI seal changed during verification.')
    return hashlib.sha256(raw).hexdigest()


def verify_connector(package):
    package = ordinary(Path(package))
    raw = read(package / 'STARNET-CHECKSUMS.json', 65536)
    manifest = json.loads(raw, object_pairs_hook=object_pairs)
    need(set(manifest) == {'format', 'files'} and manifest['format'] == 'interlinked-starnet-checksums-v1'
         and isinstance(manifest['files'], dict) and set(manifest['files']) == CONNECTOR_MEMBERS,
         'Connector seal requires all six exact members.')
    for name, digest in manifest['files'].items():
        need(isinstance(digest, str) and re.fullmatch('[a-f0-9]{64}', digest), 'Invalid connector member hash.')
        need(hashlib.sha256(read(package / name)).hexdigest() == digest, 'Connector seal mismatch: ' + name)
    need(read(package / 'STARNET-CHECKSUMS.json', 65536) == raw, 'Connector seal changed during verification.')
    return hashlib.sha256(raw).hexdigest()


def component_root(package=None):
    package = ordinary(Path(package) if package is not None else Path(__file__).absolute().parent)
    if package.name == 'starnet' and package.parent.name == 'repository':
        return ordinary(package.parent / 'app')
    need(package.name == 'INTERLINKED-StarNet', 'Unknown connector layout; use the reviewed source or installed package.')
    verify_connector(package)
    app = package.parent / 'INTERLINKED-App'
    verify_app(app)
    return app


def load(name):
    need(name in {'interlinked_configuration', 'interlinked_ai_workspaces'}, 'Unsupported connector component.')
    path = component_root() / (name + '.py')
    spec = importlib.util.spec_from_file_location('starnet_' + name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
