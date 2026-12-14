"use client";
import {useState} from "react";
import type {SupabaseClient} from "@supabase/supabase-js";
import type {Idea} from "./builder";

const zones=["demand","supply","support","resistance"];
const colors=["#078576","#d24a57","#3564d4","#a059bc"];
export const eventGroups={
  "Supply & demand":zones.slice(0,2).flatMap(z=>["formed","touch","rejection"].map(e=>z+" "+e)),
  "Support & resistance":zones.slice(2).flatMap(z=>["formed","touch","rejection"].map(e=>z+" "+e)),
  "Market structure":["break up","break down","sweep high","sweep low","higher high","higher low","lower high","lower low"],
  "Candlesticks":["bullish engulfing","bearish engulfing","hammer","shooting star","doji","inside bar","outside bar","bullish pin","bearish pin","morning star","evening star","three bullish bars","three bearish bars"],
};
export const events=Object.values(eventGroups).flat();
export const levels=zones.flatMap(z=>[z+" low",z+" high"]);
const pairs=[
 ["Supply & demand","demand rejection","supply rejection"],
 ["Support & resistance","support rejection","resistance rejection"],
 ["Liquidity sweeps","sweep low","sweep high"],
 ["Engulfing candles","bullish engulfing","bearish engulfing"],
 ["Structure breaks","break up","break down"],
 ["Zone + wick","support rejection AND bullish pin","resistance rejection AND bearish pin"],
];
type Candle={time:string;ohlc:[number,number,number,number];events:string[];zones:Record<string,[number,number]>};
type Result={source:string;rows:Candle[]};
const fmt=(n:number)=>Number(n.toPrecision(7)).toString();
function Chart({rows}:{rows:Candle[]}){
 const [i,select]=useState(rows.length-1),[filter,setFilter]=useState("");
 const hits=rows.map((r,j)=>r.events.includes(filter)?j:-1).filter(j=>j>=0);
 const start=Math.max(0,Math.min(i-25,rows.length-38)),part=rows.slice(start,start+38);
 const candles=part.flatMap(r=>[...r.ohlc,...Object.values(r.zones).flat()]);
 const high=Math.max(...candles),low=Math.min(...candles),dy=high-low||1;
 const y=(n:number)=>15+215*(high-n)/dy,step=530/part.length;
 const r=rows[i];
 return <div className="paChart">
 <label>Highlight a setup<select value={filter} onChange={e=>{
 const key=e.target.value;setFilter(key);
 const last=rows.map(r=>r.events.includes(key)).lastIndexOf(true);
 select(last>=0?last:rows.length-1);
 }}><option value="">All detected events</option>
 {Object.entries(eventGroups).map(([k,ev])=><optgroup key={k} label={k}>{ev.map(e=><option key={e} value={e}>{e} · {rows.filter(r=>r.events.includes(e)).length}</option>)}</optgroup>)}</select></label>
 <div className="paLegend">{zones.map((z,j)=><span key={z} style={{borderColor:colors[j]}}>{z}</span>)}</div>
 <svg viewBox="0 0 630 264" role="img" aria-label="Price candles and zones known at the time of each bar. Use the slider to inspect a candle.">
 {[0,1,2,3,4].map(k=><g key={k}><path d={"M8 "+(15+215*k/4)+"h530"} stroke="#dce4ef"/><text x="546" y={20+215*k/4} fontSize="15" fill="#435675">{fmt(high-dy*k/4)}</text></g>)}
 {part.map(({ohlc:[o,h,l,c],zones:bands,events},j)=>{
 const x=8+(j+.5)*step,color=c>=o?"#008777":"#d13d5b",active=j+start===i;
 return <g key={j}>
 {zones.map((z,k)=>{const a=bands[z];return a?<rect key={z} x={x-step/2} y={y(a[1])} width={step+.3} height={Math.max(2,y(a[0])-y(a[1]))} fill={colors[k]} opacity=".22"/>:null})}
 {active&&<rect x={x-step/2} y="4" width={step} height="236" fill="#265bea" opacity=".14"/>}
 <path d={'M'+x+' '+y(l)+'V'+y(h)} stroke={color} strokeWidth="1.5"/>
 <rect x={x-step*.32} width={step*.64} y={y(Math.max(o,c))} height={Math.max(1.6,Math.abs(y(c)-y(o)))} fill={color}/>
 {(filter?events.includes(filter):events.length>0)&&<circle cx={x} cy="247" r={active?5:3} fill={active?"#0d2243":"#4376de"}/>}
 <rect x={x-step/2} y="0" height="264" width={step} fill="transparent" style={{cursor:"pointer"}} onClick={()=>select(j+start)}/>
 </g>})}</svg>
 <div className="paBar"><button type="button" className="btn" disabled={i===0} onClick={()=>select(i-1)}>←</button><input aria-label="Inspect candle" type="range" min={0} max={rows.length-1} value={i} onChange={e=>select(+e.target.value)}/><button type="button" className="btn" disabled={i===rows.length-1} onClick={()=>select(i+1)}>→</button></div>
 {filter&&<p>{hits.length} matches in {rows.length} bars. {hits.length>0&&<button type="button" className="textbtn" onClick={()=>select(hits.find(n=>n>i)??hits[0])}>Next match →</button>}</p>}
 <div className="paInfo" aria-live="polite"><strong>{r.time.replace("T"," ")} · Bar {i+1}/{rows.length}</strong><p>{r.ohlc.map((v,j)=>["Open","High","Low","Close"][j]+" "+fmt(v)).join(" · ")}</p>
 <b>{r.events.join(" · ")||"No pattern detected"}</b>
 {Object.entries(r.zones).map(([z,a])=><div key={z}>{z} · {fmt(a[0])} – {fmt(a[1])}</div>)}</div>
 </div>
}
export function PriceAction({db,uid,idea,apply,editing}:{db?:SupabaseClient;uid?:string;idea:Idea;apply:(name:string,text:string)=>void;editing:boolean}){
 const [result,show]=useState<Result>(),[busy,wait]=useState(false),[error,warn]=useState(""),[choice,pick]=useState(0);
 async function scan(){
  if(!db||!uid||busy)return;
  wait(true);warn("");show(undefined);
  try{
   const {data:{session}}=await db.auth.getSession();
   if(session?.user.id!==uid)throw Error();
   const res=await fetch(process.env.NEXT_PUBLIC_BACKTEST_API+"/indicator-history?price_action=true",{method:"POST",headers:{Authorization:"Bearer "+session.access_token,"Content-Type":"application/json"},body:JSON.stringify({market:idea.market,timeframe:idea.timeframe,years:idea.years,zones:idea.zones}),signal:AbortSignal.timeout(90000),redirect:"error"});
   if(!res.ok)throw Error();
   const data:Result=await res.json();
   if(!data.rows?.[0]?.ohlc)throw Error();
   show(data);
  }catch{warn("Couldn’t load enough price history. Check your session or try another timeframe. No test was used.")}
  finally{wait(false)}
 }
 const [name,long,short]=pairs[choice];
 const text="Long: "+long+"\nShort: "+short+"\nStop: 1.5 ATR14\nTarget: 2R\nRisk: 0.5%\nAccount: 25000";
 return <details className="compose pricePanel"><summary>Price action · Zones &amp; candles</summary>
 <p>Inspect {idea.market} on {idea.timeframe}. The scanner checks up to 100 recent bars, omitting the newest bar in case it is still forming. Scanning uses no saved test.</p>
 <button type="button" className="btn primary" disabled={!uid||busy} onClick={scan}>{busy?"Scanning candles…":"Scan "+idea.market+" · "+idea.timeframe}</button>
 {error&&<p role="alert">{error}</p>}
 {result&&<><p>{result.source} · Dots mark matching bars. Tap a candle to see its events and zone levels.</p><Chart rows={result.rows}/></>}
 <details><summary>How the scanner defines each setup</summary>
 {idea.zones!=="strict"?<p>Track up to three zones per side for 50 bars. A three-bar base spans at most 1.25 prior ATR(14). A close {idea.zones==="early"?"0.5":"1"} ATR beyond it confirms a zone. First touch or a close through it retires the zone. Rejections take priority over touches, then newest zones.</p>:<p>Strict mode tracks the latest zone per side. Demand and supply start with three bars spanning at most one prior Wilder ATR(14). A close at least 1.5 ATR beyond that base confirms the zone. It expires on first touch, a close through it or after 20 bars.</p>}
 <p>Support and resistance use strict swing lows and highs with two bars on each side. The band extends inward by 0.25 prior ATR. A close through the outer edge breaks it. It expires after 50 bars.</p>
 <p>The chart shows one selected band per type. Shading starts on the next bar. A touch overlaps the band. A rejection closes back beyond its inner edge. A sweep also pierces the outer swing level. Higher and lower swings compare consecutive confirmed pivots.</p>
 <p>Engulfing compares opposite candle bodies. Inside and outside bars compare strict highs and lows. Doji bodies span at most 10% of range. Pin bars require a directional close, a wick of at least 60% and opposite wick of at most 15%.</p>
 <p>Hammers and shooting stars require a preceding decline or rise, a body over 10%, a wick at least twice the body and opposite wick at most 10%. Star reversals use a large body, small body and reversal through the first midpoint. Three-bar runs require matching direction and successive closes.</p></details>
 <label>Use a price-action example<select value={choice} onChange={e=>pick(+e.target.value)}>{pairs.map(([label],i)=><option value={i} key={label}>{label}</option>)}</select></label>
 <pre>{text}</pre>
 <button className="btn" type="button" disabled={editing} onClick={e=>{apply(name,text);e.currentTarget.closest("details")?.removeAttribute("open");document.querySelector<HTMLTextAreaElement>(".build textarea")?.focus()}}>Replace description with these rules</button>
 <p>Example settings are editable. Inspecting a historical period before testing it means that period is no longer unseen.</p>
 </details>
}
