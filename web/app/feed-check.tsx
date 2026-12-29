"use client";
import {useEffect,useMemo,useState} from "react";
import {type Bar,compare,csvBars} from "./price-quality";

export function FeedCheck({bars,market,frame,live=false}:{bars:Bar[];market:string;frame:string;live?:boolean}){
 const [ref,set]=useState<Bar[]>(),[file,load]=useState<Bar[]>(),[error,warn]=useState(""),[status,note]=useState("Checking Kraken…");
 const [limit,change]=useState(5);
 useEffect(()=>{
  if(!live)return;
  const controller=new AbortController();
  async function check(){
   try{
    const pair=market.replace(/^BTC/,"XBT"),interval=({["1m"]:1,"5m":5,"15m":15,"1h":60,"1d":1440} as Record<string,number>)[frame];
    const r=await fetch("https://api.kraken.com/0/public/OHLC?pair="+pair+"&interval="+interval,{credentials:"omit",cache:"no-store",signal:AbortSignal.any([controller.signal,AbortSignal.timeout(12000)])});
    if(!r.ok)throw Error();
    const data=await r.json(),rows=Object.values(data.result).find(Array.isArray);
    if(!rows||rows.length<2)throw Error();
    const csv=rows.slice(0,-1).map(row=>[new Date(row[0]*1000).toISOString(),...row.slice(1,5)].join(",")).join("\n");
    set(csvBars("timestamp,open,high,low,close\n"+csv,market,frame));note("Kraken · "+new Date().toISOString().slice(11,19)+" UTC");
   }catch{if(!controller.signal.aborted){set(undefined);note("Kraken unavailable · unverified")}}
  }
  check();const id=setInterval(check,60000);
  return ()=>{clearInterval(id);controller.abort()};
 },[live,market,frame]);
 const source=file||ref;
 const result=useMemo(()=>source?compare(bars,source,limit):null,[bars,source,limit]);
 return <details style={{padding:"9px 0",fontSize:14}}>
 <summary style={{cursor:"pointer"}}>Compare feeds · {file?"Local CSV":live?status:"Broker CSV"} {result&&(result.matched?" · "+result.different+" flagged / "+result.matched+" matched":" · No overlap")}</summary>
 <p>{market} · {frame} · {bars.length} closed bars. Match exact UTC opening times. Flag a bar if any OHLC price differs by more than <select aria-label="Feed tolerance" value={limit} onChange={e=>change(+e.target.value)}>{[0,1,5,10,25,50].map(n=><option key={n} value={n}>{n} bp ({n/100}%)</option>)}</select>.</p>
 {result&&<p>{bars.length-result.matched} chart bars unmatched. {result.worst>0&&<>Largest difference · {result.time} · {result.field} · {+result.delta.toPrecision(7)} points ({result.worst.toFixed(2)} bp).</>} Differences can reflect session, venue or contract rolls.</p>}
 <p>Choose an independent {market} {frame} export with the same contract and session. CSV columns · timestamp,open,high,low,close. ISO times without an offset use UTC. Check the source yourself. Files stay on this device.</p>
 <input type="file" accept=".csv" aria-label="Comparison OHLC CSV" onChange={async e=>{
 const f=e.target.files?.[0];e.target.value="";if(!f)return;
 load(undefined);warn("");
 try{if(f.size>25000000)throw Error("CSV exceeds 25 MB.");load(csvBars(await f.text(),market,frame))}
 catch(err){warn(String(err))}
 }}/>
 {file&&<button type="button" className="btn" onClick={()=>load(undefined)}>Remove CSV</button>}
 {error&&<p role="alert">{error}</p>}
 </details>
}
