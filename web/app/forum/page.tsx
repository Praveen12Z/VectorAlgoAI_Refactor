"use client";
import {useEffect,useState} from "react";
import {MessagesSquare, ArrowLeft, Plus, RefreshCw} from "lucide-react";
import {Login,useAccount} from "../account";
import "./forum.css";
type Post={id:string;parent:string|null;category:string;title:string;body:string;posted:string;mine:boolean;team:boolean;approved:boolean};
export default function Forum(){
 const {db,user,checking,logout}=useAccount(()=>{});
 const [topic,select]=useState<Post>(),[rows,setRows]=useState<Post[]>([]),[mod,setMod]=useState(false),[page,setPage]=useState(0),[revision,reload]=useState(0),[loading,load]=useState(true),[busy,wait]=useState(false),[compose,show]=useState(false),[error,fail]=useState(""),[notice,tell]=useState("");
 const refresh=()=>reload(x=>x+1);
 function open(post?:Post){select(post);setPage(0);show(false);tell("");fail("");setRows([]);window.scrollTo(0,0)}
 useEffect(()=>{if(!user)open();setMod(false)},[user?.id]);
 useEffect(()=>{
 if(!db||checking)return;
 let active=true;load(true);fail("");
 db.rpc("va_forum",{item:topic?.id??null,skip_rows:page*20}).then(({data,error})=>{
 if(!active)return;
 load(false);
 if(error){fail("Discussions couldn’t load. Please refresh.");setRows([]);return}
 setRows(data.rows);setMod(data.moderator);
 });
 return ()=>{active=false};
 },[db,checking,topic,page,revision,user?.id]);
 async function act(op:string,item:string|null,form?:HTMLFormElement){
 if(!db||busy)return;
 if(op==="remove"&&!confirm("Remove this post and any replies permanently?"))return;
 wait(true);fail("");tell("");
 const args=form?Object.fromEntries(new FormData(form)):{};
 const {error}=await db.rpc("va_forum",{op,item,...args});
 wait(false);
 if(error){fail(error.message.includes("Posting limit")?"Please wait ten minutes before posting again.":"Couldn’t save. Check your sign-in and try again.");return}
 if(form){show(false);setPage(0);tell(mod?"Published.":"Thanks. Your post is awaiting review before publication.")}
 refresh();
 }
 return <div className="feedbackBoard">
 <nav><a href="https://www.vectoralgoai.com/">Vector Algo<span>AI</span></a><a href="/">Strategy Lab ↗</a>{user&&<button onClick={logout}>Sign out</button>}</nav>
 <section className="intro"><MessagesSquare size={28}/><h1>Feedback forum</h1><p>Found a missed entry, a confusing chart or a feature you need? Tell us what happened.</p></section>
 {topic&&<><button className="btn" onClick={()=>open()}><ArrowLeft size={16}/> All discussions</button><article><b>{topic.category}</b><h2>{topic.title}</h2><p>{topic.body}</p></article></>}
 <div className="tools"><h2>{topic?"Replies":"Discussions"}</h2><button className="btn" aria-label="Refresh discussions" onClick={refresh}><RefreshCw size={16}/></button><button className="btn primary" onClick={()=>show(!compose)}>{!compose&&<Plus size={16}/>}{compose?"Cancel":topic?"Reply":"New post"}</button></div>
 {compose&&<article><h2>{user?(topic?"Add a reply":"Start a discussion"):"Sign in to post for free"}</h2>
 <p>Posts are public after review. Keep personal details, account numbers and private strategies out of your post.</p>
 {checking?"Checking sign-in…":!db?"Sign-in unavailable":!user?<Login db={db}/>:<form onSubmit={e=>{e.preventDefault();void act("post",topic?.id??null,e.currentTarget)}}>
 {!topic&&<><label>Category<select name="kind"><option>Bug</option><option>Idea</option><option>Question</option></select></label><label>Title<input name="heading" required minLength={4} maxLength={100} placeholder="Summarise your feedback"/></label></>}
 <label>{topic?"Reply":"Details"}<textarea name="message" rows={5} required minLength={5} maxLength={1500} placeholder="What did you expect? What happened instead?"/></label>
 <button className="btn primary" disabled={busy}>{busy?"Submitting…":mod?"Publish":"Submit for review"}</button></form>}</article>}
 {notice&&<p role="status">{notice}</p>}{error&&<p role="alert">{error}</p>}
 {loading?<p>Loading discussions…</p>:!rows.length&&!error?<article><h2>{topic?"No replies yet":"Start the first discussion"}</h2><p>{topic?"Share what you’ve seen.":"Report a bug, suggest an improvement or ask how a test works."}</p></article>:rows.slice(0,20).map(p=><article key={p.id}>
 <small><b>{p.category}</b> {p.team?"VectorAlgoAI team":p.mine?"You":"Trader"} · {new Date(p.posted).toLocaleDateString()} {!p.approved&&" · Awaiting review"}</small>
 {p.title&&<h2>{p.title}</h2>}<p>{p.body}</p>
 <div className="actions">{!topic&&p.approved&&<button onClick={()=>open(p)}>View discussion →</button>}
 {mod&&!p.approved&&<button disabled={busy} onClick={()=>act("approve",p.id)}>Approve</button>}
 {(mod||(p.mine&&(!p.approved||p.parent)))&&<button disabled={busy} onClick={()=>act("remove",p.id)}>Remove</button>}</div>
 </article>)}
 <div className="actions">{page>0&&<button onClick={()=>setPage(page-1)}>← Newer</button>}{rows.length>20&&<button onClick={()=>setPage(page+1)}>Older →</button>}</div>
 </div>
}
