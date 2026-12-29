export type Bar=[string,number,number,number,number];
export type Range={high:number;low:number;warning:string;day:string};
export function utc(t:string){
 return Date.parse(/^\d{4}-\d\d-\d\d[T ]\d\d:\d\d(:\d\d(\.\d+)?)?$/.test(t)?t+"Z":t);
}
function valid([t,o,h,l,c]:Bar){
 return Number.isFinite(utc(t))&&[o,h,l,c].every(x=>Number.isFinite(x)&&x>0)&&h>=Math.max(o,c)&&l<=Math.min(o,c);
}
// Trailing observations only. Never project the final day's range back over earlier bars.
export function inspect(bars:Bar[],seed?:[number,number],baseline?:[number[],number]){
 let high=-Infinity,low=Infinity,last="",previous=baseline?.[1]??0;
 const spans:number[]=baseline?.[0].slice(-20)??[];
 return bars.map((bar,i)=>{
  const [time,,h,l]=bar,ms=utc(time);
  const day=Number.isFinite(ms)?new Date(ms).toISOString().slice(0,10):"";
  if(day!==last){high=i===0&&seed?seed[0]:-Infinity;low=i===0&&seed?seed[1]:Infinity;last=day}
  let warning="";
  if(!valid(bar))warning="Invalid OHLC or time";
  else{
   high=Math.max(high,h);low=Math.min(low,l);
   const span=h-l;
   if(spans.length===20){
    const sorted=spans.slice().sort((a,b)=>a-b);
    const typical=(sorted[9]+sorted[10])/2;
    if(typical>0&&span>6*typical)warning="Extreme range";
    if(typical>0&&Math.abs(bar[1]-previous)>6*typical)warning=warning?"Extreme range and gap":"Large opening gap";
    spans.shift();
   }
   if(!span)warning="Flat candle";
   spans.push(span);previous=bar[4];
  }
  return {day,high,low,warning};
 });
}
export function csvBars(text:string,market:string,interval:string){
 const [head,...lines]=text.trim().split(/\r?\n/);
 const cols=head.toLowerCase().split(",").map(x=>x.trim());
 const keys=["timestamp","open","high","low","close"];
 if(!lines.length||!keys.every(k=>cols.includes(k)))throw Error("Expected timestamp,open,high,low,close");
 const seen=new Set<number>();
 return lines.map(line=>{
  const cells=line.split(",").map(x=>x.trim());
  for(const [key,value] of [["market",market],["timeframe",interval]]){
   if(cols.includes(key)&&cells[cols.indexOf(key)]!==value)throw Error("Different "+key+" in comparison file.");
  }
  const [t,o,h,l,c]=keys.map(k=>cells[cols.indexOf(k)]);
  const b:Bar=[t,+o,+h,+l,+c],ms=utc(t);
  if(!/^\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d(:\d\d(\.\d+)?)?(Z|[+-]\d\d:\d\d)?)?$/.test(t)||!valid(b)||seen.has(ms))throw Error("Invalid or duplicate comparison candle.");
  seen.add(ms);return b;
 });
}
export function compare(primary:Bar[],other:Bar[],bps:number){
 const index=new Map(other.map(b=>[utc(b[0]),b]));
 let matched=0,different=0,worst=0,time="",field="",delta=0;
 for(const bar of primary){
  const second=index.get(utc(bar[0]));
  if(!second)continue;
  matched++;
  let peak=0;
  for(const j of [1,2,3,4] as const){
   const diff=Math.abs(bar[j]-second[j]),value=10000*diff/second[j];
   peak=Math.max(peak,value);
   if(value>worst){worst=value;time=bar[0];field=["","open","high","low","close"][j];delta=diff}
  }
  if(peak>bps)different++;
 }
 return {matched,different,worst,time,field,delta};
}
