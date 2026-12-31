"use client";
import { useState, useEffect } from "react";
import { ArrowRight, Copy } from "lucide-react";
import type { SupabaseClient } from "@supabase/supabase-js";
import {Attachment,info} from "./archive";
import { defaultsFor } from "./audit";
import { PriceAction } from "./price-action";
import { Custom } from "./custom";
import catalog from "./starters.json";
const { groups, starters } = catalog;

const endpoint = process.env.NEXT_PUBLIC_BACKTEST_API?.replace(/\/$/, "");
const enabled =
  endpoint &&
  /^https:\/\/[a-z\d.-]+$|^http:\/\/(localhost|127\.0\.0\.1):\d+$/.test(
    endpoint,
  );
type Review = {
  review: string;
  remaining: number | null;
  rules: string[];
  assumptions: { field: string; value: unknown; reason: string }[];
  direction: string;
  source: string;
  period: string;
  risk: { capital: number; risk_per_trade_pct: number };
};
const defaults = {
  archive:false,
  name: starters[0].name,
  text: starters[0].prompt.replace("NAS100 ", "").replace("on 1h ", ""),
  market: "NAS100",
  timeframe: "1h",
  years: 2,
  spread: 1,
  slippage: 0.5,
  commission: 0,
  holdout: 30, repair:false,paired:false,min_weekly:0, cooldown:0, session:"Any", zones:"standard",
};
export type Idea = typeof defaults;
export function Builder({
  duplicate,
  initial,
  restore,
  locked,
  updatePlan,
  db,
  uid,
  home,
}: {
  duplicate?: import("./research").Run;
  initial: number;
  restore: boolean;
  locked: boolean;
  updatePlan: () => void;
  db?: SupabaseClient;
  uid?: string;
  home: (result?: import("./research").Outcome) => void;
}) {
  const [editing, composing] = useState(false);
  const [search, find] = useState("");
  const source = duplicate?.execution_assumptions,
    cost = source?.cost_model,
    years = duplicate?.full_metrics?.data_coverage as
      { requested_years?: number } | undefined;
  const draftKey = uid ? "va-builder:" + uid : "";
  const [idea, setIdea] = useState<Idea>(() => {
    if (restore && draftKey) {
      try {
        const restored = JSON.parse(sessionStorage.getItem(draftKey) || "null");
        const saved = restored && {archive:false,repair:false,paired:false,min_weekly:0,cooldown:0, session:"Any",zones:"strict", ...restored};
        if (saved && Object.entries(defaults).every(([k,v]) => typeof saved[k] === typeof v || (typeof v === "number" && saved[k] === null))
            && Object.values(groups).flat().includes(saved.market)) return Object.fromEntries(Object.entries(saved).map(([k,v])=>[k,v ?? NaN])) as Idea;
      } catch { /* Start fresh when storage is unavailable. */ }
    }
    return duplicate
        ? {
            ...defaults,
            market: duplicate.market,
            timeframe: duplicate.timeframe,
            years: years?.requested_years || 2,
            text: duplicate.source_text || "",
            spread: cost?.spread_points ?? 1,
            slippage: cost?.slippage_points_per_side ?? 0.5,
            commission: cost?.commission_per_unit_round_turn ?? 0,
            holdout: source?.holdout_pct ?? 30,
            zones:"strict", ...source?.input,
            name: duplicate.strategy_name.slice(0, 82) + " · copy",
          }
        : initial
          ? {
              ...defaults,
              name: starters[initial].name,
              text: starters[initial].prompt,
              timeframe: starters[initial].timeframe,
              market: starters[initial].market,
              years: initial === 2 ? 10 : 2,
            }
          : defaults;
    }),
    [review, setReview] = useState<Review>(),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [copy, setCopy] = useState(false),
    [accepted, setAccepted] = useState(false);
  const [category, choose] = useState("");
  const [storageError, storageFailed] = useState(false);
  useEffect(() => {
    if (!draftKey) return;
    try {
      sessionStorage.setItem(draftKey, JSON.stringify(idea));
      storageFailed(false);
    } catch { storageFailed(true); }
  }, [draftKey, idea]);
  const clean = (v:string) => v.toLowerCase().replace(/[^a-z0-9]/g, "");
  const terms: Record<string,string> = {XAUUSD:"gold",XAGUSD:"silver",WTI:"crude oil",BRENT:"brent oil",NAS100:"nasdaq 100 us100 ndx",SPX500:"sp500 us500",US30:"dow jones",BTCUSD:"bitcoin",ETHUSD:"ethereum",GC:"gold futures",CL:"crude oil futures"};
  const results = Object.entries(groups).map(([group, symbols]) => ({
    group, symbols: symbols.filter(symbol => (!category || category === group) &&
      [group, symbol, terms[symbol] || "", group === "Forex" ? "fx" : group === "Commodities" ? "commodity" : ""].some(term => clean(term).includes(clean(search))))
  })).filter(group => group.symbols.length);
  const [file,attach]=useState("");
  const archive=info(idea.market,idea.timeframe);
  const large=!!(idea.archive && archive && archive.windows[idea.years]>18000);
  function update(change: Partial<typeof defaults>) {
    const next={ ...idea, ...change };
    if(next.market!==idea.market||next.timeframe!==idea.timeframe||idea.archive!==next.archive){
      attach("");
      if(next.market!==idea.market||next.timeframe!==idea.timeframe)next.archive=false;
      if(next.timeframe!=="1d")next.years=next.archive?2:["5m","15m"].includes(next.timeframe)?1:Math.min(2,next.years);
    }
    if(next.archive&&(info(next.market,next.timeframe)?.windows[next.years]||0)>18000){
      next.repair=false;next.paired=false;next.min_weekly=0;
    }
    setIdea(next);
    setReview(undefined);
    setAccepted(false);
    setError("");
    setCopy(false);
  }
  function selectMarket(market: string) {
    const { spread, slippage } = defaultsFor(market);
    update({ market, spread, slippage, commission: 0 });
    find("");
    choose("");
  }
  async function request() {
    if (editing || locked || busy || !db || !uid || !enabled) return;
    if(idea.archive&&(!archive||!archive.windows[idea.years]||(archive.file_required&&!file))){
      setError("Attach the verified archive for this instrument or choose provider history.");return;
    }
    setBusy(true);
    setError("");
    try {
      const {
        data: { session },
      } = await db.auth.getSession();
      if (!session || session.user.id !== uid) {
        setError("Please sign in again.");
        return;
      }
      const res = await fetch(endpoint + (review ? "/run" : "/review"), {
        method: "POST",
        headers: {
          Authorization: "Bearer " + session.access_token,
          "Content-Type": "application/json",
        },
        redirect: "error",
        cache: "no-store",
        signal: AbortSignal.timeout(105000),
        body: JSON.stringify(
          review ? { idea, ...(idea.archive&&file?{attachment:file}:{}), review: review.review, approved: accepted } : idea,
        ),
      });
      const data = await res.json();
      if (!res.ok) {
        if (res.status === 402) updatePlan();
        setReview(undefined);
        setAccepted(false);
        setError(
          typeof data.detail === "string"
            ? data.detail
            : "Check the rule text and numerical settings.",
        );
        return;
      }
      if (review) {
        if (!data.record_hash) throw Error();
        setReview(undefined);
        setAccepted(false);
        home({ hash: data.record_hash, reused: data.reused === true });
      } else {
        if (!data.review) throw Error();
        setReview(data);
        requestAnimationFrame(() =>
          document
            .getElementById("confirm")
            ?.scrollIntoView({ block: "start" }),
        );
      }
    } catch {
      setError(
        review
          ? "Save status unknown. Check My dashboard before retrying."
          : "The backtest server did not respond. Please retry.",
      );
      setReview(undefined);
      setAccepted(false);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="build">
      <div className="heading">
        <div>
          <h1>Strategy builder</h1>
          <p>{storageError ? "Draft storage unavailable." : "Draft saved in this tab. Review rules again after a reload."}</p>
        </div>
      </div>
      <form
        aria-busy={busy}
        onSubmit={(e) => {
          e.preventDefault();
          void request();
        }}
      >
        <fieldset disabled={busy}>
          <section>
            <h2>1. Choose a market</h2>
            <p>{Object.values(groups).flat().length} symbols · Select a group to browse or search directly.</p>
            <div className="assetGroups">{Object.entries(groups).map(([g,items]) =>
              <button type="button" key={g} aria-pressed={category===g} onClick={()=>{choose(category===g?"":g);find("")}}>
                {g==="Forex"?"Forex (FX)":g} <small>{items.length}</small>
              </button>)}</div>
            <label>Find a market<input type="search" value={search} placeholder="EUR/USD, gold, MNQ, Nasdaq…" onChange={e=>{find(e.target.value);choose("")}} /></label>
            {(search.trim() || category) && <div className="hits">
              {!results.length && <p>No matching symbol. Try a ticker or select a group.</p>}
              {results.map(({group,symbols})=><div key={group}><b>{group}</b>{symbols.map(symbol=>
                <button type="button" key={symbol} className="btn" aria-pressed={idea.market===symbol} onClick={()=>selectMarket(symbol)}>{symbol}</button>)}</div>)}
            </div>}
            <div className="fields">
              <label>
                Market
                <select
                  value={idea.market}
                  onChange={(e) => selectMarket(e.target.value)}
                >
                  {Object.entries(groups).map(([g, items]) => (
                    <optgroup key={g} label={g}>
                      {items.map((s) => (
                        <option key={s} value={s}>
                          {s} · {defaultsFor(s).unit}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                </select>
              </label>
              <label>
                Timeframe
                <select
                  value={idea.timeframe}
                  onChange={(e) =>
                    update({
                      timeframe: e.target.value, session:e.target.value==="1d"?"Any":idea.session,
                      years:
                        ["5m","15m"].includes(e.target.value)
                          ? 1
                          : e.target.value === "1d"
                            ? idea.years
                            : Math.min(2, idea.years),
                    })
                  }
                >
                  {["5m", "15m", "1h", "4h", "1d"].map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </select>
              </label>
              <label>
                History
                <select
                  disabled={!idea.archive&&["5m","15m"].includes(idea.timeframe)}
                  value={!idea.archive&&["5m","15m"].includes(idea.timeframe) ? 0 : idea.years}
                  onChange={(e) => update({ years: +e.target.value })}
                >
                  {(idea.archive&&archive ? Object.keys(archive.windows).map(Number) : ["5m","15m"].includes(idea.timeframe)
                    ? [0]
                    : idea.timeframe === "1d"
                      ? [1, 2, 5, 10]
                      : [1, 2]
                  ).map((y) => (
                    <option key={y} value={y}>
                      {y ? y + "y" : "60d + cache"}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {archive&&<label className="approve"><input type="checkbox" checked={idea.archive} onChange={e=>update({archive:e.target.checked})}/> Use multi-year archive · ends {archive.end}</label>}
            {idea.archive&&archive?<Attachment key={idea.market+idea.timeframe} market={idea.market} tf={idea.timeframe} years={idea.years}
                attach={v=>{attach(v);setReview(undefined);setAccepted(false);setError("")}}/>:
              <p>Provider history varies by symbol. For multi-year intraday archives select EURUSD, GBPUSD or XAUUSD. NQ and MNQ require the private research pack. Intraday gaps and broker price differences are possible.</p>}
          </section>
          <section>
            <h2>2. Strategy rules</h2>
            {duplicate && (
              <p>
                Copied draft · Check the original rules and costs before
                running. Historical coverage can change.
              </p>
            )}
            <p>Choose an example or write your own rules. Changing examples keeps your market and costs.</p>
            <fieldset disabled={busy} style={{padding:0,margin:0,border:0,minWidth:0}}>
            <label>Supply and demand zones
              <select value={idea.zones} onChange={e=>update({zones:e.target.value})}>
                <option value="standard">Standard · 3 zones per side · 50 bars</option>
                <option value="early">Early · 0.5 ATR breakout · 50 bars</option>
                <option value="strict">Strict · latest zone · 20 bars</option>
              </select>
            </label>
            <PriceAction attachment={file} key={[uid,idea.zones,idea.market,idea.timeframe,idea.years,idea.archive,!!file].join("|")} db={db} uid={uid} idea={idea} editing={editing} apply={(name,text)=>update({text,name:name+" · "+idea.market})}/>
            <Custom toggle={composing} apply={text=>update({text,name:"Custom strategy · "+idea.market})}/>
            </fieldset>
            <details><summary style={{cursor:"pointer",fontWeight:600}}>Starter examples &amp; blank strategy</summary>
            <div className="templates">
              {starters.map((s, i) => (
                <button
                  type="button"
                  className="btn"
                  key={s.id}
                  onClick={() =>
                    update({
                      name: s.name,
                      text: i
                        ? s.prompt
                        : s.prompt.replace("NAS100 ", "").replace("on 1h ", ""),
                    })
                  }
                >
                  {
                    [
                      "EMA reclaim",
                      "Channel breakout",
                      "RSI pullback",
                      "Bollinger squeeze",
                    ][i]
                  }
                </button>
              ))}
              {[
                ["EMA crossover","Trade long when EMA9 crosses above EMA21. Use ATR14 with a 1.5 ATR stop, target 2R, risk 0.5%, account 25000."],
                ["Resistance retest","VA-006: Resistance break and first retest"],
                ["Demand-zone retest","VA-008: Fresh demand-zone first retest"],
                ["Write my own",""]
              ].map(([label,text]) => <button key={label} type="button" className="btn"
                onClick={() => update({name:text ? label : "",text})}>{label}</button>)}
            </div>
            </details>
            <label>
              Strategy name
              <input
                required
                maxLength={90}
                value={idea.name}
                onChange={(e) => update({ name: e.target.value })}
              />
            </label>
            <label>
              Strategy description
              <textarea
                placeholder="Describe your entry, exit, stop and risk. Review the interpretation before running." rows={Math.min(16,Math.max(5,idea.text.split("\n").length))}
                minLength={8}
                required
                maxLength={1500}
                value={idea.text}
                onChange={(e) => update({ text: e.target.value })}
              />
            </label>
            <small>Leave risk blank to use 0.5% per trade. You can edit the rules before approval.</small>
            {starters.slice(1).map(
              (s) =>
                s.prompt === idea.text && (
                  <ul key={s.id}>
                    {s.rules.map((rule) => (
                      <li key={rule}>{rule}</li>
                    ))}
                  </ul>
                ),
            )}
          </section>
          <section>
            <h2>3. Trading costs &amp; holdout</h2>
            <p>
              Illustrative defaults only. Market changes reset costs. Enter
              broker estimates in raw price units (
              {defaultsFor(idea.market).unit}).
            </p>
            <div className="fields">
              {(["spread", "slippage", "commission", "holdout"] as const).map(
                (k, i) => (
                  <label key={k}>
                    {
                      [
                        "Spread in points",
                        "Slippage per side in points",
                        "Round-trip commission per unit",
                        "Holdout (%)",
                      ][i]
                    }
                    <input
                      type="number"
                      step={i === 3 ? 1 : "any"}
                      min={i === 3 ? 20 : 0}
                      max={i === 3 ? 40 : 10000}
                      required
                      value={Number.isNaN(idea[k]) ? "" : idea[k]}
                      onChange={(e) => update({ [k]: e.target.valueAsNumber })}
                    />
                  </label>
                ),
              )}
            </div>
            <div className="fields">
              <label>Cooldown bars after a stop
                <input type="number" required min={0} max={100} step={1} value={Number.isFinite(idea.cooldown)?idea.cooldown:""} onChange={e=>update({cooldown:e.target.valueAsNumber})}/>
              </label>
              <label>Entry session · local weekdays
                <select disabled={idea.timeframe==="1d"} value={idea.session} onChange={e=>update({session:e.target.value})}>
                  <option value="Any">Any time</option>
                  <option value="London">London · 08:00–17:00</option>
                  <option value="New York">New York · 09:30–16:00</option>
                  <option value="Tokyo">Tokyo · 09:00–18:00</option>
                </select>
              </label>
            </div>
            <p>Set 1 to block the next bar after a stop. Sessions filter intraday entry opens only. Exits can occur at any time.</p>
            <p className="audit"><b>Round trip · {estimate(idea)}</b><br/>
            Conservative fills · Stops can gap to the open. Targets are capped. If both levels are hit after opening between them, the stop takes priority.</p>
          </section>
          <section id="confirm">
            <h2>4. Run &amp; audit</h2>
            <label className="approve">
              <input type="checkbox" checked={idea.repair} disabled={busy||large} onChange={e=>update({repair:e.target.checked,paired:false,min_weekly:e.target.checked?idea.min_weekly:0})}/>
              Run Strategy Repair V6
            </label>
            {large&&<p>Repair supports up to 18,000 bars. Use a one- or two-year hourly archive for repair. Full backtests and diagnostics remain available.</p>}
            {idea.repair && <>
            <label>Minimum average closed trades per week
              <input type="number" min={0} max={100} step={1} required disabled={busy}
                value={Number.isFinite(idea.min_weekly)?idea.min_weekly:""}
                onChange={e=>update({min_weekly:e.target.valueAsNumber})}/>
            </label>
            <p>Zero disables the frequency target. Partial calendar weeks and weeks without trades count. Below 30 original development trades, changes are exploratory only.</p>
            <label className="approve">
              <input type="checkbox" checked={idea.paired} disabled={busy} onChange={e=>update({paired:e.target.checked})}/>
              Test pairs of changes
            </label>
            {idea.paired && <p>We can also test EMA50 confirmation, weekday sessions and changes to explicit ATR stops. We compare up to three pairs against their individual changes. The risk percentage stays fixed. A different stop can change position size.</p>}
            <p>We screen the reviewed changes against development signals and backtest up to five individual changes on histories of up to 18,000 bars. Only the strongest eligible change reaches the holdout. Your original stays saved. These checks are included in this run.</p><p>The stricter research screen needs two years of prices, 500 closed trades and a profit factor above 1.30 in both periods. A 60-day sample can only support exploration.</p></>}
            {!review && (
              <p>
                Review how the engine interpreted your rules before using a
                test.
              </p>
            )}
            {busy && (
              <div role="status">
                <progress />
                {review
                  ? " Loading history, testing costs and checking the holdout…"
                  : " Checking your session and interpreting the rules…"}
              </div>
            )}
            {review && (
              <>
                <h3>Confirm the interpreted rules</h3>
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    update({});
                    document
                      .querySelector<HTMLTextAreaElement>(".build textarea")
                      ?.focus();
                  }}
                >
                  Edit rules
                </button>
                <p>
                  {review.source} · {review.period} · {review.direction}
                </p>
                <ul>
                  {review.rules.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
                <p>
                  Starting balance {review.risk.capital} · Risk{" "}
                  {review.risk.risk_per_trade_pct}% per trade
                </p>
                {review.assumptions.length > 0 && <h3>Defaults to review</h3>}
                {review.assumptions.map((a, i) => (
                  <p key={i}>
                    <strong>{a.field} · {typeof a.value==="string"?a.value:JSON.stringify(a.value)}</strong> — {a.reason}
                  </p>
                ))}
                <label className="approve">
                  <input
                    type="checkbox"
                    checked={accepted}
                    onChange={(e) => setAccepted(e.target.checked)}
                    required
                  />
                  I approve these rules and assumptions.
                </label>
              </>
            )}
            {editing && <p role="status">Apply your custom rules or close the editor to use the current description.</p>}
            {error && <p role="alert">{error}</p>}
            {enabled ? (
              uid ? (
                locked ? (
                  <button
                    className="btn"
                    type="button"
                    onClick={() => window.scrollTo(0, 0)}
                  >
                    View subscription options
                  </button>
                ) : (
                  <button
                    className="btn primary"
                    disabled={editing || busy || (!!review && !accepted)}
                  >
                    {busy
                      ? "Working…"
                      : review
                        ? "Run and save"
                        : "Review rules"}{" "}
                    <ArrowRight size={16} />
                  </button>
                )
              ) : (
                <button
                  type="button"
                  className="btn primary"
                  onClick={() => home()}
                >
                  Sign in to review
                </button>
              )
            ) : (
              <>
                <p>
                  Testing is temporarily unavailable. Copy your rules before
                  refreshing this page.
                </p>
                <button
                  type="button"
                  className="btn"
                  onClick={async () => {
                    try {
                      await navigator.clipboard.writeText(idea.text);
                      setCopy(true);
                    } catch {
                      setError(
                        "Select the description above to copy it manually.",
                      );
                    }
                  }}
                >
                  <Copy size={15} />
                  {copy ? "Copied" : "Copy rules"}
                </button>
              </>
            )}
          </section>
        </fieldset>
      </form>
    </div>
  );
}

function estimate(i:Idea) {
 const multiplier:Record<string,number>={NQ:20,MNQ:2,ES:50,MES:5,CL:1000,MCL:100};
 const m=multiplier[i.market], cost=i.spread+2*i.slippage;
 if(!Number.isFinite(cost+i.commission))return "Enter all costs";
 if(m)return "$"+ +((cost*m+i.commission).toFixed(8))+" per whole contract. Trades below one contract are skipped.";
 if(groups.Forex.includes(i.market))return i.market.endsWith("USD")?"$"+ +(cost+i.commission).toFixed(9)+" per base unit":
     +cost.toFixed(9)+" "+i.market.slice(3)+" converted to USD plus $"+i.commission+" commission per base unit.";
 return +(cost+i.commission).toFixed(9)+" per research unit. Assumes one unit per point without currency or contract adjustments.";
}

