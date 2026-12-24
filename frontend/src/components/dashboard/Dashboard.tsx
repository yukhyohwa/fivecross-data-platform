import {useCallback, useEffect, useState} from 'react';
import {api} from '../../services/api';
import Icon from '../layout/Icon';
import Chart from './Chart';

export type Widget = {id: string; title: string; question: string; portfolio?: boolean; viz: {type: string; x: string; y: string[]}; refresh: {mode: string; time: string; strategy: string}; next_run_at: string | null; last_run_at?: string};
const VIZ_LABEL: Record<string, string> = {line: '折线', bar: '柱状', pie: '饼图', table: '表格'};

export default function Dashboard() {
  const [items, setItems] = useState<Widget[]>([]);
  const [error, setError] = useState('');
  const load = useCallback(() => api.get('dashboards').then(d => setItems(d.items || [])).catch(e => setError(e.message)), []);
  useEffect(() => {load()}, [load]);
  const refreshAll = async () => {for (const w of items) {try {await api.post(`dashboards/${w.id}/refresh`, {})} catch { /* card shows its own error */ }} load();};
  return <section className="workspace-page dashboard-page">
    <div className="section-title"><h1>自定义报表</h1><span>{items.length} 份报表</span><button onClick={refreshAll} disabled={!items.length}><Icon name="sync" size={15}/>全部刷新</button></div>
    {error && <p role="alert">{error}</p>}
    {!items.length && <p className="empty-state">查询完成后，点击结果中的「保存为自定义报表」。</p>}
    <div className="board-grid">{items.map(w => <WidgetCard key={w.id} w={w} onChanged={load}/>)}</div>
  </section>;
}

function WidgetCard({w, onChanged}: {w: Widget; onChanged: () => void}) {
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [tick, setTick] = useState(0);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({title: w.title, type: w.viz.type, x: w.viz.x, y: w.viz.y, mode: w.refresh.mode, time: w.refresh.time, strategy: w.refresh.strategy});
  useEffect(() => {
    let active = true; let timer: ReturnType<typeof setTimeout>;
    const loop = async () => {
      try {
        const r = await api.get(`dashboards/${w.id}/result`);
        if (!active) return;
        setResult(r); setError('');
        if (['queued', 'running'].includes(r.state)) timer = setTimeout(loop, 2500);
      } catch (e: any) {if (active) setError(e.message)}
    };
    loop();
    return () => {active = false; clearTimeout(timer)};
  }, [w.id, tick]);
  const refresh = async () => {setBusy(true); try {await api.post(`dashboards/${w.id}/refresh`, {}); setTick(t => t + 1)} catch (e: any) {setError(e.message)} finally {setBusy(false)}};
  const save = async () => {
    setBusy(true);
    try {
      await api.post(`dashboards/${w.id}/update`, {title: form.title, viz: {type: form.type, x: form.x, y: form.y}, refresh: {mode: form.mode, time: form.time, strategy: form.strategy}});
      setOpen(false); onChanged(); setTick(t => t + 1);
    } catch (e: any) {setError(e.message)} finally {setBusy(false)}
  };
  const remove = async () => {if (!confirm(`移除报表「${w.title}」？`)) return; await api.post(`dashboards/${w.id}/delete`, {}); onChanged();};
  const columns: string[] = result?.columns || [];
  const toggleY = (c: string) => setForm(f => ({...f, y: f.y.includes(c) ? f.y.filter(x => x !== c) : [...f.y, c].slice(0, 4)}));
  return <article className="panel board-card">
    <div className="board-head">
      <b>{w.title}</b>
      <span className="badge">{VIZ_LABEL[w.viz.type] || w.viz.type}</span>
      <span className="board-actions">
        <button onClick={refresh} disabled={busy} aria-label={`刷新 ${w.title}`}><Icon name="sync" size={14}/>{busy ? '刷新中' : '刷新'}</button>
        <button onClick={() => setOpen(o => !o)} aria-label={`设置 ${w.title}`}>设置</button>
        <button onClick={remove} aria-label={`删除 ${w.title}`}>删除</button>
      </span>
    </div>
    <p className="board-meta">
      {w.refresh.mode === 'daily' ? `每天 ${w.refresh.time} 自动刷新` : '手动刷新'}
      {' · '}{w.portfolio ? '按跨项目月报规则刷新' : w.refresh.strategy === 'ai' ? '重问模型（窗口随当天滚动）' : '重跑已保存 SQL'}
      {result?.finished_at && <> · 更新于 {String(result.finished_at).slice(0, 16).replace('T', ' ')}</>}
    </p>
    {error && <p role="alert">{error}</p>}
    {result?.state === 'completed'
      ? <Chart viz={result.viz || w.viz} columns={columns} rows={result.rows || []}/>
      : <p className="muted board-state">{result?.state === 'failed' ? `失败：${result.error || '未知错误'}` : result ? '刷新中…' : '加载中…'}</p>}
    {open && <div className="board-settings">
      <label>标题<input value={form.title} onChange={e => setForm(f => ({...f, title: e.target.value}))}/></label>
      <label>可视化<select value={form.type} onChange={e => setForm(f => ({...f, type: e.target.value}))}>{Object.entries(VIZ_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
      {form.type !== 'table' && <>
        <label>横轴 / 分类<select value={form.x} onChange={e => setForm(f => ({...f, x: e.target.value}))}>{columns.map(c => <option key={c}>{c}</option>)}</select></label>
        <fieldset className="board-y"><legend>数值列（最多 4）</legend>{columns.filter(c => c !== form.x).map(c => <label key={c}><input type="checkbox" checked={form.y.includes(c)} onChange={() => toggleY(c)}/>{c}</label>)}</fieldset>
      </>}
      <label>刷新方式<select value={form.mode} onChange={e => setForm(f => ({...f, mode: e.target.value}))}><option value="manual">手动刷新</option><option value="daily">每天定时自动刷新</option></select></label>
      {form.mode === 'daily' && <label>每天几点<input type="time" value={form.time} onChange={e => setForm(f => ({...f, time: e.target.value}))}/></label>}
      {!w.portfolio && <label>刷新逻辑<select value={form.strategy} onChange={e => setForm(f => ({...f, strategy: e.target.value}))}><option value="sql">重跑已保存 SQL（不耗模型）</option><option value="ai">重问模型（日期窗口滚动）</option></select></label>}
      <div className="toolbar"><button className="primary" onClick={save} disabled={busy}>保存设置</button><button onClick={() => setOpen(false)}>取消</button></div>
    </div>}
  </article>;
}
