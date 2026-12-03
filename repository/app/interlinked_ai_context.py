"""Pure, exact-identity context profiles; no file, process, or model access.

The owner persists this value with ConfigStore and supplies its external revision.
Validated evidence is an administrative attestation referencing retained raw
measurements. This module checks its contract; it does not prove its truth.
"""
from __future__ import annotations

from copy import deepcopy
import datetime as dt
import hashlib
import json
import re

FORMAT = 'interlinked-ai-context-profiles-v1'
EVIDENCE_FORMAT = 'interlinked-context-validation-v1'
MAX_CONTEXT_TOKENS = 1048576
EMBEDDING_CONTEXT_TOKENS = 2048  # Separate embedding pipeline, not /api/chat options.
PURPOSES = {'ordinary', 'routing_v1', 'history_v1', 'vision', 'audio_compat'}
PROFILE_PURPOSES = PURPOSES - {'audio_compat'}
ORDINARY_PURPOSES = {'ordinary', 'assistant', 'analysis', 'coding', 'tools', 'worker', 'reviewer', 'buddy'}
IDENTITY_KEYS = {'host', 'modelTag', 'modelDigest', 'runtimeVersion', 'policySha256'}
PROFILE_KEYS = {'id', 'identity', 'purpose', 'contextTokens', 'responseTokens', 'status', 'preferred', 'evidence'}
EVIDENCE_KEYS = {'format', 'profileFingerprint', 'rawEvidenceSha256', 'complete', 'passed',
                 'declaredContextTokens', 'measuredCeilingTokens', 'filledInputTokens',
                 'generatedTokens', 'coldRuns', 'warmRuns', 'observedAt', 'placement',
                 'concurrencyPolicy', 'headroom', 'loadRequirements', 'runtimeSession'}
SHA = re.compile(r'^[a-f0-9]{64}$')
PROFILE_ID = re.compile(r'^[a-z0-9][a-z0-9_-]{0,63}$')


class ContextProfileError(ValueError):
    def __init__(self, message, code='invalid_context_registry'):
        super().__init__(message)
        self.code = code


def need(condition, message, code='invalid_context_registry'):
    if not condition:
        raise ContextProfileError(message, code)


def encoded(value):
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
    except (TypeError, ValueError, OverflowError):
        raise ContextProfileError('Context metadata must be bounded JSON values.') from None


def _text(value, maximum, name):
    need(isinstance(value, str) and 0 < len(value) <= maximum and not any(ord(c) < 32 for c in value), 'Invalid ' + name + '.')
    return value


def _int(value, low, high, name):
    need(type(value) is int and low <= value <= high, 'Invalid ' + name + '.')
    return value


def _sha(value, name):
    need(isinstance(value, str) and SHA.fullmatch(value), 'Invalid ' + name + '.')


def empty_registry():
    return dict(format=FORMAT, profiles=[])


def normalize_purpose(purpose):
    need(isinstance(purpose, str), 'Invalid context purpose.')
    if purpose in ORDINARY_PURPOSES:
        return 'ordinary'
    need(purpose in PURPOSES, 'Unsupported context purpose; embeddings use their separate pipeline.')
    return purpose


def _identity(value):
    need(isinstance(value, dict) and set(value) == IDENTITY_KEYS, 'Exact model identity including explicit policy observation is required.')
    need(value['host'] in ('local', 'msi'), 'Unknown context profile host.')
    _text(value['modelTag'], 256, 'model tag')
    _text(value['runtimeVersion'], 80, 'runtime version')
    _sha(value['modelDigest'], 'model digest')
    if value['policySha256'] is not None:
        _sha(value['policySha256'], 'policy hash')
    return deepcopy(value)


def profile_fingerprint(profile):
    """A row binding, separate from the unchanged model qualification contract."""
    need(isinstance(profile, dict) and {'id', 'identity', 'purpose', 'contextTokens', 'responseTokens'} <= set(profile), 'Incomplete context profile binding.')
    binding = {key: deepcopy(profile[key]) for key in ('id', 'identity', 'purpose', 'contextTokens', 'responseTokens')}
    binding['purpose'] = normalize_purpose(binding['purpose'])
    return hashlib.sha256(encoded(binding)).hexdigest()


def _headroom(value, placement):
    need(isinstance(value, dict) and set(value) == {'unit', 'samples', 'sourceSha256', 'ram', 'commit', 'vram'}, 'Unexpected memory headroom fields.')
    need(value['unit'] == 'bytes', 'Memory headroom must use bytes.')
    _int(value['samples'], 2, 10000000, 'memory sample count')
    _sha(value['sourceSha256'], 'memory observation hash')
    for name in ('ram', 'commit', 'vram'):
        row = value[name]
        if row is None and name == 'vram':
            need(placement == 'cpu', 'GPU/hybrid placement requires VRAM headroom evidence.')
            continue
        need(isinstance(row, dict) and set(row) == {'observedMinimum', 'requiredMinimum'}, 'Unexpected ' + name + ' headroom fields.')
        _int(row['observedMinimum'], 0, 2**63 - 1, name + ' observed headroom')
        _int(row['requiredMinimum'], 1, 2**63 - 1, name + ' required headroom')
        need(row['observedMinimum'] >= row['requiredMinimum'], name + ' headroom did not meet the declared threshold.')


def _evidence(profile):
    value = profile['evidence']
    need(isinstance(value, dict) and set(value) == EVIDENCE_KEYS, 'Validated profiles require complete, strictly shaped resource evidence.')
    need(value['format'] == EVIDENCE_FORMAT, 'Unknown context validation evidence format.')
    need(value['profileFingerprint'] == profile_fingerprint(profile), 'Resource evidence belongs to another context profile.')
    _sha(value['rawEvidenceSha256'], 'raw context evidence hash')
    _text(value['runtimeSession'], 200, 'measured runtime session')
    need(value['complete'] is True and value['passed'] is True, 'Incomplete or failed observations cannot validate a context profile.')
    _int(value['declaredContextTokens'], 2048, 2**31 - 1, 'recorded declared context')
    need(value['measuredCeilingTokens'] == profile['contextTokens'] and type(value['measuredCeilingTokens']) is int,
         'Measured ceiling must be the tested profile context, not an untested extrapolation.')
    need(profile['contextTokens'] <= value['declaredContextTokens'], 'Profile exceeds its recorded model-declared context.')
    _int(value['filledInputTokens'], 1, profile['contextTokens'], 'filled input tokens')
    _int(value['generatedTokens'], 1, profile['responseTokens'], 'observed generated tokens')
    filled = value['filledInputTokens'] + value['generatedTokens']
    need(profile['contextTokens'] - 512 <= filled <= profile['contextTokens'], 'A load or short prompt does not establish filled-context memory safety.')
    _int(value['coldRuns'], 1, 1000000, 'cold run count')
    _int(value['warmRuns'], 3, 1000000, 'warm run count')
    _text(value['observedAt'], 80, 'evidence time')
    try:
        observed = dt.datetime.fromisoformat(value['observedAt'].replace('Z', '+00:00'))
        need(observed.tzinfo is not None and observed.utcoffset() == dt.timedelta(0), 'Evidence time must be UTC with an explicit offset.')
    except (ValueError, OverflowError):
        raise ContextProfileError('Invalid UTC evidence time.') from None
    need(value['placement'] in ('cpu', 'hybrid', 'gpu'), 'Unknown measured memory placement.')
    _text(value['concurrencyPolicy'], 300, 'measured concurrency policy')
    load = value['loadRequirements']
    need(isinstance(load, dict) and set(load) == {'ramBytes', 'commitBytes', 'vramBytes'}, 'Measured incremental load requirements are required.')
    _int(load['ramBytes'], 1, 2**63 - 1, 'measured RAM load requirement')
    _int(load['commitBytes'], 1, 2**63 - 1, 'measured commit load requirement')
    _int(load['vramBytes'], 0, 2**63 - 1, 'measured VRAM load requirement')
    need(load['vramBytes'] == 0 if value['placement'] == 'cpu' else load['vramBytes'] > 0,
         'CPU placement requires zero VRAM load; GPU/hybrid requires a positive measured VRAM load.')
    _headroom(value['headroom'], value['placement'])


def validate_registry(value):
    need(isinstance(value, dict) and set(value) == {'format', 'profiles'} and value['format'] == FORMAT, 'Unexpected context registry format or fields.')
    rows = value['profiles']
    need(isinstance(rows, list) and len(rows) <= 512, 'Context profile inventory exceeds its limit.')
    need(len(encoded(value)) <= 1024 * 1024, 'Context registry exceeds its byte limit.')
    ids, budgets, preferred = set(), set(), set()
    for profile in rows:
        need(isinstance(profile, dict) and set(profile) == PROFILE_KEYS, 'Unexpected context profile fields.')
        need(isinstance(profile['id'], str) and PROFILE_ID.fullmatch(profile['id']), 'Invalid context profile ID.')
        need(profile['id'] not in ids, 'Duplicate context profile ID.')
        ids.add(profile['id'])
        _identity(profile['identity'])
        need(isinstance(profile['purpose'], str) and profile['purpose'] in PROFILE_PURPOSES,
             'Registry profiles require a canonical native purpose; compatible audio has no native context control.')
        context = _int(profile['contextTokens'], 2048, MAX_CONTEXT_TOKENS, 'profile context')
        output = _int(profile['responseTokens'], 128, 8192, 'profile output budget')
        need(context > output + 512, 'Profile must reserve positive input after output and overhead.')
        if profile['purpose'] == 'history_v1':
            need((context, output) == (16384, 4096), 'history_v1 retains its exact 16384/4096 protocol contract.')
        if profile['purpose'] == 'routing_v1':
            need(output == 512, 'routing_v1 requires its fixed 512-token output budget.')
        need(profile['status'] in ('configured', 'validated') and type(profile['preferred']) is bool, 'Invalid profile status or preference.')
        key = encoded(dict(identity=profile['identity'], purpose=profile['purpose']))
        budget_key = (key, context, output)
        need(budget_key not in budgets, 'Ambiguous duplicate context/output profile binding.')
        budgets.add(budget_key)
        if profile['preferred']:
            need(key not in preferred, 'Multiple preferred profiles for one identity/purpose.')
            preferred.add(key)
        if profile['status'] == 'configured':
            need(profile['evidence'] is None, 'Configured candidates cannot carry validated resource claims.')
        else:
            _evidence(profile)
    return deepcopy(value)


def list_profiles(registry, identity=None, purpose=None):
    rows = validate_registry(registry)['profiles']
    if identity is not None:
        identity = _identity(identity)
        rows = [row for row in rows if row['identity'] == identity]
    if purpose is not None:
        purpose = normalize_purpose(purpose)
        rows = [row for row in rows if row['purpose'] == purpose]
    return deepcopy(rows)


def find_profile(registry, profile_id):
    rows = [row for row in validate_registry(registry)['profiles'] if row['id'] == profile_id]
    need(len(rows) == 1, 'Unknown context profile ID.', 'context_profile_unavailable')
    return deepcopy(rows[0])


def _qualification(identity, context, output):
    return dict(host=identity['host'], modelTag=identity['modelTag'], modelDigest=identity['modelDigest'],
                runtimeVersion=identity['runtimeVersion'], contextTokens=context, responseTokens=output,
                policySha256=identity['policySha256'])


def _legacy_selection(identity, purpose, request_bytes, settings, declared_context,
                      revision, minimum_response_tokens, *, pending=False, configured_ceiling=None):
    need(isinstance(settings, dict) and {'contextTokens', 'responseTokens'} <= set(settings), 'Legacy AI budgets are required.')
    context = _int(settings['contextTokens'], 2048, MAX_CONTEXT_TOKENS, 'legacy context')
    output = _int(settings['responseTokens'], 128, 8192, 'legacy output')
    if purpose == 'history_v1':
        context, output = 16384, 4096
    elif purpose == 'routing_v1':
        output = 512
    need(declared_context is None or context <= declared_context, 'Legacy context exceeds the current model-declared limit.', 'context_limit_exceeded')
    need(output >= minimum_response_tokens, 'Legacy output does not meet the required task budget.', 'context_profile_unavailable')
    budget = max(512, context - output - 512)
    need(request_bytes <= budget, 'Request exceeds the legacy conservative input budget.', 'context_input_exceeded')
    return dict(contextTokens=context, responseTokens=output, inputBudgetBytes=budget,
                profileId=None, registryRevision=revision, profileFingerprint=None,
                qualificationFingerprint=_qualification(identity, context, output),
                ceilingTokens=None, configuredCeilingTokens=configured_ceiling,
                status='legacy_pending_candidates' if pending else 'legacy', memoryValidated=False,
                legacy=True, purpose=purpose, declaredContextTokens=declared_context,
                declaredContextVerified=declared_context is not None,
                nativeContextControl=purpose != 'audio_compat')


def resolve_profile(registry, registry_revision, identity, purpose, request_bytes, legacy_settings,
                    declared_context, *, profile_id=None, allow_candidate=False, minimum_response_tokens=0):
    """Resolve one fixed profile; never truncate, allocate, persist, or infer."""
    rows = validate_registry(registry)['profiles']
    _text(registry_revision, 200, 'context registry revision')
    identity, purpose = _identity(identity), normalize_purpose(purpose)
    _int(request_bytes, 0, 48 * 1024 * 1024, 'complete counted request bytes')
    if declared_context is not None:
        _int(declared_context, 1, 2**31 - 1, 'current verified model-declared context')
    _int(minimum_response_tokens, 0, 8192, 'minimum response budget')
    need(type(allow_candidate) is bool, 'Invalid candidate permission.')
    need(not allow_candidate or profile_id is not None, 'Candidate trials require an exact administrative profile ID.')
    scoped = [row for row in rows if row['purpose'] == purpose and row['identity']['host'] == identity['host'] and row['identity']['modelTag'] == identity['modelTag']]
    if not scoped:
        need(profile_id is None, 'Requested profile does not bind this host/model/purpose.', 'context_profile_unavailable')
        return _legacy_selection(identity, purpose, request_bytes, legacy_settings, declared_context,
                                 registry_revision, minimum_response_tokens)
    need(all(row['identity'] == identity for row in scoped), 'Context profiles have stale digest/runtime/policy identity; review before dispatch.', 'context_profile_changed')
    need(declared_context is not None, 'Configured profiles require a currently verified model-declared context.', 'context_limit_unverified')
    need(all(row['contextTokens'] <= declared_context for row in scoped), 'Configured profile exceeds the current model-declared context.', 'context_limit_exceeded')
    validated = [row for row in scoped if row['status'] == 'validated']
    ceiling = max((row['contextTokens'] for row in validated if row['responseTokens'] >= minimum_response_tokens), default=None)
    configured_ceiling = max((row['contextTokens'] for row in scoped if row['responseTokens'] >= minimum_response_tokens), default=None)
    if profile_id is None and not validated:
        return _legacy_selection(identity, purpose, request_bytes, legacy_settings, declared_context,
                                 registry_revision, minimum_response_tokens, pending=True,
                                 configured_ceiling=configured_ceiling)
    if profile_id is not None:
        eligible = [row for row in scoped if row['id'] == profile_id]
        need(len(eligible) == 1, 'Requested profile does not bind this host/model/purpose.', 'context_profile_unavailable')
        need(eligible[0]['status'] == 'validated' or allow_candidate, 'Untested context profile requires an explicit administrative trial.', 'context_profile_unavailable')
    else:
        eligible = validated
    eligible = [row for row in eligible if row['responseTokens'] >= minimum_response_tokens and request_bytes <= row['contextTokens'] - row['responseTokens'] - 512]
    need(eligible, 'No validated fixed context profile fits the complete request and task output budget.', 'context_profile_unavailable')
    if profile_id is None and request_bytes == 0:
        chosen = next((row for row in eligible if row['preferred']), None) or sorted(eligible, key=lambda row: (-row['contextTokens'], -row['responseTokens'], row['id']))[0]
    else:
        chosen = sorted(eligible, key=lambda row: (row['contextTokens'], row['responseTokens'], row['id']))[0]
    context, output = chosen['contextTokens'], chosen['responseTokens']
    return dict(contextTokens=context, responseTokens=output, inputBudgetBytes=context-output-512,
                profileId=chosen['id'], registryRevision=registry_revision,
                profileFingerprint=profile_fingerprint(chosen), qualificationFingerprint=_qualification(identity, context, output),
                ceilingTokens=ceiling, configuredCeilingTokens=configured_ceiling,
                status='validated' if chosen['status'] == 'validated' else 'configured_candidate',
                memoryValidated=chosen['status'] == 'validated', legacy=False, purpose=purpose,
                declaredContextTokens=declared_context, declaredContextVerified=True,
                nativeContextControl=True)


def assert_selection_current(selection, registry, registry_revision):
    need(isinstance(selection, dict) and selection.get('registryRevision') == registry_revision,
         'Context registry changed while queued.', 'context_profile_changed')
    value = validate_registry(registry)
    if selection.get('profileId') is None:
        need(selection.get('legacy') is True, 'Missing selected context profile identity.', 'context_profile_changed')
        return deepcopy(selection)
    row = find_profile(value, selection['profileId'])
    need(selection.get('profileFingerprint') == profile_fingerprint(row), 'Selected context profile changed while queued.', 'context_profile_changed')
    need(not selection.get('memoryValidated') or row['status'] == 'validated', 'Selected profile lost its validated status.', 'context_profile_changed')
    return deepcopy(selection)
