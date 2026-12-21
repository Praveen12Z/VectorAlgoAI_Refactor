type Month = {month:string;bars:number;entries:number;closed_trades:number;net_realized_pnl:number};
type Evidence = {
  num_trades?:number|null;profit_factor?:number|null;total_return_pct?:number|null;
  total_trading_cost?:number|null;costs_included?:boolean;
  signal_diagnostics?:Record<string,unknown>;monthly_activity?:Month[];
};
const valid=(v:unknown): v is number=>typeof v==="number"&&Number.isFinite(v);
export const units=(v:unknown)=>valid(v)?v.toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2}):"—";
const blocks=[
 ["blocked_conflicting_signals","Conflicting directions"],
 ["blocked_open_position","Already in a trade"],["blocked_cooldown","Cooldown after a stop"],
 ["blocked_session","Outside session"],["blocked_size","Below one contract"],
 ["blocked_invalid_entry_stop","Invalid stop"],["blocked_daily_trade_limit","Daily entry limit"],
 ["blocked_nonpositive_equity","No remaining equity"]
];
export function diagnose(m:Evidence={}) {
 const n=m.num_trades,d=m.signal_diagnostics;
 const months=Array.isArray(m.monthly_activity)?m.monthly_activity.filter(x=>x&&typeof x.month==="string"&&[x.entries,x.bars,x.closed_trades,x.net_realized_pnl].every(valid)):[];
 const complete=months.length>0&&months.length===m.monthly_activity?.length&&new Set(months.map(x=>x.month)).size===months.length&&months.reduce((a,x)=>a+x.closed_trades,0)===n;
 const net=complete?months.reduce((a,x)=>a+x.net_realized_pnl,0):null;
 const cost=m.total_trading_cost;
 const average=valid(net)&&valid(n)&&n>0?net/n:null;
 const blocked=blocks.flatMap(([k,label])=>{
  const count=d?.[k];return valid(count)&&count>0?[{label,count}]:[];
 }).sort((a,b)=>b.count-a.count);
 const findings:string[]=[];
 if(!valid(n))findings.push("Trade count unavailable for this period.");
 else if(n===0)findings.push(d?.qualifying_signal_bars===0?"No completed bar met the entry rules with a following bar available. Check the entry conditions and history.":"No trades closed. Review the signal and entry counts before changing the rules.");
 else if(n<30)findings.push("Only "+n+(n===1?" trade":" trades")+" closed. Collect more observations before judging this period.");
 if(m.costs_included===false)findings.push("Costs were excluded. Add broker estimates before comparing results.");
 if(valid(net)&&valid(cost)&&net<=0&&net+cost>0)findings.push("Modeled costs of "+units(cost)+" erased a gross gain of "+units(net+cost)+" account units.");
 else if(valid(net)&&valid(cost)&&net+cost<0)findings.push("The strategy lost "+units(-net-cost)+" account units before trading costs. Inspect entries and exits first.");
 if(valid(n)&&n>0&&valid(m.profit_factor)&&m.profit_factor<1.1)findings.push("Profit factor was below the 1.10 research threshold.");
 if(blocked.length)findings.push("Most frequent entry block · "+blocked[0].label+" ("+blocked[0].count+" bars).");
 return {net,average,months,blocked,findings};
}
