"use client";
import {useState} from "react";
import type {Run} from "./research";
import type {Trade} from "./model";
import {units} from "./diagnosis";
import {exampleData,finite,pct,ruleBars,type Month,type Outcome,type Evidence,type Row} from "./evidence";

function Bars({rows,unit=""}:{rows:Row[];unit?:string}){
 const valid=rows.filter(x=>finite(x.value)), max=Math.max(...valid.map(x=>Math.abs(x.value)),0);
 if(!valid.length)return null;
 return <div className="ev-bars">{valid.map(({label,value,detail},i)=><div className="ev-row" key={i}>
  <span>{label}<small>{detail}</small></span>
  <div className="ev-line" aria-hidden="true"><i style={{width:pct(Math.abs(value),max)/2+"%",background:value<0?"#c54948":"#008476",...(value<0?{right:"50%"}:{left:"50%"})}}/></div>
  <b style={{color:value<0?"#ac3436":"#076b62"}}>{value>0?"+":""}{units(value)}{unit}</b>
 </div>)}</div>
}
function Exits({outcomes}:{outcomes:Outcome[]}){
 const [loss,toggle]=useState(false);
 const labels:Record<string,string>={SL:"Stop loss",TP:"Target",indicator_exit:"Indicator",holding_limit:"Holding limit",session_close:"Session close",time_exit:"End of test"};
 if(!outcomes.length)return null;
 return <div className="ev-block"><div className="ev-head"><h3>Results by exit</h3>
 <div className="ev-toggle">{["Net P&L","Losses only"].map((x,i)=><button type="button" key={x} aria-pressed={loss===!!i} onClick={()=>toggle(!!i)}>{x}</button>)}</div></div>
 <Bars rows={outcomes.map(x=>({label:x.side+" · "+(labels[x.exit]||x.exit),value:loss?x.loss_sum:x.net,detail:x.losses+" losses / "+x.trades+" trades"}))}/>
 <small>{loss?"Sum of negative trade results after costs. Winning trades are excluded.":"Account units after costs. Bars extend from zero and share one scale."}</small></div>
}
function Months({months}:{months:Month[]}){
 const years=[...new Set(months.map(m=>m.month.slice(0,4)))].sort().reverse();
 const [chosen,set]=useState(""), year=years.includes(chosen)?chosen:years[0];
 if(!year)return null;
 const current=months.filter(m=>m.month.startsWith(year)), peak=Math.max(0,...current.map(m=>Math.abs(m.net_realized_pnl)));
 return <div className="ev-block"><div className="ev-head"><h3>Monthly net P&amp;L</h3>
 <select aria-label="Results year" value={year} onChange={e=>set(e.target.value)}>{years.map(x=><option key={x}>{x}</option>)}</select></div>
 <div className="ev-calendar">{Array.from({length:12},(_,i)=>{
 const m=current.find(x=>Number(x.month.slice(5,7))===i+1), n=m?.net_realized_pnl, valid=finite(n)&&m?.bars!==0;
 const name="Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")[i];
 return <div key={i} style={valid&&n!==0?{background:"rgba("+(n>0?"0,145,128":"213,74,63")+","+(0.055+0.19*pct(Math.abs(n),peak)/100)+")"}:{}}>
 <small>{name}</small><b>{valid?units(n):"—"}</b><small>{m?.bars===0?"No bars":m?m.closed_trades+" closed":"No record"}</small></div>
 })}</div><small>By exit month in account units. Darker cells indicate larger amounts within the year.</small></div>
}
export function ExampleEvidence({trades}:{trades:Trade[]}){
 const {months,outcomes}=exampleData(trades);
 return <section className="ev" style={{marginBottom:16}}><h2>Trade breakdown</h2><Exits outcomes={outcomes}/><Months months={months}/></section>
}
export function EvidencePanel({data,months}:{data:Evidence;months:Month[]}){
 const a=data.ledger_audit, rules=ruleBars(data), d=data.diagnosis;
 return <div className="ev">
 {a?.status==="reconciled"&&<div className="ev-verified">✓ {a.trades} simulated fills reconciled · {units(a.fees)} units in costs</div>}
 {rules.length>0&&<div className="ev-block"><h3>Signal filters</h3><small>Bars remaining after each rule, in order. Long and short signals are counted separately.</small>
 {rules.map((r,i)=><div className="ev-rule" key={i}><span>{r.side} · Rule {r.rule}</span><div><i style={{width:pct(r.remaining,r.before)+"%"}}/></div><b>{r.remaining.toLocaleString("en-US")} / {r.before.toLocaleString("en-US")}</b></div>)}</div>}
 {Array.isArray(d?.notes)&&d.notes.length>0&&<p>{d.notes.filter(s=>typeof s==="string").join(" ")}</p>}
 {Array.isArray(d?.outcomes)&&<Exits outcomes={d.outcomes}/>}<Months months={months}/></div>
}
export function SampleMeters({run}:{run:Run}){
 const counts=[run.development_metrics?.num_trades,run.holdout_metrics?.num_trades];
 if(!counts.every(finite))return null;
 return <div className="ev ev-block"><h3>Evidence by period</h3>
 {counts.map((n,i)=><div className="ev-rule" key={i}><span>{i?"Holdout":"Development"}</span><div><i style={{width:pct(n,30)+"%",background:n>=30?"#008476":"#c48128"}}/></div><b>{n} / 30</b></div>)}
 <small>30 trades per period is the minimum sample check. It says nothing about profitability.</small></div>
}
export function RepairBars({run}:{run:Run}){
 const r=run.repair;
 if(!r?.trials.length||r.exploratory)return null;
 const rows=r.trials.flatMap(t=>finite(t.metrics?.total_return_pct)?[{label:t.label,detail:t.reason,value:t.metrics.total_return_pct}]:[]);
 if(!rows.length)return null;
 if(finite(run.development_metrics.total_return_pct))rows.unshift({label:"Original rules",detail:"Baseline",value:run.development_metrics.total_return_pct});
 return <div className="ev ev-block"><h3>Development returns</h3><Bars rows={rows} unit="%"/>
 {r.holdout&&<><h3>Later results</h3><Bars rows={[["Original",run.holdout_metrics],["Selected change",r.holdout],["Change at 2× costs",r.stress]].flatMap(([label,m])=>typeof m==="object"&&m&&finite(m.total_return_pct)?[{label:String(label),value:m.total_return_pct,detail:m.num_trades+" trades"}]:[])} unit="%"/></>}</div>
}
