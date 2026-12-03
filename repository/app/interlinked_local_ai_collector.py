import hashlib
import json
import os
import re
import socket
import struct
import threading
import time
from datetime import datetime, timezone
from pathlib import Path


def _utc_now_iso():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _parse_iso(value):
    try:
        parsed = datetime.fromisoformat(str(value).strip().replace('Z', '+00:00'))
        return parsed.timestamp() if parsed.tzinfo is not None else None
    except (ValueError, TypeError, OSError, OverflowError):
        return None


def _valid_count(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value == value and value >= 0


class LocalAiCollector:
    """Read-only observer of local Codex session logs plus Ollama /api/ps.

    Collects verified per-request context usage (last_token_usage.input_tokens)
    and the client context budget (model_context_window) for eligible local
    Ollama sessions, without writing to or locking Codex state.
    """

    MAX_SESSIONS = 16
    MAX_CANDIDATES = 64
    MAX_LINE = 1 << 20  # 1 MiB per JSONL line
    MAX_READ = 4 << 20  # Total file bytes per poll, shared across sessions.
    OLLAMA_TIMEOUT = 5.0
    BACKOFF_BASE = 2.0
    BACKOFF_MAX = 30.0
    STALE_SECONDS = 120.0
    AID_WAIT_SECONDS = 300.0

    def __init__(self, codex_home=None, ollama_endpoint='http://127.0.0.1:11434',
                 codex_home_env=None, stop_event=None, clock=None):
        self.codex_home = Path(codex_home or codex_home_env or os.environ.get('CODEX_HOME') or '~/.codex').expanduser()
        self.ollama_endpoint = ollama_endpoint
        self.stop_event = stop_event if stop_event is not None else threading.Event()
        self._clock = clock or time.time
        self._lock = threading.Lock()
        self._sessions = {}  # thread_id -> session dict
        self._tail_index = 0
        self._backoffs = {}  # thread_id -> next retry epoch
        self._ps_cache = None
        self._ps_errors = 0
        self._last_poll = 0.0
        self._last_error = None
        self._available = False
        self._selected_id = None
        self._selected_obs = None
        self._auto = True
        self._pinned_id = None
        self._thread = None

    # ------------------------------------------------------------------ polling

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name='local-ai-collector', daemon=True)
            self._thread.start()

    def close(self, timeout=3):
        self.stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None

    def _loop(self):
        while not self.stop_event.is_set():
            self.poll()
            self.stop_event.wait(1.5)

    def poll(self):
        now = self._clock()
        if now - self._last_poll < 1.0:
            return
        self._last_poll = now
        try:
            self._discover()
            self._tail_sessions(now)
            self._refresh_ps(now)
            self._select()
            self._available = True
            self._last_error = None
        except Exception as ex:
            self._last_error = str(ex)[:200]
            self._available = False
        with self._lock:
            # Drop sessions not seen for 10 minutes to bound memory
            stale_cutoff = now - 600
            for sid in [s for s, v in self._sessions.items() if v['lastSeen'] < stale_cutoff]:
                self._sessions.pop(sid, None)
                self._backoffs.pop(sid, None)

    # -------------------------------------------------------------- discovery

    def _discover(self):
        sessions_root = self.codex_home / 'sessions'
        if not sessions_root.is_dir():
            return
        now = self._clock()
        candidates = []
        # Walk year/month/day directories, newest first, bounded depth
        try:
            years = sorted(sessions_root.iterdir(), key=lambda p: p.name, reverse=True)
        except OSError:
            return
        for year in years[:4]:
            if not (year.is_dir() and year.name.isdigit()):
                continue
            try:
                months = sorted(year.iterdir(), key=lambda p: p.name, reverse=True)
            except OSError:
                continue
            for month in months[:2]:
                if not (month.is_dir() and month.name.isdigit()):
                    continue
                try:
                    days = sorted(month.iterdir(), key=lambda p: p.name, reverse=True)
                except OSError:
                    continue
                for day in days[:5]:
                    if not (day.is_dir() and day.name.isdigit()):
                        continue
                    try:
                        files = sorted(day.glob('rollout-*.jsonl'), reverse=True)
                    except OSError:
                        continue
                    for f in files:
                        if len(candidates) >= self.MAX_CANDIDATES:
                            break
                        candidates.append(f)
        for path in candidates:
            self._consider_file(path, now)

    def _consider_file(self, path, now):
        # Filename embeds thread_id: rollout-<ts>-<thread_id>.jsonl
        name = path.name
        match = self._rollout_name.fullmatch(name)
        if match is None:
            return
        thread_id = match['id']
        with self._lock:
            existing = self._sessions.get(thread_id)
            if existing and existing.get('path') == str(path):
                existing['lastSeen'] = now
                return
            self._sessions[thread_id] = dict(id=thread_id, path=str(path), eligible=False,
                                             lastSeen=now, _line_offset=0)

    _rollout_name = re.compile(r'rollout-.+-(?P<id>[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\.jsonl')

    # ------------------------------------------------------------- tail read

    def _tail_sessions(self, now):
        with self._lock:
            targets = list(self._sessions.values())
        remaining = self.MAX_READ
        for _ in targets:
            index = self._tail_index % len(targets)
            v = targets[index]
            self._tail_index = index + 1
            path = Path(v['path'])
            try:
                size = path.stat().st_size
            except OSError:
                continue
            offset = v.get('_line_offset', 0)
            if size < offset:
                self._invalidate(v)
                v['_line_offset'] = 0
                v['_skipping_line'] = False
                v.update(model=None, provider=None, eligible=False, project=None)
                offset = 0
            if size == offset:
                continue
            # Backoff check
            next_retry = self._backoffs.get(v['id'], 0)
            if now < next_retry:
                continue
            # Bounded read
            chunk_size = min(size - offset, remaining)
            try:
                with open(path, 'rb') as f:
                    f.seek(offset)
                    data = f.read(chunk_size)
            except OSError:
                self._backoffs[v['id']] = now + self.BACKOFF_BASE
                continue
            self._ingest_tail(v, data, now)
            self._backoffs.pop(v['id'], None)
            remaining -= len(data)
            if not remaining:
                break

    def _ingest_tail(self, session, data, now):
        # Offsets refer to file bytes, including partial UTF-8 characters.
        end = data.rfind(b'\n') + 1
        lines = data[:end].splitlines()
        if session.get('_skipping_line') and lines:
            lines = lines[1:]
            session['_skipping_line'] = False
        consumed = end
        if len(data) - end > self.MAX_LINE or (not end and session.get('_skipping_line')):
            session['_skipping_line'] = True
            consumed = len(data)
        for line in lines:
            line = line.strip()
            if not line or len(line) > self.MAX_LINE:
                continue
            try:
                rec = json.loads(line)
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            if not isinstance(rec, dict) or not isinstance(rec.get('payload'), dict):
                continue
            rtype = rec.get('type')
            payload = rec.get('payload') or {}
            if rtype == 'event_msg' and payload.get('type') == 'token_count':
                if session.get('eligible'):
                    self._apply_token_count(session, payload, rec.get('timestamp'))
            elif rtype in ('session_meta', 'turn_context') or (
                    rtype == 'event_msg' and payload.get('type') == 'thread_settings_applied'):
                settings = payload.get('thread_settings', payload)
                if not isinstance(settings, dict):
                    continue
                model = settings.get('model', session.get('model'))
                provider = settings.get('model_provider_id', settings.get('model_provider', session.get('provider')))
                if (model, provider) != (session.get('model'), session.get('provider')):
                    self._invalidate(session)
                    session.update(model=model, provider=provider, eligible=provider == 'ollama'
                                   and isinstance(model, str) and bool(model)
                                   and ':cloud' not in model and not model.endswith('-cloud'))
                if rtype == 'session_meta':
                    session['project'] = settings.get('cwd') or settings.get('project_dir')
            elif rtype == 'compacted':
                session['compacted'] = True
                session['awaitingUsage'] = True
        session['_line_offset'] += consumed
        session['lastWrite'] = now

    def _apply_token_count(self, session, payload, observed_at):
        info = payload.get('info') or {}
        last = info.get('last_token_usage') or {}
        input_tokens = last.get('input_tokens')
        observed = _parse_iso(observed_at)
        if not _valid_count(input_tokens) or observed is None or observed > self._clock():
            return
        # Do NOT use cached_input_tokens separately; it is a subset of input_tokens
        used = int(input_tokens)
        # client budget
        budget = info.get('model_context_window')
        if _valid_count(budget) and budget > 0:
            session['clientBudget'] = int(budget)
        session['usedTokens'] = used
        session['lastRequestObservedAt'] = observed_at
        session['activity'] = 'working'
        session['lastActivityObservedAt'] = observed_at
        session['compacted'] = False
        session['awaitingUsage'] = False
        # reasoning flag
        session['reasoningIncluded'] = bool(info.get('last_usage_includes_reasoning', False))

    # ---------------------------------------------------------- Ollama /ps

    def _refresh_ps(self, now):
        if not any(row.get('eligible') and now - self.STALE_SECONDS <=
                   (_parse_iso(row.get('lastRequestObservedAt')) or 0) <= now
                   for row in self._sessions.values()):
            return
        try:
            data = self._http_get_json('/api/ps', timeout=self.OLLAMA_TIMEOUT)
            models = data.get('models') or []
            for m in models:
                name = m.get('name') or m.get('model')
                ctx = m.get('context_length')
                digest = m.get('digest')
                if name and _valid_count(ctx) and ctx > 0:
                    with self._lock:
                        for v in self._sessions.values():
                            if v.get('model') and v['model'] == name:
                                v['ollamaCapacity'] = int(ctx)
                                v['ollamaDigest'] = digest
        except Exception:
            self._ps_errors += 1

    def _http_get_json(self, path, timeout=5.0):
        import urllib.request
        url = self.ollama_endpoint.rstrip('/') + path
        req = urllib.request.Request(url, method='GET')
        req.add_header('Accept', 'application/json')
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode('utf-8'))

    # ------------------------------------------------------------ selection

    def _select(self):
        with self._lock:
            sessions = list(self._sessions.values())
            if self._pinned_id:
                pinned = next((s for s in sessions if s['id'] == self._pinned_id), None)
                if pinned:
                    self._selected_id = pinned['id']
                    self._selected_obs = self._observation(pinned)
                    return
                # Pinned session gone: do NOT silently replace
                self._selected_id = None
                self._selected_obs = None
                return
            # Auto: most recently active eligible session
            active = [s for s in sessions if s.get('eligible') and s.get('lastRequestObservedAt')]
            if active:
                def score(s):
                    ts = _parse_iso(s.get('lastActivityObservedAt')) or 0
                    return (ts, s['id'])
                active.sort(key=score, reverse=True)
                self._selected_id = active[0]['id']
                self._selected_obs = self._observation(active[0])
            else:
                self._selected_id = None
                self._selected_obs = None

    def _observation(self, session):
        used = session.get('usedTokens')
        budget = session.get('clientBudget')
        cap = session.get('ollamaCapacity')
        observed_at = session.get('lastRequestObservedAt')
        activity = session.get('activity', 'unknown')
        last_act = session.get('lastActivityObservedAt')
        now = self._clock()
        age = None
        if observed_at:
            ts = _parse_iso(observed_at)
            if ts:
                age = max(0, int(now - ts))
        # Availability
        if used is None:
            availability = 'no-usage'
        elif age is not None and age > self.STALE_SECONDS:
            availability = 'stale'
        else:
            availability = 'available'
        if session.get('awaitingUsage'):
            availability = 'awaiting-usage'
        # Ratio only when both numerator and denominator are known and > 0
        ratio = None
        if used is not None and budget and budget > 0:
            ratio = used / budget
        # Capacity mismatch
        mismatch = False
        if cap and budget and cap > 0 and budget > 0 and abs(cap - budget) / max(cap, budget) > 0.05:
            mismatch = True
        return dict(
            id=session['id'],
            shortId=session['id'][:8],
            model=session.get('model'),
            project=session.get('project'),
            usedTokens=used,
            clientBudget=budget,
            ollamaCapacity=cap,
            ratio=ratio,
            activity=activity,
            availability=availability,
            ageSeconds=age,
            lastRequestObservedAt=observed_at,
            compacted=session.get('compacted', False),
            awaitingUsage=session.get('awaitingUsage', False),
            reasoningIncluded=session.get('reasoningIncluded', False),
            capacityMismatch=mismatch,
        )

    # ------------------------------------------------------- public API

    def snapshot(self):
        """Return a bounded, validated display dict for coolerDisplay.localAi."""
        with self._lock:
            obs = self._selected_obs
            available = self._available
            error = self._last_error
        if obs is None:
            if not available:
                return dict(status='unavailable', error=error)
            return dict(status='no-session')
        # Build display dict
        model = obs.get('model') or ''
        # Short display alias for long HF model IDs
        display_model = model
        if len(model) > 24:
            # Use a short alias: last segment after / or :
            parts = model.replace('/', ' / ', 0)
            if '/' in model:
                display_model = model.rsplit('/', 1)[-1]
            if len(display_model) > 24:
                display_model = display_model[:24] + '\u2026'
        # Ratio for display
        ratio = obs.get('ratio')
        # Clamp drawn bar only, not underlying observation
        bar_fraction = None
        if ratio is not None:
            bar_fraction = max(0.0, min(1.0, ratio))
        return dict(
            status=obs['availability'],
            session=dict(
                id=obs['id'],
                shortId=obs['shortId'],
                model=display_model,
                project=obs.get('project') or '',
                pinned=bool(self._pinned_id),
            ),
            lastUsage=dict(
                usedTokens=obs.get('usedTokens'),
                metricBasis='client-context-gauge' if obs.get('clientBudget') else 'last-request-estimate',
                observedAt=obs.get('lastRequestObservedAt'),
                ageSeconds=obs.get('ageSeconds'),
            ),
            clientBudget=obs.get('clientBudget'),
            ollamaCapacity=obs.get('ollamaCapacity'),
            ratio=ratio,
            barFraction=bar_fraction,
            activity=obs.get('activity'),
            availability=obs.get('availability'),
            capacityMismatch=obs.get('capacityMismatch', False),
            error=error,
        )

    def set_pin(self, session_id):
        with self._lock:
            self._pinned_id = session_id
            self._auto = session_id is None

    def set_auto(self):
        with self._lock:
            self._pinned_id = None
            self._auto = True

    # ------------------------------------------------------ helpers

    @staticmethod
    def _invalidate(session):
        session['usedTokens'] = None
        session['clientBudget'] = None
        session['lastRequestObservedAt'] = None
        session['activity'] = 'unknown'
        session['lastActivityObservedAt'] = None
        session['compacted'] = False
        session['awaitingUsage'] = False
        session['reasoningIncluded'] = False
        session['ollamaCapacity'] = None
        session['ollamaDigest'] = None
