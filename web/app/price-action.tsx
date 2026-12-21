"use client";
import {ChartCandlestick, Maximize2, Minimize2, Minus, Plus} from "lucide-react";
import {LiveChart} from "./live-chart";
import catalog from "./starters.json";
import example from "./pa-example.json";
import {useState,useRef,useEffect} from "react";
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
 const [hidden,hide]=useState<string[]>([]),[zoom,setZoom]=useState(1);
 const [width,resize]=useState(640);
 const plot=useRef<HTMLDivElement>(null);
 const dialog=useRef<HTMLDialogElement>(null);
 const [expanded,expand]=useState(false);
 useEffect(()=>{
   const observer=new ResizeObserver(([entry])=>{if(entry.contentRect.width)resize(Math.floor(entry.contentRect.width))});
   observer.observe(plot.current!);
   return ()=>observer.disconnect();
 },[expanded]);
 const hits=rows.flatMap((r,j)=>r.events.includes(filter)?[j]:[]);
 const axis=width<500?78:94, w=Math.max(50,width-axis-6);
 const count=Math.min(rows.length,Math.max(6,Math.floor(w/(16*zoom))));
 const start=Math.max(0,Math.min(i-Math.floor(count*.62),rows.length-count));
 const part=rows.slice(start,start+count);
 const candles=part.flatMap(r=>[...r.ohlc,...zones.flatMap(z=>hidden.includes(z)?[]:r.zones[z]??[])]);
 const high=Math.max(...candles),low=Math.min(...candles),dy=high-low||1;
 const height=expanded?Math.max(310,Math.min(850,window.innerHeight-275)):width<500?395:530;
 const y=(n:number)=>24+(height-83)*(high-n)/dy,step=w/count;
 const r=rows[i];
 const move=(j:number)=>select(Math.max(0,Math.min(j,rows.length-1)));
 const content=<>
 <div className="paTools">
 <label>Highlight a setup<select value={filter} onChange={e=>{
 const key=e.target.value;setFilter(key);
 const last=rows.map(r=>r.events.includes(key)).lastIndexOf(true);
 select(last>=0?last:rows.length-1);
 }}><option value="">All detected events</option>
 {Object.entries(eventGroups).map(([k,ev])=><optgroup key={k} label={k}>{ev.map(e=><option key={e} value={e}>{e} · {rows.filter(r=>r.events.includes(e)).length}</option>)}</optgroup>)}</select></label>
 <div className="paActions">
 <button type="button" aria-label="Zoom out" disabled={zoom<=.5} onClick={()=>setZoom(zoom-.25)}><Minus size={18}/></button>
 <button type="button" aria-label="Zoom in" disabled={zoom>=3 || count<=6} onClick={()=>setZoom(zoom+.25)}><Plus size={18}/></button>
 <button type="button" onClick={()=>{setZoom(1);move(rows.length-1)}}>Latest</button>
 <button type="button" aria-label={expanded?"Close expanded chart":"Expand chart"} onClick={()=>{if(expanded)dialog.current?.close();else{expand(true);dialog.current?.showModal()}}}>{expanded?<Minimize2 size={18}/>:<Maximize2 size={18}/>}</button>
 </div></div>
 <div className="paBands">{zones.map((z,j)=><button type="button" key={z} aria-pressed={!hidden.includes(z)} onClick={()=>hide(hidden.includes(z)?hidden.filter(h=>h!==z):[...hidden,z])}><i style={{background:colors[j]}}/>{z}</button>)}</div>
 <div className="paQuote"><strong>{r.time.replace("T"," ")}</strong>{r.ohlc.map((v,j)=><span key={j}>{'OHLC'[j]} <b>{fmt(v)}</b></span>)}</div>
 <div ref={plot} className="paPlot">
 <svg width="100%" height={height} role="img" aria-label="Price candles, known zones and event markers. Select a candle or use the slider below.">
 {Array.from({length:7},(_,k)=>{
 const line=24+(height-83)*k/6;
 return <g key={k}><path d={`M6 ${line}h${w}`} stroke="#dce4ef"/><text x={w+12} y={line+4} fontSize={width<500?11:13} fill="#435675">{(high-dy*k/6).toFixed(Math.min(8,Math.max(2,Math.ceil(-Math.log10(dy/6))+1)))}</text></g>})}
 {part.map(({ohlc:[o,h,l,c],zones:bands,events,time},j)=>{
 const x=6+(j+.5)*step,color=c>=o?"#008475":"#cb334d",active=j+start===i;
 return <g key={time}>
 {zones.map((z,k)=>{const a=bands[z];return a&&!hidden.includes(z)?<rect key={z} x={x-step/2} y={y(a[1])} width={step+.3} height={Math.max(2,y(a[0])-y(a[1]))} fill={colors[k]} opacity=".19"/>:null})}
 {active&&<><rect x={x-step/2} y="5" width={step} height={height-43} fill="#265bea" opacity=".10"/><path d={`M${x} 5V${height-40} M6 ${y(c)}h${w}`} stroke="#486191" strokeDasharray="4 4"/></>}
 <path d={'M'+x+' '+y(l)+'V'+y(h)} stroke={color} strokeWidth="1.7"/>
 <rect x={x-step*.35} width={step*.70} y={y(Math.max(o,c))} height={Math.max(2,Math.abs(y(c)-y(o)))} fill={color}/>
 {(filter?events.includes(filter):events.length>0)&&<circle cx={x} cy={height-35} r={active?4:3} fill={active?"#0d2243":"#4376de"}/>}
 {j%Math.ceil(90/step)===0&&x<w-30&&<text x={Math.max(6,x-15)} y={height-10} fontSize="12" fill="#435675">{part[0].time.slice(0,10)===part.at(-1)!.time.slice(0,10)?time.slice(11,16):time.slice(5,16).replace("T"," ")}</text>}
 <rect x={x-step/2} y="0" height={height} width={step} fill="transparent" style={{cursor:"pointer"}} onClick={()=>select(j+start)}/>
 </g>})}</svg></div>
 <div className="paBar"><button type="button" aria-label="Previous candle" className="btn" disabled={i===0} onClick={()=>move(i-1)}>←</button><input aria-label="Inspect candle" type="range" min={0} max={rows.length-1} value={i} onChange={e=>move(+e.target.value)}/><button type="button" aria-label="Next candle" className="btn" disabled={i===rows.length-1} onClick={()=>move(i+1)}>→</button></div>
 {filter&&<p>{hits.length} matches in {rows.length} bars. {hits.length>0&&<button type="button" className="textbtn" onClick={()=>select(hits.find(n=>n>i)??hits[0])}>Next match →</button>}</p>}
 <div className="paInfo" aria-live="polite"><strong>Bar {i+1}/{rows.length} · {r.events.join(" · ")||"No pattern detected"}</strong>
 {Object.entries(r.zones).map(([z,a])=><div key={z}>{z} · {fmt(a[0])} – {fmt(a[1])}</div>)}</div>
 </>;
 return <div className="paChart">{!expanded&&content}<dialog aria-label="Expanded price action chart" className="paDialog" ref={dialog} onClose={()=>expand(false)}>{expanded&&content}</dialog></div>
}
export function PriceAction({db,uid,idea,apply,editing}:{db?:SupabaseClient;uid?:string;idea:Idea;apply:(name:string,text:string)=>void;editing:boolean}){
 const [choice,pick]=useState(0);
 const [name,long,short]=pairs[choice];
 const text="Long: "+long+"\nShort: "+short+"\nStop: 1.5 ATR14\nTarget: 2R\nRisk: 0.5%\nAccount: 25000";
 return <details className="compose pricePanel"><summary>Price action · Zones &amp; candles</summary>
 <Scanner db={db} uid={uid} idea={idea}/>
 <label>Use a price-action example<select value={choice} onChange={e=>pick(+e.target.value)}>{pairs.map(([label],i)=><option value={i} key={label}>{label}</option>)}</select></label>
 <pre>{text}</pre>
 <button className="btn" type="button" disabled={editing} onClick={e=>{apply(name,text);e.currentTarget.closest("details")?.removeAttribute("open");document.querySelector<HTMLTextAreaElement>(".build textarea")?.focus()}}>Replace description with these rules</button>
 <p>Example settings are editable. Inspecting a historical period before testing it means that period is no longer unseen.</p>
 </details>
}


type ScanIdea=Pick<Idea,"market"|"timeframe"|"years"|"zones">;
type Access={db?:SupabaseClient;uid?:string};
function Scanner({db,uid,idea}:{idea:ScanIdea}&Access){
 const [result,show]=useState<Result>(),[busy,wait]=useState(false),[error,warn]=useState("");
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
 return <>
 <p>Inspect {idea.market} on {idea.timeframe}. The scanner checks up to 100 recent bars, omitting the newest bar in case it is still forming. Scanning uses no saved test.</p>
 <button type="button" className="btn primary" disabled={!uid||busy} onClick={scan}>{busy?"Scanning candles…":"Scan "+idea.market+" · "+idea.timeframe}</button>
 {error&&<p role="alert">{error}</p>}
 {result?<><Chart rows={result.rows}/><p>{result.source} · Dots mark matching bars. Tap a candle to see its events and zone levels.</p></>:!busy&&<><p>Simulated example · Scan above to replace this chart with market data.</p><Chart rows={example as unknown as Candle[]}/></>}
 <details><summary>How the scanner defines each setup</summary>
 {idea.zones!=="strict"?<p>Track up to three zones per side for 50 bars. A three-bar base spans at most 1.25 prior ATR(14). A close {idea.zones==="early"?"0.5":"1"} ATR beyond it confirms a zone. First touch or a close through it retires the zone. Rejections take priority over touches, then newest zones.</p>:<p>Strict mode tracks the latest zone per side. Demand and supply start with three bars spanning at most one prior Wilder ATR(14). A close at least 1.5 ATR beyond that base confirms the zone. It expires on first touch, a close through it or after 20 bars.</p>}
 <p>Support and resistance use strict swing lows and highs with two bars on each side. The band extends inward by 0.25 prior ATR. A close through the outer edge breaks it. It expires after 50 bars.</p>
 <p>The chart shows one selected band per type. Shading starts on the next bar. A touch overlaps the band. A rejection closes back beyond its inner edge. A sweep also pierces the outer swing level. Higher and lower swings compare consecutive confirmed pivots.</p>
 <p>Engulfing compares opposite candle bodies. Inside and outside bars compare strict highs and lows. Doji bodies span at most 10% of range. Pin bars require a directional close, a wick of at least 60% and opposite wick of at most 15%.</p>
 <p>Hammers and shooting stars require a preceding decline or rise, a body over 10%, a wick at least twice the body and opposite wick at most 10%. Star reversals use a large body, small body and reversal through the first midpoint. Three-bar runs require matching direction and successive closes.</p></details>
 </>
}
export function PriceWorkspace({db,uid,login}:{login:()=>void}&Access){
 const [market,setMarket]=useState("NAS100"),[timeframe,setFrame]=useState("5m"),[mode,setMode]=useState("standard");
 const [live,setLive]=useState(false);
 const group=Object.entries(catalog.groups).find(([,symbols])=>symbols.includes(market))?.[0]??"";
 const idea={market,timeframe,zones:mode,years:1};
 return <div className="build paWorkspace">
 <h1><ChartCandlestick aria-hidden size={32}/>Price Action</h1>
 <div className="vaSwitch">
 <button type="button" aria-pressed={!live} onClick={()=>setLive(false)}>Zone scanner</button>
 <button type="button" aria-pressed={live} onClick={()=>setLive(true)}>Live chart</button>
 </div>
 {(uid||live)&&<div className={live?"vaMarket":"paFields"}>
 <label>Market<select value={market} onChange={e=>setMarket(e.target.value)}>
 {Object.entries(catalog.groups).map(([group,items])=><optgroup key={group} label={group}>{items.map(s=><option key={s}>{s}</option>)}</optgroup>)}</select></label>
 {!live&&<><label>Timeframe<select value={timeframe} onChange={e=>setFrame(e.target.value)}>{["5m","15m","1h","4h","1d"].map(t=><option key={t}>{t}</option>)}</select></label>
 <label>Supply and demand<select value={mode} onChange={e=>setMode(e.target.value)}><option value="standard">Standard</option><option value="early">Early</option><option value="strict">Strict</option></select></label></>}
 </div>}
 {live&&<LiveChart market={market} group={group} onScan={()=>setLive(false)}/>}
 <div hidden={live}>
 {uid&&<Scanner key={[uid,market,timeframe,mode].join("|")} db={db} uid={uid} idea={idea}/>}
 {!uid&&<><p>Explore a simulated 5-minute chart. Tap a candle to see its patterns or toggle the shaded zones. Blue dots mark detected events.</p>
 <button type="button" className="btn primary" onClick={login}>Sign in to scan markets</button>
 <Chart rows={example as unknown as Candle[]}/></>}
 </div>
 </div>
}
