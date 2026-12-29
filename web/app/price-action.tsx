"use client";
import {ChartCandlestick} from "lucide-react";
import {LiveChart} from "./live-chart";
import {Chart} from "./interactive-candles";
import {analyzeFeed,updateTick,seconds,type Candle} from "./stream-analysis";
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
type Result={source:string;rows:Candle[]};
function Exchange({market,timeframe,mode}:{market:string;timeframe:string;mode:string}){
 const [rows,show]=useState<Candle[]>(),[status,note]=useState("Connecting to Coinbase…");
 useEffect(()=>{
  let stopped=false,timer:number,busy=false;
  const controller=new AbortController();
  const product=market.slice(0,-3)+"-USD";
  let socket:WebSocket|undefined,reconnect:number,flush:number,tickTime=0,tickPrice=0;
  let queue:[number,number][]=[];
  function connect(){
   if(stopped||document.hidden||socket)return;
   try{socket=new WebSocket("wss://ws-feed.exchange.coinbase.com")}catch{return}
   const ws=socket;
   ws.onopen=()=>ws.send(JSON.stringify({type:"subscribe",product_ids:[product],channels:["ticker"]}));
   ws.onmessage=e=>{
    if(stopped||document.hidden)return;
    try{
     const msg=JSON.parse(e.data),ms=Date.parse(msg.time),price=Number(msg.price);
     if(msg.type!=="ticker"||msg.product_id!==product||!Number.isFinite(ms)||ms<tickTime||ms>Date.now()+60000||!(price>0)||!Number.isFinite(price))return;
     tickTime=ms;tickPrice=price;
     queue.push([ms,price]);
     if(queue.length===1)flush=window.setTimeout(()=>{
      const batch=queue;queue=[];
      show(old=>batch.reduce<Candle[]|undefined>((acc,[time,p])=>updateTick(acc,time,p,seconds[timeframe]),old));
     },200);
    }catch{return}
   };
   ws.onclose=()=>{socket=undefined;if(!stopped&&!document.hidden)reconnect=window.setTimeout(connect,10000)};
  }
  function visibility(){if(document.hidden)socket?.close();else{connect();pull()}}
  async function pull(){
   if(stopped||busy||document.hidden)return;
   busy=true;clearTimeout(timer);
   try{
    const reply=await fetch("https://api.exchange.coinbase.com/products/"+market.slice(0,-3)+"-USD/candles?granularity="+seconds[timeframe],{cache:"no-store",credentials:"omit",signal:AbortSignal.any([controller.signal,AbortSignal.timeout(12000)])});
    if(!reply.ok)throw Error();
    const data=analyzeFeed(await reply.json(),mode);
    if(stopped)return;
    const age=Date.now()-Date.parse(data.at(-1)!.time);
    if(age< -60000)throw Error();
    show(tickTime>Date.now()-12000?updateTick(data,tickTime,tickPrice,seconds[timeframe]):data);
    note((age>seconds[timeframe]*1000+15000?"Delayed · ":"")+"Checked "+new Date().toISOString().slice(11,19)+" UTC");
   }catch{if(!stopped)note("Feed unavailable · any candles shown may be stale. Retrying…")}
   finally{busy=false;if(!stopped)timer=window.setTimeout(pull,10000)}
  }
  visibility();document.addEventListener("visibilitychange",visibility);
  return ()=>{stopped=true;socket?.close();clearTimeout(reconnect);clearTimeout(flush);controller.abort();clearTimeout(timer);document.removeEventListener("visibilitychange",visibility)};
 },[market,timeframe,mode]);
 return <><p role="status">Coinbase · {market} · {timeframe} · {status}</p>
 {rows?<Chart live market={market} frame={timeframe} groups={eventGroups} rows={rows}/>:<details><summary>Try an interactive simulated example while waiting</summary><Chart groups={eventGroups} rows={example as unknown as Candle[]}/></details>}
 <p>Streaming prices with a 10-second refresh fallback while visible. Patterns confirm when the next candle arrives. The newest bar remains provisional.</p></>
}
export function PriceAction({db,uid,idea,apply,editing,attachment}:{attachment?:string;db?:SupabaseClient;uid?:string;idea:Idea;apply:(name:string,text:string)=>void;editing:boolean}){
 const [choice,pick]=useState(0);
 const [name,long,short]=pairs[choice];
 const text="Long: "+long+"\nShort: "+short+"\nStop: 1.5 ATR14\nTarget: 2R\nRisk: 0.5%\nAccount: 25000";
 return <details className="compose pricePanel"><summary>Price action · Zones &amp; candles</summary>
 <Scanner db={db} uid={uid} idea={idea} attachment={attachment}/>
 <label>Use a price-action example<select value={choice} onChange={e=>pick(+e.target.value)}>{pairs.map(([label],i)=><option value={i} key={label}>{label}</option>)}</select></label>
 <pre>{text}</pre>
 <button className="btn" type="button" disabled={editing} onClick={e=>{apply(name,text);e.currentTarget.closest("details")?.removeAttribute("open");document.querySelector<HTMLTextAreaElement>(".build textarea")?.focus()}}>Replace description with these rules</button>
 <p>Example settings are editable. Inspecting a historical period before testing it means that period is no longer unseen.</p>
 </details>
}


type ScanIdea=Pick<Idea,"market"|"timeframe"|"years"|"zones">&{archive?:boolean};
type Access={db?:SupabaseClient;uid?:string};
function Scanner({db,uid,idea,attachment}:{idea:ScanIdea;attachment?:string}&Access){
 const [result,show]=useState<Result>(),[busy,wait]=useState(false),[error,warn]=useState("");
 async function scan(){
  if(!db||!uid||busy)return;
  wait(true);warn("");show(undefined);
  try{
   const {data:{session}}=await db.auth.getSession();
   if(session?.user.id!==uid)throw Error();
   const res=await fetch(process.env.NEXT_PUBLIC_BACKTEST_API+"/indicator-history?price_action=true",{method:"POST",headers:{Authorization:"Bearer "+session.access_token,"Content-Type":"application/json"},body:JSON.stringify({archive:idea.archive,attachment:attachment||undefined,market:idea.market,timeframe:idea.timeframe,years:idea.years,zones:idea.zones}),signal:AbortSignal.timeout(90000),redirect:"error"});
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
 {result?<><Chart market={idea.market} frame={idea.timeframe} groups={eventGroups} rows={result.rows}/><p>{result.source} · Tap a candle to see its events and zone levels.</p></>:!busy&&<><p>Simulated example · Scan above to replace this chart with market data.</p><Chart groups={eventGroups} rows={example as unknown as Candle[]}/></>}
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
 const [view,setView]=useState("venue");
 const live=view==="venue",stream=view==="stream";
 const [pair,setPair]=useState("BTCUSD"),[period,setPeriod]=useState("5m");
 const group=Object.entries(catalog.groups).find(([,symbols])=>symbols.includes(market))?.[0]??"";
 const idea={market,timeframe,zones:mode,years:1};
 return <div className="build paWorkspace">
 <h1><ChartCandlestick aria-hidden size={32}/>Price Action</h1>
 <div className="vaSwitch">
 <button type="button" aria-pressed={live} onClick={()=>setView("venue")}>TradingView</button>
 <button type="button" aria-pressed={stream} onClick={()=>setView("stream")}>Live zones</button>
 <button type="button" aria-pressed={view==="scan"} onClick={()=>setView("scan")}>Zone scanner</button>
 </div>
 {(uid||live||stream)&&<div className={live?"vaMarket":"paFields"}>
 {stream?<label>Market<select value={pair} onChange={e=>setPair(e.target.value)}>{["BTCUSD","ETHUSD","SOLUSD"].map(s=><option key={s}>{s}</option>)}</select></label>:<label>Market<select value={market} onChange={e=>setMarket(e.target.value)}>
 {Object.entries(catalog.groups).map(([group,items])=><optgroup key={group} label={group}>{items.map(s=><option key={s}>{s}</option>)}</optgroup>)}</select></label>}
 {!live&&<><label>Timeframe<select value={stream?period:timeframe} onChange={e=>(stream?setPeriod:setFrame)(e.target.value)}>{(stream?Object.keys(seconds):["5m","15m","1h","4h","1d"]).map(t=><option key={t}>{t}</option>)}</select></label>
 <label>Supply and demand<select value={mode} onChange={e=>setMode(e.target.value)}><option value="standard">Standard</option><option value="early">Early</option><option value="strict">Strict</option></select></label></>}
 </div>}
 {live&&<LiveChart market={market} group={group} onScan={()=>setView("scan")}/>}
 {stream&&<><Exchange key={pair+period+mode} market={pair} timeframe={period} mode={mode}/><p>For indices, futures, FX and other markets use TradingView for quotes or Zone scanner for historical overlays.</p></>}
 {view==="scan"&&<div>
 {uid&&<Scanner key={[uid,market,timeframe,mode].join("|")} db={db} uid={uid} idea={idea}/>}
 {!uid&&<><p>Explore a simulated 5-minute chart. Tap a candle to see its patterns or toggle the shaded zones. Blue dots mark detected events.</p>
 <button type="button" className="btn primary" onClick={login}>Sign in to scan markets</button>
 <Chart groups={eventGroups} rows={example as unknown as Candle[]}/></>}
 </div>}
 </div>
}
