import {useEffect,useState} from 'react';
import type {SupabaseClient} from '@supabase/supabase-js';
type Report={active:number;site:number;clicks:number;lab:number;newUsers:number;runs:number;paid:number;traders:number;guests:number;waitlist:number;channels:{source:string;campaign:string;visits:number;clicks:number;lab:number;previews:number;signups:number;activated:number}[];countries:{country:string;visits:number}[]};
export function Founders({db}:{db:SupabaseClient}){
 const [open,toggle]=useState(false),[days,range]=useState(7),[r,show]=useState<Report>(),[error,fail]=useState(false),[nonce,retry]=useState(0),[stamp,time]=useState('');
 const [post,name]=useState('launch'),[copied,mark]=useState('');
 useEffect(()=>{
  if(!open)return;
  let gone=false;
  async function load(){
   try{
    const {data,error}=await db.rpc('va_founders',{days});
    if(error||!data)throw Error();
    if(!gone){show(data);fail(false);time(new Date().toLocaleTimeString())}
   }catch{if(!gone){show(undefined);fail(true)}}
  }
  show(undefined);fail(false);load();
  const id=setInterval(()=>{if(!document.hidden)load()},60000);
  return ()=>{gone=true;clearInterval(id)}
 },[db,days,open,nonce]);
 return <section className="founderBox">
 <button className="fToggle" aria-expanded={open} onClick={()=>toggle(!open)}>Founder analytics <span>{open?'Close −':'View traffic →'}</span></button>
 {open&&<div className="fBody">
 <div className="fRow">{[1,7,30].map(n=><button key={n} aria-pressed={days===n} onClick={()=>range(n)}>{n===1?'Today':n+' days'}</button>)}<button onClick={()=>retry(x=>x+1)}>Refresh</button></div>
 {error?<p role="alert">Couldn’t load the owner report. Check your session and refresh.</p>:!r?<p>Loading analytics…</p>:<>
 <p>Rome calendar days · Updated {stamp} · Refreshes every minute</p>
 <div className="fCards">{[['Active · 5 min',r.active],['Website visits',r.site],['Lab link clicks',r.clicks],['Click rate',r.site?(100*r.clicks/r.site).toFixed(1)+'%':'—'],['Lab visits',r.lab],['Guest test visits',r.guests]].map(([k,v])=><div key={k}>{k}<b>{v}</b></div>)}</div>
 <p>Opted-in visits only. A visit can include both sites. Clicks and guest tests count once per visit. Recognised owner sessions are excluded. Tracking began 14 Dec 2026.</p>
 <h3>Account activity</h3>
 <div className="fCards">{[['New confirmed',r.newUsers],['Saved tests',r.runs],['Traders saving',r.traders],['Active Stripe plans now',r.paid],['Waitlist joins',r.waitlist]].map(([k,v])=><div key={k}>{k}<b>{v}</b></div>)}</div>
 <p>Account totals include people who declined analytics. Waitlist joins include all requests saved for distinct addresses.</p>
 <h3>Which posts bring traders?</h3>
 {r.channels.length?<div style={{overflowX:'auto'}}><table><thead><tr>{['Source','Post','Visits','Clicks','Lab','Guest test','Sign-ups','Saved first test'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{r.channels.map(x=><tr key={x.source+':'+x.campaign}><td>{x.source}</td><td>{x.campaign}</td><td>{x.visits}</td><td>{x.clicks}</td><td>{x.lab}</td><td>{x.previews}</td><td>{x.signups}</td><td>{x.activated}</td></tr>)}</tbody></table></div>:<p>No opted-in visits in this period yet.</p>}
 <p>Sign-ups count confirmed accounts created during a linked visit. The last column counts those accounts with a saved test. Direct includes missing referrers.</p>
 <h3>Visits by country</h3><p>{r.countries.map(c=>c.country+' · '+c.visits).join('   /   ')||'No visits yet'}</p><p>Unknown means no country code was supplied by the network.</p>
 </>}
 <h3>Social links</h3><label>Post label <input maxLength={48} value={post} onChange={e=>{name(e.target.value.toLowerCase().replace(/[^a-z0-9_-]/g,'-'));mark('')}}/></label>
 <p>Use a different label for each post. Keep personal information out of labels.</p>
 {['instagram','youtube','linkedin','x','tiktok','facebook','discord'].map(s=>{
 const url='https://www.vectoralgoai.com/?utm_source='+s+'&utm_medium=social&utm_campaign=early_access&utm_content='+(post||'launch');
 return <div key={s} className="fLink"><b>{s}</b><input aria-label={s+' URL'} readOnly value={url} onFocus={e=>e.target.select()}/><button onClick={async()=>{try{await navigator.clipboard.writeText(url);mark(s)}catch{mark('manual')}}}>{copied===s?'Copied':'Copy'}</button></div>})}
 {copied==='manual'&&<p>Select the link and copy it manually.</p>}</div>}
 </section>
}
