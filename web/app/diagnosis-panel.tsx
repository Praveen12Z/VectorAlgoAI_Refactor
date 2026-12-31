import {EvidencePanel} from "./evidence-panel";
import {diagnose,units} from "./diagnosis";
export function Diagnosis({metrics,period}:{metrics:Record<string,unknown>;period:string}){
 const {net,average,months,blocked,findings}=diagnose(metrics);
 const d=metrics.signal_diagnostics as Record<string,unknown>|undefined;
 const count=(v:unknown)=>typeof v==="number"&&Number.isFinite(v)?v:"—";
 const cards=[
  ["Net P&L",units(net)],["Trading costs",units(metrics.total_trading_cost)],
  ["Average per trade",units(average)],["Win rate",typeof metrics.win_rate_pct==="number"&&metrics.num_trades!==0?units(metrics.win_rate_pct)+"%":"—"]
 ];
 return <>
 <div className="kpis">{cards.map(([label,value])=><section className="kpi" key={label}><span>{label}</span><b style={{overflowWrap:"anywhere"}}>{value}</b></section>)}</div>
 <section className="vaDiagnosis">
 <h2>What happened · {period}</h2>
 <p>Closed trades in account units. {metrics.costs_included===false?"Costs excluded.":metrics.costs_included===true?"Net results include modeled costs.":""} {net===null?"A matching monthly ledger was unavailable.":""}</p>
 {findings.length?<ul>{findings.slice(0,2).map(s=><li key={s}>{s}</li>)}</ul>:<p>No warning from these checks. Review later data and drawdown before drawing conclusions.</p>}
 {findings.length>2&&<details><summary>More findings ({findings.length-2})</summary><ul>{findings.slice(2).map(s=><li key={s}>{s}</li>)}</ul></details>}
 <details><summary>How signals became trades</summary>
 {d&&typeof d.qualifying_signal_bars==="number"?<>
 <div className="vaCounts">{[["Bars",d.bars_loaded],["Qualifying signals",d.qualifying_signal_bars],["Entries",d.entries_executed],["Closed trades",metrics.num_trades]].map(([label,v])=><div key={String(label)}>{String(label)}<strong>{count(v)}</strong></div>)}</div>
 <p>Signals count completed bars with a following bar available. Several bars can describe the same setup.</p>
 {blocked.length>0&&<div className="vaBlocks">{blocked.map(x=><span key={x.label}>{x.label} <b>{x.count}</b></span>)}</div>}
 </>:<p>Signal counts were not saved for this period.</p>}
 </details>
 <details><summary>Exit reasons, monthly results and signal filters</summary><EvidencePanel data={metrics} months={months}/></details>
 <details><summary>Monthly activity · {months.length?months.length+(months.length===1?" month":" months"):"unavailable"}</summary>
 {months.length?<><p>First and last months may be partial. A month without bars has no price evidence.</p>
 <div className="scroll" tabIndex={0} role="region" aria-label="Results table, scroll horizontally for more columns"><table><thead><tr>{["Month","Bars","Entries","Closed","Net P&L"].map(s=><th key={s}>{s}</th>)}</tr></thead>
 <tbody>{months.map((x,i)=><tr key={i}><td>{x.month}</td><td>{x.bars}</td><td>{x.entries}</td><td>{x.closed_trades}</td><td>{x.bars?units(x.net_realized_pnl):"—"}</td></tr>)}</tbody></table></div></>:<p>This result has no monthly breakdown.</p>}
 </details></section></>;
}
