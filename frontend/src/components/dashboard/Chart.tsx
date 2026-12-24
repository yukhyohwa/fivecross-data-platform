const COLORS = ['#4263eb', '#f76707', '#2f9e44', '#ae3ec9'];
const W = 340, H = 170, PAD = 26;

type Props = {viz: {type: string; x: string; y: string[]}; columns: string[]; rows: string[][]};

export default function Chart({viz, columns, rows}: Props) {
  if (!rows.length) return <p className="muted board-state">结果为空（0 行）。</p>;
  if (viz.type === 'table' || !viz.x || !viz.y?.length) {
    return <div className="table-scroll board-table"><table><thead><tr>{columns.map((c, i) => <th key={i}>{c}</th>)}</tr></thead>
      <tbody>{rows.slice(0, 50).map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j}>{v ?? 'NULL'}</td>)}</tr>)}</tbody></table></div>;
  }
  const xi = columns.indexOf(viz.x);
  const yi = viz.y.map(c => columns.indexOf(c)).filter(i => i >= 0);
  const data = rows.map(r => ({label: r[xi] ?? '', values: yi.map(i => parseFloat(r[i]) || 0)}));
  if (viz.type === 'pie') return <Pie data={data}/>;
  const max = Math.max(1, ...data.flatMap(d => d.values));
  const px = (i: number) => PAD + (i * (W - PAD * 2)) / Math.max(1, data.length - 1);
  const py = (v: number) => H - PAD - (v / max) * (H - PAD * 2);
  return <div className="board-chart">
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${viz.type} 图表`}>
      <line x1={PAD} y1={H - PAD} x2={W - PAD} y2={H - PAD} stroke="currentColor" strokeOpacity=".25"/>
      <line x1={PAD} y1={PAD / 2} x2={PAD} y2={H - PAD} stroke="currentColor" strokeOpacity=".25"/>
      <text x={PAD - 4} y={PAD / 2 + 4} fontSize="8" textAnchor="end" fill="currentColor" opacity=".6">{max}</text>
      <text x={PAD - 4} y={H - PAD} fontSize="8" textAnchor="end" fill="currentColor" opacity=".6">0</text>
      {viz.type === 'line' ? yi.map((_, s) => <polyline key={s} fill="none" stroke={COLORS[s % 4]} strokeWidth="1.8"
        points={data.map((d, i) => `${px(i)},${py(d.values[s])}`).join(' ')}/>)
        : data.map((d, i) => {
          const bw = (W - PAD * 2) / data.length / yi.length;
          return yi.map((_, s) => <rect key={`${i}-${s}`} x={PAD + i * (W - PAD * 2) / data.length + s * bw + 1} y={py(d.values[s])}
            width={Math.max(1, bw - 2)} height={H - PAD - py(d.values[s])} fill={COLORS[s % 4]} opacity=".85"/>);
        })}
      {data.map((d, i) => <text key={i} x={viz.type === 'line' ? px(i) : PAD + (i + .5) * (W - PAD * 2) / data.length} y={H - PAD + 10}
        fontSize="7" textAnchor="middle" fill="currentColor" opacity=".65">{d.label.slice(5)}</text>)}
    </svg>
    <div className="board-legend">{viz.y.map((c, s) => <span key={c}><i style={{background: COLORS[s % 4]}}/>{c}</span>)}</div>
  </div>;
}

function Pie({data}: {data: {label: string; values: number[]}[]}) {
  const total = Math.max(1e-9, data.reduce((n, d) => n + d.values[0], 0));
  let angle = -Math.PI / 2;
  const cx = W / 2, cy = H / 2, r = Math.min(W, H) / 2 - 18;
  const slices = data.map((d, i) => {
    const share = d.values[0] / total;
    const a0 = angle, a1 = angle + share * Math.PI * 2;
    angle = a1;
    const large = a1 - a0 > Math.PI ? 1 : 0;
    const path = `M ${cx} ${cy} L ${cx + r * Math.cos(a0)} ${cy + r * Math.sin(a0)} A ${r} ${r} 0 ${large} 1 ${cx + r * Math.cos(a1)} ${cy + r * Math.sin(a1)} Z`;
    return <path key={i} d={path} fill={COLORS[i % 4]} opacity=".88"><title>{`${d.label}: ${d.values[0]} (${(share * 100).toFixed(1)}%)`}</title></path>;
  });
  return <div className="board-chart">
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="饼图">{slices}</svg>
    <div className="board-legend">{data.slice(0, 8).map((d, i) => <span key={i}><i style={{background: COLORS[i % 4]}}/>{d.label}</span>)}</div>
  </div>;
}