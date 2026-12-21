import type {Trade} from "./model";
export type Row={label:string;value:number;detail:string}
export type Outcome={side:string;exit:string;net:number;loss_sum:number;trades:number;losses:number}
export type Month={month:string;closed_trades:number;net_realized_pnl:number;bars?:number}
export type Evidence={diagnosis?:{notes?:string[];rules?:{side:string;rule:number;before:number;removed:number;remaining:number}[];outcomes?:Outcome[]};ledger_audit?:{status:string;trades:number;fees:number};sample_plan?:{message:string};signal_diagnostics?:{rules?:{side:string;rule_number:number;passed_cumulatively:number}[];signal_bars_with_next_open:number}};
export function exampleData(trades:Trade[]){
 const buckets=new Map<string,Outcome>(), dates=new Map<string,Month>();
 for (const trade of trades){
  const [, ,date,,,,,net,,exit]=trade;
  const month=date.slice(0,7);
  const x=buckets.get(exit)??{side:"long",exit,net:0,loss_sum:0,trades:0,losses:0};
  x.trades++; x.net+=net; if(net<0){x.losses++;x.loss_sum+=net}
  buckets.set(exit,x);
  const m=dates.get(month)??{month,closed_trades:0,net_realized_pnl:0};
  m.closed_trades++;m.net_realized_pnl+=net;dates.set(month,m)
 }
 return {outcomes:[...buckets.values()],months:[...dates.values()]}
}
export function ruleBars(m:Evidence){
 if(Array.isArray(m.diagnosis?.rules))return m.diagnosis.rules;
 const d=m.signal_diagnostics, before=new Map<string,number>();
 if(!Array.isArray(d?.rules))return [];
 return d.rules.map(x=>{
  const n=before.get(x.side)??d.signal_bars_with_next_open;
  before.set(x.side,x.passed_cumulatively);
  return {side:x.side,rule:x.rule_number,before:n,remaining:x.passed_cumulatively,removed:n-x.passed_cumulatively}
 })
}
export const finite=(v:unknown):v is number=>typeof v==="number"&&Number.isFinite(v);
export const pct=(n:number,d:number)=>d>0?Math.max(0,Math.min(100,n*100/d)):0;
