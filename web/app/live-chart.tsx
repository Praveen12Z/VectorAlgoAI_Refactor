"use client";
import {useEffect,useState} from "react";
import {ExternalLink, Maximize2, Minimize2, RefreshCw} from "lucide-react";
import {chartSymbol, intervals} from "./live-market";

function Feed({symbol,frame}:{symbol:string;frame:string}){
 const [slow,setSlow]=useState(false);
 const [loaded,setLoaded]=useState(false);
 useEffect(()=>{
   if(loaded)return;
   const timer=setTimeout(()=>setSlow(true),15000);
   return ()=>clearTimeout(timer);
 },[loaded]);
 // Cross-origin frame keeps external scripts away from the app's auth storage.
 const settings={symbol,interval:intervals[frame],style:"1",timezone:"Etc/UTC",
   theme:"light",autosize:true,allow_symbol_change:false,hide_side_toolbar:false,
   hide_top_toolbar:false,withdateranges:true,save_image:false,
   support_host:"https://www.tradingview.com","page-uri":location.origin+"/"};
 const url="https://www.tradingview-widget.com/embed-widget/advanced-chart/?locale=en#"+encodeURIComponent(JSON.stringify(settings));
 return <div className="vaFeed">
  {!loaded&&<div role="status">{slow?"Chart taking longer than usual. Try Reload or open TradingView above.":"Loading TradingView chart…"}</div>}
  <iframe src={url} title={"TradingView chart for "+symbol} referrerPolicy="origin" allowFullScreen onLoad={()=>setLoaded(true)}/>
 </div>
}
export function LiveChart({market,group,onScan}:{market:string;group:string;onScan:()=>void}){
 const [frame,setFrame]=useState("5m");
 const [full,setFull]=useState(false);
 const [attempt,retry]=useState(0);
 const symbol=chartSymbol(market,group);
 useEffect(()=>{
  if(!full)return;
  const esc=(e:KeyboardEvent)=>{if(e.key==="Escape")setFull(false)};
  const overflow=document.body.style.overflow;
  document.body.style.overflow="hidden";
  window.addEventListener("keydown",esc);
  return ()=>{window.removeEventListener("keydown",esc);document.body.style.overflow=overflow};
 },[full]);
 const link="https://www.tradingview.com/chart/?symbol="+encodeURIComponent(symbol||market)+"&interval="+intervals[frame];
 const kind=symbol.endsWith("1!")?"Continuous futures":symbol.startsWith("OANDA:")?"OANDA quote":symbol.includes(":")?"Provider symbol":"Provider lookup";
 return <section className={"vaLive"+(full?" vaFull":"")} aria-label="Market chart">
  <div className="vaTop">
   <div><strong>{symbol||market}</strong><small>{kind} · UTC</small></div>
   <div className="vaFrames" aria-label="Chart interval">{Object.keys(intervals).map(f=><button type="button" key={f} aria-pressed={f===frame} onClick={()=>setFrame(f)}>{f}</button>)}</div>
   <div className="vaTools">
    <button type="button" aria-label="Reload chart" title="Reload chart" onClick={()=>retry(a=>a+1)}><RefreshCw size={17}/></button>
    <a href={link} target="_blank" rel="noopener noreferrer" aria-label="Open on TradingView" title="Open on TradingView"><ExternalLink size={17}/></a>
    <button type="button" aria-label={full?"Exit expanded view":"Expand live chart"} onClick={()=>setFull(!full)}>{full?<Minimize2 size={18}/>:<Maximize2 size={18}/>}</button>
   </div>
  </div>
  {symbol?<Feed key={symbol+":"+frame+":"+attempt} symbol={symbol} frame={frame}/>:<p>No verified chart mapping for {market}. Try another market or open TradingView.</p>}
  <div className="vaCredit"><a href={link} target="_blank" rel="noopener noreferrer">Chart by TradingView</a><span>Quotes may be delayed or unavailable. Check the symbol and market status in the chart.</span></div>
  {!full&&<p>Prices may differ from your broker and scanner. For VectorAlgoAI zones and candle patterns, <button type="button" className="textbtn" onClick={onScan}>open the historical scanner</button>.</p>}
 </section>
}
