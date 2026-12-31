"use client";
import {inspect,type Range,type Bar} from "./price-quality";
import {FeedCheck} from "./feed-check";
import {useMemo,useEffect,useRef,useState} from "react";
import {createChart,CandlestickSeries,createSeriesMarkers,CrosshairMode,type UTCTimestamp,type Logical,type IPrimitivePaneView} from "lightweight-charts";
import {Maximize2,Minimize2,Minus,Plus} from "lucide-react";
import type {Candle} from "./stream-analysis";

const palette:Record<string,string>={demand:"#008678",supply:"#dc3958",support:"#3467de",resistance:"#9040c7"};
const stamp=(time:string)=>Math.floor(Date.parse(time.length===19?time+"Z":time)/1000) as UTCTimestamp;
import {displayPrice,priceDigits} from "./price-format";
function mount(market:string|undefined,node:HTMLDivElement,select:(time:string)=>void){
 const chart=createChart(node,{autoSize:true,layout:{textColor:"#405776",fontSize:12},
  grid:{vertLines:{color:"#eff3f9"},horzLines:{color:"#e5edf6"}},
  timeScale:{timeVisible:true,secondsVisible:false,rightOffset:4,barSpacing:12,minBarSpacing:3},
  rightPriceScale:{borderColor:"#dae4ef",scaleMargins:{top:.1,bottom:.1}},
  crosshair:{mode:CrosshairMode.Normal},handleScroll:{vertTouchDrag:false}});
 const series=chart.addSeries(CandlestickSeries,{upColor:"#008779",downColor:"#d53954",borderVisible:false,wickUpColor:"#006e63",wickDownColor:"#bd2a45"});
 const markers=createSeriesMarkers(series,[]);
 const scale=chart.timeScale();
 let levels:Range[]=[];
 let rows:Candle[]=[],hidden:string[]=[];
 const pane:IPrimitivePaneView={zOrder:()=>"bottom",renderer:()=>({draw(target){
  target.useMediaCoordinateSpace(({context:ctx,mediaSize})=>{
   const dx=scale.options().barSpacing;
   rows.forEach((r,i)=>{
    const x=scale.logicalToCoordinate(i as Logical);
    if(x===null||x< -dx||x>mediaSize.width+dx)return;
    const level=levels[i];
    if(!hidden.includes("daily"))for(const key of ["high","low"] as const){
     const y=series.priceToCoordinate(level[key]);
     if(y===null)continue;
     ctx.fillStyle=key==="high"?"#00756a":"#ae355e";
     ctx.fillRect(x-dx/2,y-1,dx+0.5,2);
     if(i&&levels[i-1].day===level.day){
      const prior=series.priceToCoordinate(levels[i-1][key]);
      if(prior!==null)ctx.fillRect(x-dx/2,y,1,prior-y);
     }
    }
    if(level.warning&&!r.forming){
     ctx.fillStyle="#d97706";ctx.fillRect(x-2,4,4,10);
    }
    for(const [z,[lo,hi]] of Object.entries(r.zones)){
     if(hidden.includes(z)||!palette[z])continue;
     const y=series.priceToCoordinate(hi),bottom=series.priceToCoordinate(lo);
     if(y===null||bottom===null)continue;
     ctx.fillStyle=palette[z]+"33";
     ctx.fillRect(Math.round(x-dx/2),y,Math.round(x+dx/2)-Math.round(x-dx/2),Math.max(2,bottom-y));
    }
   });
  });
 }})};
 series.attachPrimitive({paneViews:()=>[pane]});
 function inspect({logical}:{logical?:number}){
  if(logical!==undefined&&rows[Math.round(logical)])select(rows[Math.round(logical)].time);
 }
 chart.subscribeCrosshairMove(inspect);
 chart.subscribeClick(inspect);
 function latest(){
  series.priceScale().applyOptions({autoScale:true});
  scale.setVisibleLogicalRange({from:rows.length-Math.max(14,Math.floor(node.clientWidth/13)),to:rows.length+3});
 }
 return {dispose:()=>chart.remove(),latest,
  focus(i:number){
   const range=scale.getVisibleLogicalRange();
   if(range){const half=(range.to-range.from)/2;scale.setVisibleLogicalRange({from:i-half,to:i+half})}
  },
  zoom(factor:number){
   const r=scale.getVisibleLogicalRange();
   if(r)scale.setVisibleLogicalRange({from:r.to-Math.max(9,Math.min(rows.length+6,(r.to-r.from)*factor)),to:r.to});
  },
  draw(next:Candle[],hide:string[],filter:string,ranges:Range[]){
   levels=ranges;
   if(rows.length&&rows[0]===next[0]&&rows!==next&&hide===hidden){
    rows=next;
    const {time,ohlc:[open,high,low,close]}=rows.at(-1)!;
    series.update({time:stamp(time),open,high,low,close});
    return;
   }
   hidden=hide;
   if(rows!==next){
    const first=!rows.length,range=scale.getVisibleLogicalRange();
    const shift=first?0:next.findIndex(r=>r.time===rows[0].time);
    const precision=next.reduce((d,r)=>Math.max(d,priceDigits(market,r.ohlc[3])),2);
    series.applyOptions({priceFormat:{type:"price",precision,minMove:10**-precision}});
    rows=next;
    series.setData(rows.map(({time,ohlc:[open,high,low,close]})=>({time:stamp(time),open,high,low,close})));
    if(first)latest();
    else if(range&&range.to<rows.length-1)scale.setVisibleLogicalRange({from:range.from+shift,to:range.to+shift});
   }
   markers.setMarkers(rows.filter(r=>filter?r.events.includes(filter):r.events.length).map(r=>{
    const signal=filter||r.events.find(e=>e.startsWith("sweep")||e.startsWith("break"))||"";
    const up=/low|demand|support|bullish|break up|hammer/.test(signal);
    return {time:stamp(r.time),position:up?"belowBar":"aboveBar",shape:signal?(up?"arrowUp":"arrowDown"):"circle",color:signal?(up?"#00746a":"#b82751"):"#476bb6",size:signal?.75:.35};
   }));
  }};
}
export function Chart({rows,groups,market,frame,live}:{rows:Candle[];groups:Record<string,string[]>;market?:string;frame?:string;live?:boolean}){
 const fmt=(n:number)=>displayPrice(market,n);
 const bars=useMemo(()=>rows.map(r=>[r.time,...r.ohlc] as Bar),[rows]);
 const levels=useMemo(()=>inspect(bars,rows[0]?.daySeed,rows[0]?.baseline),[bars,rows]);
 const flags=levels.flatMap((v,j)=>v.warning&&!rows[j].forming?[j]:[]);
 const plot=useRef<HTMLDivElement>(null),api=useRef<ReturnType<typeof mount>|null>(null);
 const [selected,select]=useState(""),[filter,setFilter]=useState(""),[hidden,hide]=useState<string[]>([]),[full,expand]=useState(false);
 const index=rows.findIndex(r=>r.time===selected),i=index<0?rows.length-1:index,r=rows[i];
 useEffect(()=>{const view=mount(market,plot.current!,select);api.current=view;return ()=>{api.current=null;view.dispose()}},[market]);
 useEffect(()=>{api.current?.draw(rows,hidden,filter,levels)},[rows,hidden,filter,levels,market]);
 useEffect(()=>{
  if(!full)return;
  const old=document.body.style.overflow,esc=(e:KeyboardEvent)=>{if(e.key==="Escape")expand(false)};
  document.body.style.overflow="hidden";window.addEventListener("keydown",esc);
  return ()=>{document.body.style.overflow=old;window.removeEventListener("keydown",esc)};
 },[full]);
 const hits=rows.flatMap((b,j)=>b.events.includes(filter)?[j]:[]);
 function move(j:number){select(rows[j].time);api.current?.focus(j)}
 return <div className={"paChart"+(full?" paFocus":"")}>
 <div className="paTools"><label>Highlight a setup<select value={filter} onChange={e=>{
  const key=e.target.value;setFilter(key);const last=rows.map(b=>b.events.includes(key)).lastIndexOf(true);if(last>=0)move(last);
 }}><option value="">All detected events</option>
 {Object.entries(groups).map(([k,ev])=><optgroup key={k} label={k}>{ev.map(e=><option key={e} value={e}>{e} · {rows.filter(b=>b.events.includes(e)).length}</option>)}</optgroup>)}</select></label>
 <div className="paActions">
 <button type="button" aria-label="Zoom out" onClick={()=>api.current?.zoom(1.35)}><Minus size={18}/></button>
 <button type="button" aria-label="Zoom in" onClick={()=>api.current?.zoom(.75)}><Plus size={18}/></button>
 <button type="button" onClick={()=>{select("");api.current?.latest()}}>Latest</button>
 <button type="button" aria-label={full?"Close expanded chart":"Expand chart"} onClick={()=>expand(!full)}>{full?<Minimize2 size={18}/>:<Maximize2 size={18}/>}</button>
 </div></div>
 <div className="paBands"><button type="button" aria-pressed={!hidden.includes("daily")} onClick={()=>hide(hidden.includes("daily")?hidden.filter(h=>h!=="daily"):[...hidden,"daily"])}>Daily H/L</button>{Object.entries(palette).map(([z,color])=><button type="button" key={z} aria-pressed={!hidden.includes(z)} onClick={()=>hide(hidden.includes(z)?hidden.filter(h=>h!==z):[...hidden,z])}><i style={{background:color}}/>{z}</button>)}</div>
 <div className="paQuote"><strong>{new Date(stamp(r.time)*1000).toISOString().slice(0,16).replace("T"," ")} UTC</strong>{r.ohlc.map((v,j)=><span key={j}>{'OHLC'[j]} <b>{fmt(v)}</b></span>)}</div>
 <div className="paQuote"><b style={{color:"#00756a"}}>Day high {fmt(levels[i].high)}</b><b style={{color:"#ae355e"}}>Day low {fmt(levels[i].low)}</b> UTC · through selected bar
 {flags.length>0&&<button type="button" className="textbtn" onClick={()=>move(flags.find(n=>n>i)??flags[0])}>⚠ {flags.length} unusual · Next →</button>}
 {!r.forming&&levels[i].warning}</div>
 <div ref={plot} className="paCanvas" aria-label="Interactive price action candles"/>
 <div className="paBar"><button type="button" aria-label="Previous candle" className="btn" disabled={!i} onClick={()=>move(i-1)}>←</button><input aria-label="Inspect candle" type="range" min={0} max={rows.length-1} value={i} onChange={e=>move(+e.target.value)}/><button type="button" aria-label="Next candle" className="btn" disabled={i===rows.length-1} onClick={()=>move(i+1)}>→</button></div>
 {filter&&<p>{hits.length} matches in {rows.length} bars. {!!hits.length&&<button type="button" className="textbtn" onClick={()=>move(hits.find(n=>n>i)??hits[0])}>Next match →</button>}</p>}
 <div className="paInfo"><strong>Bar {i+1}/{rows.length} · {r.forming?"Forming · patterns pending close":r.events.join(" · ")||"No pattern detected"}</strong>
 {Object.entries(r.zones).map(([z,a])=><div key={z}>{z} · {fmt(a[0])} – {fmt(a[1])}</div>)}</div>
 <small>Daily levels use available bars and may start mid-day. Amber marks show flat candles or ranges and opening gaps over 6× the prior 20-bar median range. Review before excluding any bar.</small>
 {market&&frame&&<FeedCheck market={market} frame={frame} bars={live?bars.slice(0,-1):bars} live={live}/>}
 <small>Drag to pan · Pinch or scroll to zoom · Drag the price scale to resize · Tap to inspect. Arrows mark filtered events or structure breaks and sweeps. Dots mark other events.</small>
 <div className="vaCredit"><a href="https://www.tradingview.com/" target="_blank" rel="noopener noreferrer">TradingView Lightweight Charts™ © 2026 TradingView, Inc.</a></div>
 </div>
}
