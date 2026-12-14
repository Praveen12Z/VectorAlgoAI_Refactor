"use client";
import {events,eventGroups,levels} from "./price-action";
import {useState} from "react";

const inputs = ["close","open","high","low","prevclose","prevhigh","prevlow","volume","EMA","SMA","RSI","ATR","highest","lowest","upper","lower","MACD","signal","ROC","stoch","volSMA","number"];
const periods = new Set(["EMA","SMA","RSI","ATR","highest","lowest","upper","lower","ROC","stoch","volSMA"]);
const operators = ["crosses above","crosses below",">","<",">=","<=","=="];
type Term = { kind:string; value:string };
type Row = { left:Term; op:string; right:Term; join:string };
const row=(down=false):Row=>({left:{kind:"close",value:"14"},op:down?"crosses below":"crosses above",right:{kind:"EMA",value:"20"},join:"AND"});
function term(x:Term) {return x.kind==="number"?x.value:x.kind+(periods.has(x.kind)?x.value:"")}
function Operand({label,x,on}:{label:string;x:Term;on:(v:Term)=>void}){
  return <div className="term"><select aria-label={label} value={x.kind} onChange={e=>on({kind:e.target.value,value:e.target.value==="number"?"50":"14"})}>{Object.entries(eventGroups).map(([label,choices])=><optgroup key={label} label={label}>{choices.map(k=><option key={k} value={k}>{k}</option>)}</optgroup>)}<optgroup label="Zone prices">{levels.map(k=><option key={k}>{k}</option>)}</optgroup><optgroup label="Prices & indicators">{inputs.map(i=><option key={i}>{i}</option>)}</optgroup></select>
    {(periods.has(x.kind)||x.kind==="number")&&<input aria-label={label+(x.kind==="number"?" value":" period")} type="number" step={x.kind==="number"?"any":1} value={x.value} onChange={e=>on({...x,value:e.target.value})}/>}</div>
}
export function Custom({apply,toggle}:{apply:(text:string)=>void;toggle:(open:boolean)=>void}){
 const [editing,edit]=useState(false);
 const [sets,set]=useState<Record<string,Row[]>>({Long:[row()],Short:[],"Exit long":[],"Exit short":[]});
 const [basis,stop]=useState("ATR14"),[amount,size]=useState("1.5"),[target,reward]=useState("2"),[risk,budget]=useState("0.5"),[balance,capital]=useState("25000"),[hold,limit]=useState("");
 const enabled=(key:string)=>!key.startsWith("Exit")||sets[key==="Exit long"?"Long":"Short"].length>0;
 const lines=Object.entries(sets).filter(([k,rs])=>enabled(k)&&rs.length).map(([k,rs])=>k+": "+rs.map((r,i)=>(i?r.join+" ":"")+term(r.left)+" "+r.op+" "+term(r.right)).join(" "));
 const text=[...lines,"Stop: "+amount+" "+basis,"Target: "+target+"R",...(hold?["Hold: "+hold+" bars"]:[]),"Risk: "+risk+"%","Account: "+balance].join("\n");
 const bad=!sets.Long.length&&!sets.Short.length||[amount,target,risk,balance].some(x=>!(+x>0))||Object.entries(sets).some(([k,rs])=>enabled(k)&&rs.some(r=>[r.left,r.right].some(x=>!x.value||(periods.has(x.kind)&&(!Number.isInteger(+x.value)||+x.value<2||+x.value>500)))));
 return <details className="compose" onToggle={e=>{edit(e.currentTarget.open);toggle(e.currentTarget.open)}}><summary>Build custom rules · Long &amp; short</summary><fieldset disabled={!editing} style={{border:0,padding:0,margin:0,minWidth:0}}>
 <p>Combine up to eight conditions per section. AND groups are evaluated before OR. Leave a side empty to turn it off. If both entries match, the engine skips the signal.</p>
 {Object.entries(sets).filter(([k])=>enabled(k)).map(([key,rows])=>{
 const save=(value:Row[])=>set({...sets,[key]:value});
 return <div key={key} className="block"><strong>{key}{key.startsWith("Exit")?" · optional":""}</strong>
 {rows.map((r,i)=>{
 const change=(patch:Partial<Row>)=>save(rows.map((v,j)=>i===j?{...v,...patch}:v));
 const id=key+" "+(i+1);
 return <div key={i} className="condition">{i>0&&<select aria-label={id+" connector"} value={r.join} onChange={e=>change({join:e.target.value})}><option>AND</option><option>OR</option></select>}
 <Operand label={id+" left"} x={r.left} on={left=>change(events.includes(left.kind)?{left,op:"==",right:{kind:"number",value:"1"}}:{left})}/>
 {events.includes(r.left.kind)?<b>is confirmed</b>:<> <select aria-label={id+" comparison"} value={r.op} onChange={e=>change({op:e.target.value})}>{operators.map(o=><option key={o}>{o}</option>)}</select>
 <Operand label={id+" right"} x={r.right} on={right=>change({right})}/></>}
 <button type="button" className="textbtn" aria-label={"Remove "+id} onClick={()=>save(rows.filter((_,j)=>i!==j))}>Remove</button></div>})}
 {rows.length<8&&<button type="button" className="btn" onClick={()=>save([...rows,row(key==="Short"||key==="Exit long")])}>+ Add {key.toLowerCase()} condition</button>}</div>})}
 <div className="fields"><label>Stop distance<input type="number" step="any" value={amount} onChange={e=>size(e.target.value)}/></label>
 <label>Stop unit<select value={basis} onChange={e=>stop(e.target.value)}>{["ATR14","ATR10","ATR20","points"].map(x=><option key={x}>{x}</option>)}</select></label>
 <label>Target (R)<input type="number" step="any" value={target} onChange={e=>reward(e.target.value)}/></label>
 <label>Risk (%)<input type="number" step="any" value={risk} onChange={e=>budget(e.target.value)}/></label>
 <label>Starting capital<input type="number" step="any" value={balance} onChange={e=>capital(e.target.value)}/></label>
 <label>Max bars (optional)<input type="number" value={hold} onChange={e=>limit(e.target.value)}/></label></div>
 <p>Highest and lowest use prior bars. Upper and lower are Bollinger bands (2 standard deviations). MACD uses 12/26 with a 9-period signal. Points are raw price units.</p>
 <pre>{text}</pre>
 {text.length>1500&&<p>Shorten the rules to 1,500 characters.</p>}
 {bad&&<p>Add an entry and complete the values. Indicator periods must be 2–500.</p>}
 <button type="button" className="btn primary" disabled={bad||text.length>1500} onClick={e=>{apply(text);e.currentTarget.closest("details")?.removeAttribute("open");document.querySelector<HTMLTextAreaElement>(".build textarea")?.focus()}}>Apply to strategy description ↓</button>
 <p>Apply to replace the description and save the draft in this tab. Only the description below is tested.</p>
 </fieldset></details>
}
