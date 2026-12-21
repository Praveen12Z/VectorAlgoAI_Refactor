import {useEffect,useRef} from "react";

const current = process.env.NEXT_PUBLIC_DASHBOARD_REVISION;
const parameter = "__va_build";
const valid = /^[0-9a-f]{12}$/;

// Only navigate after the dashboard HTML actually matches the manifest.
// This guards against partial uploads, stale caches and HTML fallback responses.
export async function nextDashboard(url: URL, revision: string, signal: AbortSignal) {
  const options = {cache:"no-store",credentials:"omit",redirect:"error",signal} as const;
  const manifest = new URL("/release.json",url.origin);
  manifest.searchParams.set("check",String(Date.now()));
  const response = await fetch(manifest,options);
  if (!response.ok) return;
  const next = (await response.json())?.revision;
  if (typeof next !== "string" || !valid.test(next) || next === revision ||
      url.searchParams.get(parameter) === next) return;
  const check = new URL("/",url.origin);
  check.searchParams.set(parameter,next);
  const html = await fetch(check,options);
  if (!html.ok || !(await html.text()).includes('name="va-release" content="'+next+'"')) return;
  const target = new URL(url);
  target.pathname = "/";
  target.searchParams.set(parameter,next);
  return target;
}

export function useDashboardRelease(uid: string | undefined, safeToResume: boolean) {
  const safe = useRef(safeToResume);
  safe.current = safeToResume;
  useEffect(()=>{
    if (!current || !valid.test(current)) return;
    const url = new URL(location.href);
    if (url.searchParams.get(parameter) === current) {
      url.searchParams.delete(parameter);
      history.replaceState(history.state,"",url);
    }
  },[]);
  useEffect(()=>{
    if (!uid || !current || !valid.test(current)) return;
    const revision = current;
    const controller = new AbortController();
    let pending = false;
    let initial = true;
    let interactions = 0;
    function interacted() { interactions++; }
    async function check() {
      if (pending || document.hidden || (!initial && !safe.current)) return;
      pending = true;
      const atLogin = initial;
      initial = false;
      const before = location.href;
      const started = interactions;
      try {
        const target = await nextDashboard(new URL(before), revision,
          AbortSignal.any([controller.signal,AbortSignal.timeout(8000)]));
        if (!target || interactions !== started || controller.signal.aborted || document.hidden || location.href !== before) return;
        // Don't interrupt edits, running research, open results or payment returns.
        if ((!safe.current && !atLogin) || document.querySelector("dialog[open], form[aria-busy=true]") ||
            target.searchParams.has("billing") || document.activeElement?.matches("textarea,input,select,[contenteditable=true]")) return;
        const key = "va-upgrade:"+revision;
        const previous = JSON.parse(sessionStorage.getItem(key) || "null");
        const version = target.searchParams.get(parameter);
        if (previous?.version === version && Date.now()-previous.at < 60000) return;
        sessionStorage.setItem(key,JSON.stringify({version,at:Date.now()}));
        location.replace(target.href);
      } catch {
        // An offline check must never interfere with authentication or a draft.
      } finally { pending = false; }
    }
    window.addEventListener("pointerdown",interacted,true);
    window.addEventListener("keydown",interacted,true);
    check();
    window.addEventListener("pageshow",check);
    document.addEventListener("visibilitychange",check);
    return ()=>{
      controller.abort();
      window.removeEventListener("pointerdown",interacted,true);
      window.removeEventListener("keydown",interacted,true);
      window.removeEventListener("pageshow",check);
      document.removeEventListener("visibilitychange",check);
    };
  },[uid]);
}
