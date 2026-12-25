"""Saved queries pinned to the dashboard board, with viz + refresh policy.

Refresh strategies:
- 'sql': re-execute the stored, already-validated SQL verbatim (deterministic, no AI).
- 'ai': re-ask the stored natural-language question through the NL pipeline so
  relative windows ("past 7 days") roll forward with the current calendar.
Daily auto-refresh is a daemon scheduler tick; manual refresh uses the same path.
"""
import re
import threading
import time
import uuid
from datetime import datetime, timedelta

from .core import Error, now

VIZ_TYPES = ('line', 'bar', 'pie', 'table')
ROUTE_FIELDS = ('source', 'region', 'project', 'game', 'version', 'category', 'asset_id', 'sqlite_table')


def _next_daily(hour_minute, base=None):
    now_local = base or datetime.now().astimezone()
    hh, mm = (int(x) for x in hour_minute.split(':'))
    at = now_local.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if at <= now_local:
        at += timedelta(days=1)
    return at.isoformat()


def _default_viz(columns):
    date_col = next((c for c in columns if re.search(r'(?i)(date|day|time|日期|时间)', c)), None)
    num_cols = [c for c in columns if c != date_col]
    if date_col and num_cols:
        return dict(type='line', x=date_col, y=num_cols[:2])
    if len(columns) == 2:
        return dict(type='bar', x=columns[0], y=[columns[1]])
    return dict(type='table', x='', y=[])


class Dashboards:
    def __init__(self, store, queries, ai):
        self.store = store
        self.queries = queries
        self.ai = ai
        self.lock = threading.RLock()

    def list(self):
        return dict(items=self.store.records('dashboard'))

    def _exec_run(self, run):
        qid = run.get('query_run_id') or run['id']
        return self.store.record(qid, 'run')

    def create(self, d):
        run = self.store.record(self.store.text_field(d, 'run_id'), 'run')
        if run.get('state') != 'completed' and run.get('status') != 'completed':
            raise Error('Only a completed run can be pin to the dashboard', 409)
        exec_run = self._exec_run(run)
        if exec_run.get('state') != 'completed':
            raise Error('The underlying query run is not completed', 409)
        preview = self.queries.preview(exec_run['id'])
        route = {k: exec_run.get(k, '') or '' for k in ROUTE_FIELDS}
        viz = d.get('viz') or _default_viz(preview['columns'])
        refresh = d.get('refresh') or {}
        question = run.get('question', '')
        if not question:
            # Saving from the result panel passes the execution run; recover the
            # originating NL question so daily refresh can roll relative windows.
            for r in self.store.records('run'):
                if r.get('query_run_id') == exec_run['id'] and r.get('question'):
                    question = r['question']
                    break
        is_nl = bool(question)
        obj = dict(
            id=uuid.uuid4().hex,
            title=self.store.text_field(d, 'title', False) or run.get('title') or 'Saved query',
            question=question,
            sql=exec_run.get('sql',''),
            route=route,
            viz=self._viz(viz, preview['columns']),
            refresh=self._refresh(refresh, 'ai' if is_nl else 'sql'),
            source_run_id=run['id'],
            last_run_id=exec_run['id'],
            last_status='completed',
            created_at=now(), updated_at=now(),
        )
        if exec_run.get('portfolio'):
            obj['portfolio'] = True
        if exec_run.get('comparison_results'):
            obj['comparison'] = True
            obj['targets'] = [{key: target[key] for key in ('game','version','edition','source','asset_id','worksheet','sqlite_table')
                               if target.get(key)} for target in exec_run.get('route',{}).get('targets',[])]
        obj['next_run_at'] = _next_daily(obj['refresh']['time']) if obj['refresh']['mode'] == 'daily' else None
        return self.store.save('dashboard', obj)

    def _viz(self, viz, columns):
        if not isinstance(viz, dict) or viz.get('type') not in VIZ_TYPES:
            raise Error('viz.type must be one of ' + ', '.join(VIZ_TYPES))
        x = viz.get('x', '') or ''
        y = viz.get('y', []) or []
        if not isinstance(y, list) or any(not isinstance(c, str) for c in y):
            raise Error('viz.y must be a list of column names')
        if viz['type'] != 'table':
            if x not in columns:
                raise Error('viz.x must be a result column')
            if not y or any(c not in columns for c in y):
                raise Error('viz.y must be result columns')
        return dict(type=viz['type'], x=x, y=y[:4])

    def _refresh(self, refresh, default_strategy):
        if not isinstance(refresh, dict):
            raise Error('refresh must be an object')
        mode = refresh.get('mode', 'manual')
        if mode not in ('manual', 'daily'):
            raise Error('refresh.mode must be manual or daily')
        tm = refresh.get('time', '09:00')
        if not isinstance(tm, str) or not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', tm):
            raise Error('refresh.time must be HH:MM')
        strategy = refresh.get('strategy', default_strategy)
        if strategy not in ('ai', 'sql'):
            raise Error('refresh.strategy must be ai or sql')
        return dict(mode=mode, time=tm, strategy=strategy)

    def get(self, wid):
        return self.store.record(wid, 'dashboard')

    def update(self, wid, d):
        with self.lock:
            w = self.get(wid)
            if 'title' in d:
                w['title'] = self.store.text_field(d, 'title')
            if 'viz' in d:
                columns = []
                if w.get('last_run_id'):
                    try:
                        columns = self.queries.preview(self._exec_run(self.store.record(w['last_run_id'], 'run'))['id'])['columns']
                    except Error:
                        columns = []
                w['viz'] = self._viz(d['viz'], columns or [w['viz'].get('x', '')] + w['viz'].get('y', []))
            if 'refresh' in d:
                w['refresh'] = self._refresh(d['refresh'], w['refresh']['strategy'])
                w['next_run_at'] = _next_daily(w['refresh']['time']) if w['refresh']['mode'] == 'daily' else None
            w['updated_at'] = now()
            return self.store.save('dashboard', w)

    def delete(self, wid):
        with self.lock:
            self.get(wid)
            with self.store.db() as db:
                db.execute("DELETE FROM records WHERE id=? AND type='dashboard'", (wid,))
            return dict(ok=True, id=wid)

    def _busy(self, w):
        if not w.get('last_run_id'):
            return False
        try:
            r = self.store.record(w['last_run_id'], 'run')
        except Error:
            return False
        return r.get('state') in ('queued', 'running') or r.get('status') in ('queued', 'running')

    def refresh(self, wid):
        with self.lock:
            w = self.get(wid)
            if self._busy(w):
                raise Error('A refresh is already running for this board card', 409)
            if w.get('comparison') or w.get('portfolio'):
                request = dict(mode='nl', question=w['question'])
                if w.get('targets'):
                    request['targets'] = w['targets']
                started = self.ai.auto_query(request)
                rid = started['run_id']
            elif w['refresh']['strategy'] == 'ai' and w.get('question'):
                started = self.ai.auto_query(dict(mode='nl', question=w['question'], **{k: v for k, v in w['route'].items() if v}))
                rid = started['run_id']
            else:
                run = self.queries.submit(dict(w['route'], sql=w['sql'], title=w['title'], execution_confirmed=True))
                rid = run['id']
            w.update(last_run_id=rid, last_status='queued', last_run_at=now(), updated_at=now())
            self.store.save('dashboard', w)
            return dict(run_id=rid, status='queued')

    def result(self, wid):
        w = self.get(wid)
        if not w.get('last_run_id'):
            return dict(state='empty')
        run = self.store.record(w['last_run_id'], 'run')
        exec_run = self._exec_run(run)
        state = exec_run.get('state')
        if state != 'completed':
            return dict(state=state, error=exec_run.get('error') or run.get('error'), run_id=exec_run['id'])
        out = self.queries.preview(exec_run['id'])
        out.update(state='completed', run_id=exec_run['id'], finished_at=exec_run.get('finished_at'), title=w['title'], viz=w['viz'])
        out['analysis'] = exec_run.get('analysis') or run.get('analysis')
        out['analysis_pending'] = run['id'] != exec_run['id'] and (run.get('state') or run.get('status')) in ('queued','running')
        return out

    def tick(self):
        """Scheduler entry: fire due daily refreshes once per due window."""
        now_local = datetime.now().astimezone()
        for w in self.store.records('dashboard'):
            if w['refresh']['mode'] != 'daily' or not w.get('next_run_at'):
                continue
            try:
                due = datetime.fromisoformat(w['next_run_at'])
            except ValueError:
                continue
            if due > now_local or self._busy(w):
                continue
            try:
                self.refresh(w['id'])
            except Error:
                pass
            with self.lock:
                cur = self.get(w['id'])
                cur['next_run_at'] = _next_daily(cur['refresh']['time'], now_local)
                self.store.save('dashboard', cur)


def start_scheduler(dashboards, interval=20):
    def loop():
        while True:
            time.sleep(interval)
            try:
                dashboards.tick()
            except Exception:
                pass
    t = threading.Thread(target=loop, daemon=True)
    t.start()
    return t
