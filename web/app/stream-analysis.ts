export type Candle={baseline?:[number[],number];daySeed?:[number,number];time:string;ohlc:[number,number,number,number];events:string[];zones:Record<string,[number,number]>;forming?:boolean};
type Zone={name:string;born:number;lo:number;hi:number};
export const seconds:Record<string,number>={"1m":60,"5m":300,"15m":900,"1h":3600,"1d":86400};

// Mirror api/price_action.py on exchange candles. The newest bar is provisional.
export function analyzeFeed(data:number[][],mode:string):Candle[]{
 if(!Array.isArray(data)||data.length<21||data.length>500)throw Error("Missing history");
 const sorted=data.slice().sort((a,b)=>a[0]-b[0]);
 const bars=sorted.map(([t,l,h,o,c],i)=>{
  if(![t,l,h,o,c].every(Number.isFinite)||l<=0||l>Math.min(o,c)||h<Math.max(o,c)||!Number.isInteger(t)||t===sorted[i-1]?.[0])throw Error("Invalid candle");
  return {t,l,h,o,c,body:Math.abs(c-o),span:h-l,up:c>o,down:c<o};
 });
 let atr=0,active:Zone[]=[];
 const previous:Record<string,number>={};
 const strict=mode==="strict";
 return bars.map(({t,l,h,o,c,body,span,up,down},i)=>{
  const row:Candle={time:new Date(t*1000).toISOString(),ohlc:[o,h,l,c],events:[],zones:{}};
  const p=bars[i-1],q=bars[i-2],a=atr;
  const tr=p?Math.max(span,Math.abs(h-p.c),Math.abs(l-p.c)):span;
  atr=i<14?atr+tr/14:(atr*13+tr)/14;
  const forming=i===bars.length-1;
  if(forming)row.forming=true;
  const emit=(name:string,when=true)=>{if(when&&!forming&&!row.events.includes(name))row.events.push(name)};
  const top=h-Math.max(o,c),bottom=Math.min(o,c)-l;
  if(p){
   emit("bullish engulfing",up&&p.down&&o<=p.c&&c>=p.o);
   emit("bearish engulfing",down&&p.up&&o>=p.c&&c<=p.o);
   emit("inside bar",h<p.h&&l>p.l);
   emit("outside bar",h>p.h&&l<p.l);
   if(i>=4&&body>.1*span){
    emit("hammer",bottom>=2*body&&top<=.1*span&&p.c<bars[i-4].c);
    emit("shooting star",top>=2*body&&bottom<=.1*span&&p.c>bars[i-4].c);
   }
  }
  emit("doji",span>0&&body<=.1*span);
  emit("bullish pin",up&&bottom>=.6*span&&top<=.15*span);
  emit("bearish pin",down&&top>=.6*span&&bottom<=.15*span);
  if(q){
   const mid=(q.o+q.c)/2;
   if(q.body>.55*q.span&&p.span>0&&p.body<=.3*p.span){
    emit("morning star",q.down&&up&&c>mid&&Math.max(p.c,p.o)<mid);
    emit("evening star",q.up&&down&&c<mid&&Math.min(p.c,p.o)>mid);
   }
   emit("three bullish bars",up&&p.up&&q.up&&c>p.c&&p.c>q.c);
   emit("three bearish bars",down&&p.down&&q.down&&c<p.c&&p.c<q.c);
  }
  const best:Record<string,number>={};
  active=active.filter(({name,born,lo,hi})=>{
   const fresh=name==="demand"||name==="supply",floor=name==="demand"||name==="support";
   if(i-born>(strict&&fresh?20:50))return false;
   const hit=l<=hi&&h>=lo,broken=floor?c<lo:c>hi,reject=hit&&(floor?c>hi:c<lo);
   const rank=(forming?0:reject?2:hit?1:0);
   if(rank>=(best[name]??-1)){best[name]=rank;row.zones[name]=[lo,hi]}
   emit(name+" touch",hit);emit(name+" rejection",reject);
   if(!fresh){
    emit(floor?"break down":"break up",broken);
    emit(floor?"sweep low":"sweep high",floor?l<lo&&c>hi:h>hi&&c<lo);
   }
   return !broken&&!(fresh&&hit);
  });
  if(i<14||!a||forming)return row;
  function add(name:string,lo:number,hi:number){
   const same=active.filter(z=>z.name===name);
   if(same.length>=(!strict&&["demand","supply"].includes(name)?3:1))active.splice(active.indexOf(same[0]),1);
   active.push({name,born:i,lo,hi});emit(name+" formed");
  }
  const base=bars.slice(i-3,i),lo=Math.min(...base.map(b=>b.l)),hi=Math.max(...base.map(b=>b.h));
  if(hi-lo<=(strict?1:1.25)*a){
   const d=(strict?1.5:mode==="early"?.5:1)*a;
   if(c>=hi+d)add("demand",lo,hi);
   if(c<=lo-d)add("supply",lo,hi);
  }
  for(const key of ["l","h"] as const){
   const pivot=q[key],floor=key==="l";
   if(![i-4,i-3,i-1,i].every(j=>floor?bars[j].l>pivot:bars[j].h<pivot))continue;
   if(previous[key]!==undefined&&previous[key]!==pivot)emit((pivot>previous[key]?"higher ":"lower ")+(floor?"low":"high"));
   previous[key]=pivot;
   if(floor)add("support",pivot,pivot+.25*a);else add("resistance",pivot-.25*a,pivot);
  }
  return row;
 });
}

// A tick can update the current bucket only. Only a fresh history response
// can confirm a close, advance a zone or fill in a gap after reconnection.
export function updateTick(rows:Candle[]|undefined,ms:number,price:number,period:number){
 const last=rows?.at(-1);
 if(!rows||!last?.forming||!Number.isFinite(price)||price<=0||!Number.isFinite(ms))return rows;
 const age=ms-Date.parse(last.time);
 if(age<0||age>=period*1000)return rows;
 const [o,h,l]=last.ohlc;
 const next=rows.slice();
 next[next.length-1]={...last,ohlc:[o,Math.max(h,price),Math.min(l,price),price]};
 return next;
}
