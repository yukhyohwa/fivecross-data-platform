"""Saved queries pinned to the dashboard board, with viz + refresh policy.

Manual and scheduled data refreshes re-execute the saved SQL. Model calls are
reserved for explicit adjustments and result interpretation.
"""
import re
import threading
import time
import uuid
from datetime import datetime, timedelta

from .conversation import pending_clarification
from .core import Error, now

VIZ_TYPES = ('line', 'bar', 'pie', 'table')
ROUTE_FIELDS = ('source', 'region', 'project', 'game', 'version', 'category', 'asset_id', 'sqlite_table', 'worksheet')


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
        items=sorted(self.store.records('dashboard'),key=lambda w:(w.get('created_at',''),w['id']),reverse=True)
        for widget in items:
            widget['refresh']['strategy']='sql'
        items.sort(key=lambda w:(not w.get('pinned',False),w.get('layout_order',0)))
        return dict(items=items)

    def layout(self, wid, d):
        with self.lock:
            widget=self.get(wid)
            size=d.get('size',widget.get('size','medium'))
            pinned=d.get('pinned',widget.get('pinned',False))
            move=d.get('move')
            if size not in ('medium','large') or type(pinned) is not bool or move not in (None,'earlier','later'):
                raise Error('无效的看板布局设置。')
            items=self.list()['items']
            group=[w for w in items if w['id']!=wid and bool(w.get('pinned'))==pinned]
            old_pinned=bool(widget.get('pinned'))
            if old_pinned!=pinned:
                if move:
                    raise Error('请分别提交移动和置顶操作。')
                index=0
            else:
                ids=[w['id'] for w in items if bool(w.get('pinned'))==pinned]
                index=ids.index(wid)
                index=max(0,min(len(group),index+{'earlier':-1,'later':1,None:0}[move]))
            group.insert(index,widget)
            with self.store.db() as db:
                db.executemany("UPDATE records SET body=json_set(body,'$.layout_order',?) WHERE type='dashboard' AND id=?",
                               [(order,item['id']) for order,item in enumerate(group)])
                db.execute("UPDATE records SET body=json_set(body,'$.size',?,'$.pinned',json(?)) WHERE type='dashboard' AND id=?",
                           (size,'true' if pinned else 'false',wid))
            return self.list()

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
            # originating NL question for explicit adjustments and interpretation.
            for r in self.store.records('run'):
                if r.get('query_run_id') == exec_run['id'] and r.get('question'):
                    question = r['question']
                    break
        obj = dict(
            id=uuid.uuid4().hex,
            title=self.store.text_field(d, 'title', False) or run.get('title') or 'Saved query',
            question=question,
            sql=exec_run.get('sql',''),
            route=route,
            viz=self._viz(viz, preview['columns']),
            refresh=self._refresh(refresh),
            source_run_id=run['id'],
            last_run_id=exec_run['id'],
            last_status='completed',
            created_at=now(), updated_at=now(),
        )
        if exec_run.get('portfolio'):
            obj['portfolio'] = True
        if exec_run.get('comparison_results'):
            obj['comparison'] = True
            obj['targets'] = [{key: target[key] for key in ('game','version','edition','source','region','project','asset_id','worksheet','sqlite_table')
                               if target.get(key) and (key != 'project' or target.get('inferred'))}
                              for target in exec_run.get('route',{}).get('targets',[])]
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
        out = dict(type=viz['type'], x=x, y=y[:4])
        if viz['type'] in ('line', 'bar'):
            group = self.store.text_field(viz, 'group', False)
            if group:
                if group not in columns or group == x or group in y:
                    raise Error('分组字段必须是结果中未用于横轴或指标的列。')
                out['group'] = group
            label = self.store.text_field(viz, 'y_label', False)
            if len(label) > 60:
                raise Error('纵轴标题最多 60 字。')
            if label:
                out['y_label'] = label
        if viz['type'] == 'table' and 'columns' in viz:
            selected = viz['columns']
            if not isinstance(selected, list) or not selected or any(c not in columns for c in selected):
                raise Error('请选择结果中至少一个有效的显示字段。')
            out['columns'] = [c for c in columns if c in selected]
        return out

    def _refresh(self, refresh):
        if not isinstance(refresh, dict):
            raise Error('refresh must be an object')
        mode = refresh.get('mode', 'manual')
        if mode not in ('manual', 'daily'):
            raise Error('refresh.mode must be manual or daily')
        tm = refresh.get('time', '09:00')
        if not isinstance(tm, str) or not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', tm):
            raise Error('refresh.time must be HH:MM')
        return dict(mode=mode, time=tm, strategy='sql')

    def get(self, wid):
        with self.lock:
            w = self.store.record(wid, 'dashboard')
            w['refresh']['strategy']='sql'
            if w.get('adjustment'):
                self._finish_adjustment(w)
            return w

    def _finish_adjustment(self, w):
        adjustment = w['adjustment']
        if adjustment.get('state') == 'failed':
            return
        run = self.store.record(adjustment['run_id'], 'run')
        state = run.get('state') or run.get('status')
        if state in ('queued', 'running'):
            return
        if state == 'completed':
            exec_run = self._exec_run(run)
            if exec_run.get('state') == 'completed':
                columns = self.queries.preview(exec_run['id'])['columns']
                try:
                    self._viz(w['viz'], columns)
                except Error:
                    if w['viz']['type']=='table':
                        w['viz'] = dict(type='table', x='', y=[])
                    else:
                        w['viz'] = _default_viz(columns)
                sql_adjustment=adjustment.get('kind')=='sql'
                w.update(question=w['question'] if sql_adjustment else adjustment['question'], sql=exec_run.get('sql', ''),
                         last_run_id=run['id'], last_status='completed', last_run_at=now())
                del w['adjustment']
                w['updated_at'] = now()
                self.store.save('dashboard', w)
                return
        adjustment.update(state='failed', error=pending_clarification(run) or run.get('error') or '新问题未取得结果。')
        w['updated_at'] = now()
        self.store.save('dashboard', w)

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
                w['refresh'] = self._refresh(d['refresh'])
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
        adjustment = w.get('adjustment') or {}
        run_id = (adjustment.get('run_id') if adjustment.get('state') == 'queued' else None) or w.get('last_run_id')
        if not run_id:
            return False
        try:
            r = self.store.record(run_id, 'run')
        except Error:
            return False
        return r.get('state') in ('queued', 'running') or r.get('status') in ('queued', 'running')

    def _ask(self, w, question):
        request = dict(mode='nl', question=question)
        if w.get('comparison') or w.get('portfolio'):
            if w.get('targets'):
                request['targets'] = w['targets']
        else:
            request.update({k: v for k, v in w['route'].items() if v and (k,v)!=('category','other')})
            sql = w.get('sql')
            if w.get('last_run_id'):
                try:
                    last = self.store.record(w['last_run_id'], 'run')
                    executed = self._exec_run(last)
                    if executed['state'] == 'completed':
                        sql = executed.get('sql') or sql
                except Error as exc:
                    if exc.status != 404:
                        raise
            if sql:
                request['_validated_report_sql'] = sql
        return self.ai.auto_query(request)['run_id']

    def adjust(self, wid, d):
        if ('sql' in d)==('question' in d):
            raise Error('请提交一条 SQL 或一个查询问题。')
        with self.lock:
            w = self.get(wid)
            if self._busy(w):
                raise Error('这份报表正在取数，请稍后再调整。', 409)
            if 'sql' in d:
                if not w.get('sql') or w.get('comparison') or w.get('portfolio'):
                    raise Error('这份报表没有一条可直接编辑的 SQL。',409)
                if 'base_run_id' in d and d['base_run_id']!=w.get('last_run_id'):
                    raise Error('报表已更新，请重新打开 SQL 编辑器。',409)
                sql=d['sql']
                if isinstance(sql,str) and sql.strip()==w['sql'].strip():
                    raise Error('请先修改 SQL。')
                run=self.queries.submit(dict(w['route'],sql=sql,title=w['title'],execution_confirmed=True))
                rid=run['id']
                adjustment=dict(kind='sql',sql=run['sql'])
            else:
                question=self.store.text_field(d,'question')
                if not w.get('question'):
                    raise Error('这份报表尚未保存自然语言问题，请使用调整 SQL。',409)
                if question==w['question']:
                    raise Error('请先修改查询问题。')
                rid=self._ask(w,question)
                adjustment=dict(kind='ai',question=question)
            w.update(adjustment=dict(adjustment,run_id=rid,state='queued'),updated_at=now())
            self.store.save('dashboard', w)
            return dict(run_id=rid, status='queued')

    def suggest_sql(self, wid, d):
        instruction=self.store.text_field(d,'instruction')
        if len(instruction)>2000:
            raise Error('调整提示词最多 2000 字。')
        with self.lock:
            w=self.get(wid)
            if not w.get('sql') or w.get('comparison') or w.get('portfolio'):
                raise Error('这份报表没有一条可直接编辑的 SQL。',409)
            if d.get('base_run_id')!=w.get('last_run_id'):
                raise Error('报表已更新，请重新打开 SQL 编辑器。',409)
            sql=d.get('sql',w['sql'])
        return self.ai.suggest_sql_edits(sql,instruction,w['route'])

    def refresh(self, wid):
        with self.lock:
            w = self.get(wid)
            if self._busy(w):
                raise Error('A refresh is already running for this board card', 409)
            if not w.get('sql') or w.get('comparison') or w.get('portfolio'):
                raise Error('这份报表没有可直接重跑的单条 SQL。请使用 AI 调整查询重新取数。',409)
            run = self.queries.submit(dict(w['route'], sql=w['sql'], title=w['title'], execution_confirmed=True))
            rid = run['id']
            w.update(last_run_id=rid, last_status='queued', last_run_at=now(), updated_at=now())
            self.store.save('dashboard', w)
            return dict(run_id=rid, status='queued')

    def result(self, wid):
        w = self.get(wid)
        info = dict(question=w['question'], sql=w.get('sql',''), sql_base_run_id=w.get('last_run_id'),
                    refresh_strategy=w['refresh']['strategy'], adjustment=w.get('adjustment'))
        if not w.get('last_run_id'):
            return dict(state='empty', **info)
        run = self.store.record(w['last_run_id'], 'run')
        exec_run = self._exec_run(run)
        state = exec_run.get('state')
        if state != 'completed':
            return dict(state=state, error=exec_run.get('error') or pending_clarification(run), run_id=exec_run['id'], **info)
        out = self.queries.preview(exec_run['id'])
        out.update(state='completed', run_id=exec_run['id'], finished_at=exec_run.get('finished_at'), title=w['title'], viz=w['viz'], **info)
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
