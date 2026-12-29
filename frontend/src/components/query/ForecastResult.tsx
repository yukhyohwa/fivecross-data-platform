const number=new Intl.NumberFormat('zh-CN',{maximumFractionDigits:4});
const usd=(value:number)=>`US$ ${number.format(value)}`;
const percent=new Intl.NumberFormat('zh-CN',{style:'percent',maximumFractionDigits:1});

type Forecast = {
 label:string; horizon_days:number; target_start:string; target_end:string; observed_through:string;
 population:number; cohort_count:number; history_cohorts:number; forecast:boolean;
 observed_revenue_usd:number; estimated_remaining_usd:number; forecast_ltv:number; observed_ltv:number;
 curve:{day:number;observed_ltv:number;forecast_ltv:number;observed_coverage:number}[];
 backtest:{observed_days:number;cohorts:number;mae_usd:number}[];
};

export default function ForecastResult({forecast,download}:{forecast:Forecast;download?:string}){
 return <section className="forecast-result" aria-label="LTV 结果">
  <h3>{forecast.forecast?'预计':'实测'} LTV{forecast.horizon_days} · {usd(forecast.forecast_ltv)}</h3>
  <p>注册窗口 {forecast.target_start} 至 {forecast.target_end} · 实测截至 {forecast.observed_through}</p>
  <p>{number.format(forecast.population)} 个新增主体 · {forecast.cohort_count} 个注册日 · {forecast.label}（{forecast.history_cohorts} 个历史注册日）</p>
  <p>实测收入 {usd(forecast.observed_revenue_usd)} · 预计剩余收入 {usd(forecast.estimated_remaining_usd)}</p>
  <details>
   <summary>每日累计 LTV 与实测覆盖率</summary>
   <div className="table-scroll">
    <table><thead><tr><th>日龄</th><th>已观察累计贡献</th><th>预计累计 LTV</th><th>当日实测覆盖</th></tr></thead>
     <tbody>{forecast.curve.map(row=><tr key={row.day}><th scope="row">D{row.day}</th><td>{usd(row.observed_ltv)}</td><td>{usd(row.forecast_ltv)}</td><td>{percent.format(row.observed_coverage)}</td></tr>)}</tbody>
    </table>
   </div>
  </details>
  {forecast.backtest.length>0&&<details><summary>历史回测</summary>
   <ul>{forecast.backtest.map(row=><li key={row.observed_days}>观察 {row.observed_days} 天 · {row.cohorts} 个历史注册日 · 平均绝对误差 {usd(row.mae_usd)}</li>)}</ul>
  </details>}
  {download&&<p><a href={download}>下载预测输入明细 CSV</a></p>}
 </section>;
}
