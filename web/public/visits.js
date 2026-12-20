(()=>{
 // The shared consent cookie is only valid on the production domain.
 if(!['vectoralgoai.com','www.vectoralgoai.com','app.vectoralgoai.com'].includes(location.hostname))return;
 const lab=location.hostname==='app.vectoralgoai.com';
 const get=k=>document.cookie.split('; ').find(x=>x.startsWith(k+'='))?.slice(k.length+1);
 const set=(k,v,age)=>document.cookie=k+'='+v+'; Max-Age='+age+'; Domain=vectoralgoai.com; Path=/; Secure; SameSite=Lax';
 const url=new URL(location.href), params=url.searchParams;
 const known=['instagram','youtube','linkedin','facebook','x','tiktok','google','discord'];
 let host='';try{host=new URL(document.referrer).hostname}catch{}
 const src=params.get('utm_source')?.toLowerCase();
 const channel=known.includes(src)?src:known.find(x=>host===x+'.com'||host.endsWith('.'+x+'.com'))||({'t.co':'x','twitter.com':'x','youtu.be':'youtube'}[host])||(host?'other':'direct');
 const post=params.get('utm_content')||params.get('utm_campaign')||'untagged';
 let member,linked,loaded;
 function send(action){
  if(action!=='forget'&&get('va_opt')!=='yes')return;
  let visit=get('va_visit');
  if(!visit&&['forget','pulse'].includes(action))return;
  if(!visit||!/^[a-f0-9-]{36}$/.test(visit))visit=crypto.randomUUID();
  if(action!=='forget')set('va_visit',visit,1800);
  const args={visit,action,channel,post:/^[a-z0-9_-]{1,48}$/.test(post)?post:'untagged'};
  if(action==='link'){
   if(member&&linked!==visit){linked=visit;Promise.resolve(member.rpc('va_visit',args)).then(r=>{if(r.error)linked=null}).catch(()=>{linked=null})}
   return
  }
  fetch('https://rkzqbfwwzwytowxbbyfm.supabase.co/rest/v1/rpc/va_visit',{method:'POST',headers:{apikey:'sb_publishable_SAC7CdxiYEAvYmp33iKRGA_mi9Qg9hF','Content-Type':'application/json'},body:JSON.stringify(args),credentials:'omit',keepalive:true}).catch(()=>{});
 }
 function start(){
  if(get('va_opt')!=='yes')return;
  if(src&&known.includes(src)&&get('va_campaign')!==channel+'-'+post&&/^[a-z0-9_-]{1,48}$/.test(post)){
   set('va_visit','',0);set('va_campaign',channel+'-'+post,1800)
  }
  send(lab?'lab':'site');loaded=get('va_visit');if(member)send('link')
 }
 const box=document.createElement('div');
 box.innerHTML='<style>#vaConsent{position:fixed;bottom:14px;left:14px;z-index:99999;background:#fff;color:#122747;box-shadow:0 6px 26px #10264829;border:1px solid #c8d6ea;border-radius:14px;padding:16px;width:min(385px,calc(100vw - 28px));box-sizing:border-box;font:14px/1.45 system-ui;text-align:left}#vaConsent button,#vaPrefs{font:600 14px system-ui;cursor:pointer;background:#edf3ff;color:#194999;border:0;border-radius:8px;padding:10px 15px;margin:10px 6px 0 0}#vaPrefs{display:block;margin:10px auto}#vaConsent [hidden],#vaConsent[hidden]{display:none}</style><button id="vaPrefs">Analytics preferences</button><section id="vaConsent" aria-label="Optional analytics"><b>Allow optional analytics?</b><div>Help us measure visits, country, referral campaigns and backtests across VectorAlgoAI and Strategy Lab. We use a 30-minute visit cookie and link visits to your account when signed in. Visit records are cleared after 31 days on new activity. Your choice lasts 6 months. Change it in Analytics preferences.</div><button>Allow</button><button>Decline</button></section>';
 document.body.append(box);
 const panel=box.querySelector('section'),[prefs,yes,no]=box.querySelectorAll('button');
 panel.hidden=!!get('va_opt');
 prefs.onclick=()=>{panel.hidden=false;yes.focus()};
 yes.onclick=()=>{set('va_opt','yes',15552000);panel.hidden=true;start()};
 no.onclick=()=>{send('forget');set('va_opt','no',15552000);set('va_visit','',0);set('va_campaign','',0);panel.hidden=true;linked=null};
 document.addEventListener('click',e=>{const a=e.target.closest?.('a');if(!lab&&a?.hostname==='app.vectoralgoai.com'&&a.pathname==='/')send('click')},true);
 window.addEventListener('va-member',e=>{member=e.detail;if(member)send('link');else linked=null});
 window.addEventListener('va-preview',()=>send('sandbox'));
 window.dispatchEvent(new Event('va-ready'));
 start();
 let active=Date.now();
 for(const ev of ['pointerdown','keydown','scroll','visibilitychange'])document.addEventListener(ev,()=>{active=Date.now();if(!document.hidden&&get('va_opt')==='yes'&&(!get('va_visit')||loaded!==get('va_visit')))start()},{passive:true});
 setInterval(()=>{if(!document.hidden&&Date.now()-active<240000)send('pulse')},60000);
})();

