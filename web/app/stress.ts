import type { Fill } from "./history";

// Fixed seed for reproducible conditional drawdowns. Shuffle net cash results, no resizing.
export function stress(fills:Fill[], capital:number){
 if(!Number.isFinite(capital)||capital<=0||!fills.length||fills.length>10000||!fills.every(t=>Number.isFinite(t.pnl)))return;
 let state=71731;
 const next=()=>{state=(Math.imul(1664525,state)+1013904223)>>>0;return state/4294967296};
 const values=fills.map(t=>t.pnl),drawdowns:number[]=[];
 for(let i=0;i<1000;i++){
  for(let j=values.length-1;j>0;j--){
   const k=Math.floor(next()*(j+1));
   [values[j],values[k]]=[values[k],values[j]];
  }
  let balance=capital,peak=balance,worst=0;
  for(const pnl of values){
   balance+=pnl;peak=Math.max(balance,peak);worst=Math.max(worst,100*(peak-balance)/peak);
  }
  drawdowns.push(worst);
 }
 drawdowns.sort((a,b)=>a-b);
 return {median:drawdowns[499],p95:drawdowns[949],breach:drawdowns.filter(x=>x>=10).length/10,drawdowns};
}

// Historical rolling starts overlap. This models a single phase, closed trades only.
export function challenge(fills:Fill[],capital:number,target:number,daily:number,loss:number){
 if(![capital,target,daily,loss].every(x=>Number.isFinite(x)&&x>0)||fills.length>10000)return;
 const days=new Map<string,number[]>();
 for(const t of fills){
  if(!/(?:Z|[+-]\d\d:\d\d)$/.test(t.exit_time)||!Number.isFinite(Date.parse(t.exit_time)))return;
  const day=new Date(t.exit_time).toISOString().slice(0,10);
  if(!days.has(day))days.set(day,[]);
  days.get(day)!.push(100*t.pnl/capital);
 }
 const series=Array.from(days.values());
 let reached=0,stopped=0,expired=0;
 for(let i=0;i+20<=series.length;i++){
  let net=0,done=false;
  windowLoop:for(let j=i;j<i+20;j++){
   let day=0;
   for(const delta of series[j]){
    day+=delta;net+=delta;
    if(day<=-daily||net<=-loss){stopped++;done=true;break windowLoop}
    if(net>=target){reached++;done=true;break windowLoop}
   }
  }
  if(!done)expired++;
 }
 return {reached,stopped,expired,total:reached+stopped+expired};
}
