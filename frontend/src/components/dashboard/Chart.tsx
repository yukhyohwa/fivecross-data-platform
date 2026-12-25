const COLORS = ['#4263eb', '#f76707', '#2f9e44', '#ae3ec9'];
const W = 400, H = 200, LEFT = 64, RIGHT = 14, TOP = 12, BOTTOM = 40;

export type BoardViz = {type: string; x: string; y: string[]; columns?: string[]; group?: string; y_label?: string};
type Props = {viz: BoardViz; columns: string[]; rows: string[][]};

export function visibleColumns(viz: BoardViz, columns: string[]) {
  const selected = columns.filter(c => viz.columns?.includes(c));
  return selected.length ? selected : columns;
}

function numberValue(value?: string) {
  const numeric = value?.trim() ? Number(value) : NaN;
  return Number.isFinite(numeric) ? numeric : null;
}

function seriesColor(index: number) {
  return COLORS[index] || `hsl(${index * 137.5 % 360} 58% 44%)`;
}

export default function Chart({viz, columns, rows}: Props) {
  if (!rows.length) return <p className="muted board-state">结果为空（0 行）。</p>;
  if (viz.type === 'table' || !viz.x || !viz.y?.length) {
    const shown = visibleColumns(viz, columns);
    const indices = shown.map(c => columns.indexOf(c));
    return <div className="table-scroll board-table"><table><thead><tr>{shown.map((c, i) => <th key={i}>{c}</th>)}</tr></thead>
      <tbody>{rows.slice(0, 50).map((r, i) => <tr key={i}>{indices.map(j => <td key={j}>{r[j] ?? 'NULL'}</td>)}</tr>)}</tbody></table></div>;
  }
  const x = columns.indexOf(viz.x);
  const metrics = viz.y.map(label => ({label, index: columns.indexOf(label)}));
  const group = viz.type !== 'pie' && viz.group ? columns.indexOf(viz.group) : -1;
  if (x < 0 || metrics.some(m => m.index < 0) || (viz.type !== 'pie' && viz.group && group < 0)) {
    return <p className="muted board-state">结果字段已变化，请在设置里重新选择。</p>;
  }
  if (viz.type === 'pie') {
    const data = rows.flatMap(row => {
      const value = numberValue(row[metrics[0].index]);
      return value === null ? [] : [{label: row[x] || '空值', value}];
    });
    return <Pie data={data}/>;
  }
  let labels = rows.map(row => row[x] || '');
  let series = metrics.map(metric => ({label: metric.label, values: rows.map(row => numberValue(row[metric.index]))}));
  if (group >= 0) {
    const groups = new Map<string, Map<string, string[]>>();
    for (const row of rows) {
      const key = row[group] || '';
      const items = groups.get(key) ?? new Map<string, string[]>();
      if (items.has(row[x] || '')) return <p className="muted board-state">同一横轴与分组有多行。请在查询中先汇总到每组一行。</p>;
      items.set(row[x] || '', row);
      groups.set(key, items);
    }
    labels = [...new Set(labels)];
    series = [...groups].flatMap(([key, items]) => metrics.map(metric => ({
      label: metrics.length > 1 ? `${key || '空分组'} · ${metric.label}` : key || '空分组',
      values: labels.map(label => numberValue(items.get(label)?.[metric.index])),
    })));
  }
  const values = series.flatMap(item => item.values.filter((value): value is number => value !== null));
  if (!values.length) return <p className="muted board-state">所选指标没有数值。</p>;
  const min = Math.min(0, ...values);
  const max = Math.max(0, ...values);
  const high = min === max ? 1 : max;
  const width = W - LEFT - RIGHT;
  const slot = width / labels.length;
  const floor = H - BOTTOM;
  const px = (i: number) => LEFT + slot * (i + .5);
  const py = (value: number) => floor - (value - min) / (high - min) * (floor - TOP);
  const number = new Intl.NumberFormat('zh-CN', {notation: 'compact', maximumFractionDigits: 2});
  const labelEvery = Math.max(1, Math.ceil(labels.length / 6));
  const barWidth = slot * .82 / series.length;
  const yLabel = viz.y_label || (metrics.length === 1 ? metrics[0].label : '指标值');
  return <div className="board-chart">
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${viz.type === 'line' ? '折线图' : '柱状图'}，横轴 ${viz.x}，纵轴 ${yLabel}`}>
      <line x1={LEFT} y1={py(0)} x2={W-RIGHT} y2={py(0)} stroke="currentColor" strokeOpacity=".25"/>
      <line x1={LEFT} y1={TOP} x2={LEFT} y2={floor} stroke="currentColor" strokeOpacity=".25"/>
      {[...new Set([min, 0, high])].map(n => <text key={n} x={LEFT-5} y={py(n)+3} fontSize="9"
        textAnchor="end" fill="currentColor" opacity=".7">{number.format(n)}</text>)}
      <text x={14} y={(TOP+floor)/2} transform={`rotate(-90 14 ${(TOP+floor)/2})`}
        textAnchor="middle" fontSize="10" fill="currentColor">{yLabel}</text>
      <text x={LEFT+width/2} y={H-6} textAnchor="middle" fontSize="10" fill="currentColor">{viz.x}</text>
      {series.map((item, s) => item.values.map((value, i) => {
        if (value === null) return null;
        const tooltip = <title>{`${labels[i] || '空值'} · ${item.label}: ${value}`}</title>;
        if (viz.type === 'bar') return <rect key={`${s}-${i}`} x={px(i)-barWidth*series.length/2+s*barWidth} y={Math.min(py(0),py(value))}
          width={barWidth*.9} height={Math.abs(py(value)-py(0))} fill={seriesColor(s)}>{tooltip}</rect>;
        const previous = item.values[i-1];
        return <g key={`${s}-${i}`}>{previous != null && <line x1={px(i-1)} y1={py(previous)} x2={px(i)} y2={py(value)}
          stroke={seriesColor(s)} strokeWidth="1.8"/>}<circle cx={px(i)} cy={py(value)} r="2" fill={seriesColor(s)}>{tooltip}</circle></g>;
      }))}
      {labels.map((label, i) => i%labelEvery === 0 && <text key={i} x={px(i)} y={floor+13} fontSize="8" textAnchor="middle" fill="currentColor">
        <title>{label}</title>{/^\d{4}-\d{2}-\d{2}$/.test(label) ? label.slice(5) : label.length > 8 ? `${label.slice(0,7)}…` : label}</text>)}
    </svg>
    <div className="board-legend">{series.map((item, s) => <span key={s}><i style={{background: seriesColor(s)}}/>{item.label}</span>)}</div>
  </div>;
}

function Pie({data}: {data: {label: string; value: number}[]}) {
  const total = data.reduce((sum, d) => sum + d.value, 0);
  if (!total || data.some(d => d.value < 0)) return <p className="muted board-state">饼图需要非负指标，且合计大于 0。</p>;
  let angle = -Math.PI / 2;
  const cx = W / 2, cy = H / 2, r = H / 2 - 18;
  const slices = data.map((d, i) => {
    const share = d.value / total;
    if (!share) return null;
    const title = <title>{`${d.label}: ${d.value} (${(share * 100).toFixed(1)}%)`}</title>;
    if (share === 1) return <circle key={i} cx={cx} cy={cy} r={r} fill={seriesColor(i)}>{title}</circle>;
    const start = angle;
    angle += share * Math.PI * 2;
    const x1 = cx + r * Math.cos(start), y1 = cy + r * Math.sin(start);
    const x2 = cx + r * Math.cos(angle), y2 = cy + r * Math.sin(angle);
    return <path key={i} d={`M ${cx} ${cy} L ${x1} ${y1} A ${r} ${r} 0 ${share > .5 ? 1 : 0} 1 ${x2} ${y2} Z`}
      fill={seriesColor(i)} opacity=".88">{title}</path>;
  });
  return <div className="board-chart">
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="饼图">{slices}</svg>
    <div className="board-legend">{data.slice(0,8).map((d, i) => <span key={i}><i style={{background: seriesColor(i)}}/>{d.label}</span>)}</div>
  </div>;
}
