import {useState} from "react";
import {challenge,stress} from "./stress";
import type {Fill} from "./history";
export function StressPanel({fills,capital}:{fills:Fill[];capital:number}){
 const [result,set]=useState<ReturnType<typeof stress>>(),[rules,change]=useState([8,5,10]),[prop,report]=useState<ReturnType<typeof challenge>>(),[ran,mark]=useState(false);
 if(!(capital>0)||fills.length>10000)return <p>Stress tests require recorded starting capital and at most 10,000 fills.</p>;
 return <section><h2>Risk checks</h2>
 <p>Closed trades only. Open losses and intraday breaches can be larger.</p>
 {fills.length<30&&<p className="caution">Only {fills.length} trades. Treat these checks as illustrations.</p>}
 <button type="button" className="btn" onClick={()=>set(stress(fills,capital))}>Shuffle trades 1,000 times</button>
 {result&&<div className="audit" role="status"><strong>Median drawdown {result.median.toFixed(2)}% · 95th percentile {result.p95.toFixed(2)}%</strong>
 <p>{result.breach.toFixed(1)}% of shuffles reached 10% drawdown. This changes only the order of the same net cash results. It cannot estimate your probability of ruin.</p>
 <a className="textbtn" download="shuffled-drawdowns.csv" href={"data:text/csv;charset=utf-8,"+encodeURIComponent("max_drawdown_pct\n"+result.drawdowns.join("\n"))}>Download sorted drawdowns</a></div>}
 <details><summary style={{cursor:"pointer",marginTop:16}}>Prop challenge stress test</summary>
 <p>Replay overlapping windows of 20 active exit days, starting at {capital.toLocaleString()} account units. One phase, fixed net trade amounts, UTC day reset. All limits use the starting balance. No floating losses, trailing limits or fees beyond modeled trade costs.</p>
 <div style={{display:"flex",gap:12,flexWrap:"wrap"}}>{["Target %","Daily loss %","Total loss %"].map((label,i)=><label key={label} style={{flex:"1 1 125px"}}>{label}<input type="number" min={0.01} max={100} step="any" value={rules[i]||""} onChange={e=>{change(rules.map((v,j)=>j===i?Number(e.target.value):v));mark(false)}}/></label>)}</div>
 <button className="btn" type="button" disabled={rules.some(v=>!(v>0&&v<=100))} onClick={()=>{report(challenge(fills,capital,...rules as [number,number,number]));mark(true)}}>Replay challenge</button>
 {ran&&<p className="audit" role="status">{prop?.total?prop.total+" historical windows · "+prop.reached+" reached target · "+prop.stopped+" breached a loss limit · "+prop.expired+" unresolved. These overlapping outcomes are not pass probabilities.":"Requires 20 active exit days with timezone-stamped trades."}</p>}</details></section>
}
