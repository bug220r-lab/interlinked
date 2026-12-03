"""Load independently packaged history dependencies without changing sealed Python."""
from pathlib import Path
import hashlib
import json
import os
import sys
import importlib.util
import re
import socket

_loaded = False
EXPECTED_MANIFESTS = {
    (3, 12): 'e31b8ad42386acb5ff820efc6c9dc7ac6b8bc0c7b5ebbffaeed27e4c328d026e',
    (3, 13): '95de595745770093e36a2db7b8b56ae4bbf18fc76f5e3a5eb4b915b1fbd28236',
}
GIT_MANIFEST_SHA256 = 'e9a869b77285c741ad786edf0deb2fc403231b13d3fff4f39068ee0bd4559c78'
DESKTOP_KIT = Path(r'C:\Users\Jude\Documents\MSI-Project-Library')
DESKTOP_PRIVATE = Path(r'C:\Users\Jude\INTERLINKED-Private')
LEGACY_LOCAL = Path(r'C:\Users\Jude\AppData\Local\INTERLINKED')
LEGACY_PACKAGE = Path(r'C:\Users\Jude\AppData\Local\Packages\OpenAI.Codex_2p2nqsd0c76g0\LocalCache\Local\INTERLINKED')
_storage_pin = None


def _source_checkout():
    return Path(__file__).parent.name == 'app' and Path(__file__).parent.parent.name == 'repository'


def _sibling(name):
    path = Path(__file__).with_name(name + '.py')
    if name in sys.modules:
        if Path(sys.modules[name].__file__).absolute() != path.absolute():
            raise ValueError('History storage helper was loaded from another installation.')
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


def _metadata(path, limit=65536):
    def pairs(rows):
        value = {}
        for key, item in rows:
            if key in value:
                raise ValueError('Duplicate history storage metadata key.')
            value[key] = item
        return value
    raw = _sibling('interlinked_configuration').read_bytes(path, limit)
    value = json.loads(raw, object_pairs_hook=pairs,
                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Invalid history storage metadata.')))
    if not isinstance(value, dict):
        raise ValueError('History storage metadata must be an object.')
    return value, raw


def _same_path(left, right):
    return str(left).removeprefix('\\\\?\\').replace('/', '\\').casefold() == str(right).removeprefix('\\\\?\\').replace('/', '\\').casefold()


def _physical_path(path):
    """Check the opened path, not an environment variable or lexical alias."""
    config = _sibling('interlinked_configuration')
    config.ordinary(path)
    import ctypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    kernel.CreateFileW.restype = ctypes.c_void_p
    kernel.GetFinalPathNameByHandleW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32]
    kernel.GetFinalPathNameByHandleW.restype = ctypes.c_uint32
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.CreateFileW(config.fs(path), 0x80, 7, None, 3, 0x02200000, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ValueError('History storage path is unavailable.')
    try:
        buffer = ctypes.create_unicode_buffer(32768)
        count = kernel.GetFinalPathNameByHandleW(handle, buffer, len(buffer), 0)
        if not 0 < count < len(buffer) or not _same_path(buffer.value, path):
            raise ValueError('History storage path resolves to an unexpected location.')
        config.ordinary(path)
    finally:
        kernel.CloseHandle(handle)


def _owned(path, sid, private=False):
    """Existing GUI state keeps its DACL; the new locator/root uses the IPC ACL."""
    ipc = _sibling('interlinked_ai_ipc')
    if private:
        ipc.verify_file(path, sid)
        return
    import ctypes
    kernel, advapi = ipc.libraries()
    owner, descriptor = ctypes.c_void_p(), ctypes.c_void_p()
    try:
        if advapi.GetNamedSecurityInfoW(str(path), 1, 1, ctypes.byref(owner), None, None, None, ctypes.byref(descriptor)) != 0 or ipc.sid_string(advapi, kernel, owner) != sid:
            raise ValueError('History storage belongs to another Windows account.')
    finally:
        if descriptor:
            kernel.LocalFree(descriptor)


def private_storage_roots():
    """Deny retained aliases and the fixed new root even before publication."""
    legacy = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'INTERLINKED'
    return (DESKTOP_PRIVATE, *(base / leaf for base in (legacy, LEGACY_LOCAL, LEGACY_PACKAGE)
                              for leaf in ('History', 'HistoryRuntime', 'HistoryAcceptance')))


def private_storage_path(path, ancestors=False):
    path = Path(os.path.abspath(path))
    return any(path.is_relative_to(root) or (ancestors and root.is_relative_to(path))
               for root in (Path(os.path.abspath(p)) for p in private_storage_roots()))


def _desktop_storage():
    global _storage_pin
    if os.name != 'nt' or Path(__file__).absolute().parent != DESKTOP_KIT / 'INTERLINKED-App':
        raise ValueError('Use the reviewed installed History storage selector.')
    config = _sibling('interlinked_configuration')
    ipc = _sibling('interlinked_ai_ipc')
    sid = ipc.process_identity()['sid']
    state = DESKTOP_KIT / 'INTERLINKED-GUI-State'
    locator = state / 'history-storage.json'
    for path in (state, state / 'OWNER.json', locator):
        config.ordinary(path)
        _physical_path(path)
        _owned(path, sid, private=path == locator)
    if _metadata(state / 'OWNER.json')[0] != dict(format='interlinked-gui-state-v1', kit=str(DESKTOP_KIT), demo=False):
        raise ValueError('History storage locator belongs to another installation.')
    value, raw = _metadata(locator)
    keys = {'format', 'computer', 'sid', 'kit', 'base', 'migrationReceiptSha256'}
    expected = dict(format='interlinked-history-storage-locator-v1', computer='THIS-MACHINE', sid=sid,
                    kit=str(DESKTOP_KIT), base=str(DESKTOP_PRIVATE))
    if set(value) != keys or any(value.get(k) != v for k, v in expected.items()) or not isinstance(value['migrationReceiptSha256'], str) or not re.fullmatch('[a-f0-9]{64}', value['migrationReceiptSha256']):
        raise ValueError('History storage locator identity or approved root differs.')
    pin = hashlib.sha256(raw).hexdigest()
    if _storage_pin is not None and _storage_pin != pin:
        raise ValueError('History storage selection changed; restart through the normal owner.')
    base = DESKTOP_PRIVATE
    for parent in (base, *base.parents):
        if any((parent / name).exists() for name in ('.git', '.hg', '.svn')) or any(p.casefold().startswith('onedrive') or p.casefold() in {'.git', 'projectlibrary', 'cache'} for p in parent.parts):
            raise ValueError('History storage cannot be in cloud, Git or managed cache storage.')
    roots = dict(history=base / 'History', runtime=base / 'HistoryRuntime', acceptance=base / 'HistoryAcceptance')
    for path in (base, base / 'OWNER.json', roots['history'], roots['runtime']):
        config.ordinary(path)
        _physical_path(path)
        _owned(path, sid, private=True)
        if path.name != 'OWNER.json' and not path.is_dir():
            raise ValueError('History storage roots have not been initialized.')
    owner = dict(expected, format='interlinked-history-storage-owner-v1', root=str(base), migrationReceiptSha256=value['migrationReceiptSha256'])
    owner.pop('base')
    if _metadata(base / 'OWNER.json')[0] != owner:
        raise ValueError('History storage ownership differs from its locator.')
    replica = roots['history'] / 'replica'
    if _metadata(replica / 'OWNER.json')[0] != dict(format='interlinked-history-owner-v1', root=str(replica), role='replica'):
        raise ValueError('History replica has not been restored into the selected root.')
    active, _ = _metadata(replica / 'ACTIVE.json')
    if not isinstance(active.get('generationId'), str) or not re.fullmatch('[a-f0-9]{32}', active['generationId']) or not isinstance(active.get('snapshotId'), str) or not re.fullmatch('[a-f0-9]{64}', active['snapshotId']):
        raise ValueError('History replica has no verified active snapshot.')
    generation = replica / 'generations' / active['generationId']
    info, _ = _metadata(generation / 'generation.json', 16 * 1024 * 1024)
    if info.get('format') != 'interlinked-history-generation-v1' or info.get('generationId') != active['generationId'] or info.get('complete') is not True or info.get('semantic') is not True:
        raise ValueError('History selected generation is incomplete or unavailable.')
    required = [replica / 'controls.sqlite3', roots['runtime'] / ('py%d%d' % sys.version_info[:2]) / 'DEPENDENCIES.json',
                roots['runtime'] / 'git-2.56.0.4' / 'GIT-CHECKSUMS.json']
    required += [generation / name for name in ('generation.json', 'index.sqlite3', 'vectors.npy')]
    for path in required:
        config.ordinary(path)
        _physical_path(path)
        if not path.is_file() or path.stat().st_size == 0:
            raise ValueError('History storage initialization is incomplete.')
    _storage_pin = pin
    return roots


def storage_paths():
    if not _source_checkout():
        machine = socket.gethostname().upper()
        if machine == 'THIS-MACHINE':
            return _desktop_storage()
        if machine != 'MSI':
            raise ValueError('History storage is not configured for this computer.')
    base = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'INTERLINKED'
    return dict(history=base / 'History', runtime=base / 'HistoryRuntime', acceptance=base / 'HistoryAcceptance')


def history_root():
    return storage_paths()['history']


def load_git():
    """Return only the independently sealed passive Git dependency, if installed."""
    base = storage_paths()['runtime'] / 'git-2.56.0.4'
    manifest = base / 'GIT-CHECKSUMS.json'
    if not manifest.exists():
        if Path(__file__).parent.name == 'app' and Path(__file__).parent.parent.name == 'repository':
            import shutil
            return shutil.which('git')  # Existing synthetic source fixtures only.
        return None
    import interlinked_configuration as config
    raw = config.read_bytes(manifest, 4 * 1024 * 1024)
    if hashlib.sha256(raw).hexdigest() != GIT_MANIFEST_SHA256:
        raise ValueError('History Git dependency manifest differs.')
    value = json.loads(raw)
    if value.get('format') != 'interlinked-history-git-v1' or value.get('platform') != 'windows-x64' or value.get('executable') != 'cmd/git.exe':
        raise ValueError('History Git dependency identity differs.')
    expected = {'GIT-CHECKSUMS.json'}
    for row in value['files']:
        rel = Path(row['path'])
        if rel.is_absolute() or '..' in rel.parts or ':' in str(rel) or rel.as_posix().casefold() in {x.casefold() for x in expected}:
            raise ValueError('Invalid Git dependency path.')
        expected.add(rel.as_posix())
        path = config.ordinary(base / rel)
        if path.stat().st_size != row['bytes']:
            raise ValueError('History Git dependency size differs.')
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        if digest.hexdigest() != row['sha256']:
            raise ValueError('History Git dependency hash differs.')
    actual = set()
    for path in base.rglob('*'):
        config.ordinary(path)
        if path.is_file():
            actual.add(path.relative_to(base).as_posix())
    if actual != expected:
        raise ValueError('Unexpected history Git dependency files.')
    return str(config.ordinary(base / 'cmd/git.exe'))


def load_service():
    """Load only sealed sibling modules under the launchers' isolated (-I) Python."""
    for name in ('interlinked_configuration', 'interlinked_history_store', 'interlinked_history_import',
                 'interlinked_history_gateway', 'interlinked_history_service'):
        if name in sys.modules:
            continue
        path = Path(__file__).with_name(name + '.py')
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(name, None)
            raise
    return sys.modules['interlinked_history_service']


def load_dependencies():
    global _loaded
    base = storage_paths()['runtime'] / ('py%d%d' % sys.version_info[:2])
    if _loaded:
        return
    manifest = base / 'DEPENDENCIES.json'
    if not manifest.exists():
        if Path(__file__).parent.name == 'app' and Path(__file__).parent.parent.name == 'repository':
            return  # Isolated source tests may supply their own synthetic runtime.
        raise ValueError('Install the reviewed history dependency runtime first.')
    import interlinked_configuration as config
    raw = config.read_bytes(manifest, 4 * 1024 * 1024)
    if hashlib.sha256(raw).hexdigest() != EXPECTED_MANIFESTS.get(sys.version_info[:2]):
        raise ValueError('History dependency manifest differs from the reviewed package.')
    value = json.loads(raw)
    if value.get('format') != 'interlinked-history-dependencies-v1' or value.get('python') != list(sys.version_info[:2]):
        raise ValueError('History dependency runtime differs.')
    expected = {'DEPENDENCIES.json'}
    for row in value['files']:
        rel = Path(row['path'])
        if rel.is_absolute() or '..' in rel.parts or ':' in str(rel):
            raise ValueError('Invalid dependency path.')
        if rel.as_posix().casefold() in {x.casefold() for x in expected}:
            raise ValueError('Duplicate dependency path.')
        expected.add(rel.as_posix())
        path = config.ordinary(base / rel)
        if path.stat().st_size != row['bytes']:
            raise ValueError('History dependency size differs.')
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        if digest.hexdigest() != row['sha256']:
            raise ValueError('History dependency hash differs.')
    actual = set()
    for path in base.rglob('*'):
        config.ordinary(path)
        if path.is_file(): actual.add(path.relative_to(base).as_posix())
    if actual != expected:
        raise ValueError('Unexpected history dependency files.')
    for name in ('numpy', 'pypdf'):
        module = sys.modules.get(name)
        if module is not None and not Path(module.__file__).resolve().is_relative_to(base.resolve()):
            raise ValueError('History dependency was loaded from an unreviewed location.')
    sys.path.insert(0, str(base))
    _loaded = True
