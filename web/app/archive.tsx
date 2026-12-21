import {useState} from "react";
import index from "./intraday.json";
type Info={source:string;notice:string;rows:number;start:string;end:string;windows:Record<string,number>;bytes:number;sha256:string;file_required?:boolean};
export const info=(market:string,tf:string):Info|undefined=>(index as Record<string,Info>)[market+"_"+tf];

export function Attachment({market,tf,years,attach}:{market:string;tf:string;years:number;attach:(text:string)=>void}){
 const meta=info(market,tf);
 const [message,set]=useState("");
 const [loading,busy]=useState(false);
 if(!meta)return null;
 async function check(file?:File){
  attach("");set("");if(!file||!meta)return;
  busy(true);
  try{
   if(file.size!==meta.bytes)throw Error();
   const buf=await file.arrayBuffer();
   const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",buf)),n=>n.toString(16).padStart(2,"0")).join("");
   if(hash!==meta.sha256)throw Error();
   const bytes=new Uint8Array(buf);let binary="";
   for(let p=0;p<bytes.length;p+=16384)binary+=String.fromCharCode(...bytes.subarray(p,p+16384));
   attach(btoa(binary));set("Verified · "+file.name);
  }catch{set("File mismatch. Select the original compressed file for this market and timeframe.")}
  finally{busy(false)}
 }
 return <div className="archivePick">
 <b>{market} · {tf} · {meta.windows[years]?.toLocaleString("en-US")} bars</b>
 <p>{years} years ending {meta.end} UTC · {meta.source}</p><p>{meta.notice}</p>
 {!meta.file_required&&<p><a href="https://huggingface.co/datasets/Yllvar/fx-historical-data" target="_blank" rel="noreferrer">Dataset</a> · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">CC BY 4.0</a> · Trimmed to the chosen period{tf==="4h"?", aggregated from hourly bars":""}.</p>}
 <label>{meta.file_required?"Attach the private research file":"Optional file if the provider is offline"} · {market}_{tf}.csv.gz
 <input disabled={loading} type="file" accept=".gz" onChange={e=>void check(e.target.files?.[0])}/></label>
 <small role="status">{loading?"Checking file…":message}</small>
 <p>Files are sent to the research API when you run a test or load bars. Saved tests include candle and trade history. Reattach after a reload.</p>
 </div>
}
