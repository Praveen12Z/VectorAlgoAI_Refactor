import {SampleMeters,RepairBars} from "./evidence-panel";
import { useEffect, useState } from "react";
import catalog from "./starters.json";
const {starters,groups}=catalog;
import type { Run } from "./research";
const key = "va-preview-count-v1";
const fields = [
  ["Net return", "total_return_pct", "%"],
  ["Drawdown", "max_drawdown_pct", "%"],
  ["Trades", "num_trades", ""],
  ["Profit factor", "profit_factor", ""],
  ["Win rate", "win_rate_pct", "%"],
];
type Scores = Record<string, unknown>;
type SampleStats = {n:number;mean?:number;without_best?:number|null;low?:number;high?:number;block?:number};
type Statistics = {
  version:string; development:SampleStats; holdout:SampleStats; reason?:string;
  models?:{train:number;test:number;brier:number;base_brier:number;rmse:number;base_rmse:number};
};
function StatisticalAudit({report}:{report:NonNullable<Run["repair"]>}) {
  const s = (report as {statistics?:Statistics}).statistics;
  if(s?.version!=="risk-models-1" || !Number.isInteger(s.development?.n) || !Number.isInteger(s.holdout?.n)) return null;
  const h=s.holdout, m=s.models;
  const format=(x?:number|null)=>typeof x==="number"&&Number.isFinite(x)?x.toFixed(3):"—";
  const interval=(row:SampleStats)=>row.low!=null&&row.high!=null
    ? format(row.low)+" to "+format(row.high) : "Too few trades";
  const verdict=h.low==null || h.high==null ? "Fewer than 30 later trades. The sample is too small to estimate a range."
    : h.high<0 ? "The estimated range is entirely negative on later trades."
    : h.low<=0 ? "The range includes zero. A positive average is uncertain."
    : "The estimated range is positive on later trades. Check fresh data before relying on it.";
  return <div className="audit">
    <h3>Original strategy · Net result per trade</h3>
    <p>{verdict}</p>
    <div className="scroll" tabIndex={0} role="region" aria-label="Results table, scroll horizontally for more columns"><table>
      <thead><tr><th>Period</th><th>Trades</th><th>Mean R</th><th>Mean R without best trade</th><th>95% bootstrap range (R)</th></tr></thead>
      <tbody>{[s.development,h].map((row,i)=><tr key={i}>
        <td>{i?"Holdout":"Development"}</td><td>{row.n}</td><td>{format(row.mean)}</td>
        <td>{format(row.without_best)}</td><td>{interval(row)}</td>
      </tr>)}</tbody>
    </table></div>
    <p>1R is the initial risk on each trade. Results include modeled costs. The range estimates uncertainty in the average, not the next trade.</p>
    <details><summary>How the range is calculated</summary>
      <p>For each period with at least 30 trades we resample consecutive blocks of trades 2,000 times, wrapping at the end. Block length is the rounded cube root of the trade count. The middle 95% of averages is shown. This cannot account for new market conditions or repeated rule changes.</p>
    </details>
    <h3>Machine learning · Holdout check</h3>
    {m && [m.train,m.test,m.brier,m.base_brier,m.rmse,m.base_rmse].every(Number.isFinite) ? <>
      <p>Trained on {m.train} earlier trades and scored on {m.test} later trades. Lower error is better.</p>
      <div className="scroll" tabIndex={0} role="region" aria-label="Results table, scroll horizontally for more columns"><table><thead><tr><th>Prediction</th><th>Model error</th><th>Baseline error</th><th>Lower error</th></tr></thead>
      <tbody>{([["Win probability · Brier",m.brier,m.base_brier],["Net R · RMSE",m.rmse,m.base_rmse]] as const).map(([name,a,b])=>
        <tr key={name}><td>{name}</td><td>{format(a)}</td><td>{format(b)}</td><td>{format(a)===format(b)?"Similar":a<b?"Model":"Baseline"}</td></tr>)}</tbody></table></div>
      <p>Logistic and ridge regression use direction, price changes, volatility and candle range at the signal. Baselines use the earlier win rate and mean R. A lower error alone does not establish profitability. These checks never change trades.</p>
    </> : <p>{typeof s.reason==="string"?s.reason:"Model scores unavailable."}</p>}
  </div>;
}
function RepairEvidence({report}:{report:NonNullable<Run["repair"]>}) {
  if(report.version!==6) return null;
  const stress=report.original_stress, shuffle=report.holdout_shuffle;
  const breakdown=report.development_breakdown;
  return <>
    <StatisticalAudit report={report}/>
    {stress?.development && <Table rows={[
      ["Original development · 2× costs", stress.development],
      ...(stress.holdout ? [["Original holdout · 2× costs", stress.holdout] as [string,Scores]] : [])
    ]}/>}
    {shuffle && [shuffle.runs,shuffle.trades,shuffle.p50,shuffle.p95].every(Number.isFinite) &&
      <details><summary>Holdout drawdown across {shuffle.runs.toLocaleString("en-US")} trade shuffles</summary>
        <p>Median drawdown <b>{shuffle.p50.toFixed(2)}</b> · 95th percentile <b>{shuffle.p95.toFixed(2)}</b> account units.</p>
        <p>These simulations reorder the same {shuffle.trades} closed trades. They exclude losses inside open positions and cannot predict future losses.</p>
      </details>}
    {([["hour_utc","Entry hour (UTC)"],["exit_reason","Exit reason"],["direction","Direction"]] as const).map(([key,title])=>{
      const rows=Object.entries(breakdown?.[key]??{}).filter(([,v])=>v && [v.net,v.trades,v.losses].every(Number.isFinite));
      return rows.length ? <details key={key}><summary>Development results by {title.toLowerCase().replace("utc","UTC")}</summary>
        <div className="scroll" tabIndex={0} role="region" aria-label="Results table, scroll horizontally for more columns"><table><thead><tr><th>{title}</th><th>Trades</th><th>Losses</th><th>Net (account units)</th></tr></thead>
        <tbody>{rows.sort(([a],[b])=>a.localeCompare(b)).map(([k,v])=><tr key={k}><td>{key==="hour_utc"?k+":00":k}</td><td>{v.trades}</td><td>{v.losses}</td><td>{v.net.toFixed(2)}</td></tr>)}</tbody></table></div>
      </details> : null;
    })}
  </>;
}
function label(s: string) {
  if (/TOO SMALL|INSUFFICIENT/.test(s)) return "Too few trades for a verdict";
  if (/COSTS REQUIRED/.test(s)) return "Include trading costs";
  if (/DEVELOPMENT EDGE FAILED/.test(s)) return "Failed the development test";
  if (/FAILED|ADVERSE|DEGRADATION/.test(s))
    return "Did not hold up on later data";
  if (/PASS/.test(s)) return "Passed the historical checks";
  return s;
}
function metric(m: Scores, k: string, suffix: string) {
  const n = m?.[k];
  return typeof n === "number"
    ? n.toFixed(k === "num_trades" ? 0 : 2) + suffix
    : "—";
}
function Table({ rows }: { rows: [string, Scores][] }) {
  return (
    <>
    {rows.map(([name,m])=>typeof m?.num_trades==="number"&&m.num_trades<30?<p key={name} style={{color:"#884615"}}><strong>{name} · {m.num_trades} {m.num_trades===1?"trade":"trades"}.</strong> Fewer than 30 trades. Treat this sample as preliminary.</p>:null)}
    <div className="scroll" tabIndex={0} role="region" aria-label="Results table, scroll horizontally for more columns">
      <table>
        <thead>
          <tr>
            <th>Sample</th>
            {fields.map(([title]) => (
              <th key={title}>{title}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(([name, m], i) => (
            <tr key={i}>
              <td>{name}</td>
              {fields.map(([, k, s]) => (
                <td key={k}>{metric(m, k, s)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div></>
  );
}
type Reply = {
  equity?:number[];source?:string;
  status: string;
  dates: string[];
  metrics: Scores[];
  reason: string;
};
export function Guest({
  login,
  initial,
}: {
  login: () => void;
  initial: number;
}) {
  const [used, count] = useState(0),
    [choice, pick] = useState(initial),
    [market, ticker] = useState("NAS100"),
    [costs, set] = useState(1),
    [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [result, save] = useState<Reply>();
  useEffect(() => {
    try {
      count(Number(localStorage.getItem(key)) || 0);
    } catch {}
  }, []);
  async function run() {
    if (used >= 2 || busy) return;
    fail("");
    wait(true);
    try {
      const r = await fetch(process.env.NEXT_PUBLIC_BACKTEST_API + "/sandbox", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ starter: choice, market, costs }),
        signal: AbortSignal.timeout(105000),
      });
      if (!r.ok) {
        fail(
          r.status === 429
            ? "Another test is running. Please retry shortly."
            : "Daily history is unavailable. Try the other instrument. No preview used.",
        );
        return;
      }
      const data: Reply = await r.json();
      if (data.metrics.length !== 3) throw Error();
      save(data);
      window.dispatchEvent(new Event("va-preview"));
      count(used + 1);
      try {
        localStorage.setItem(key, String(used + 1));
      } catch {}
    } catch {
      fail(
        "The research service didn’t respond. Retry in a moment. No preview used.",
      );
    } finally {
      wait(false);
    }
  }
  return (
    <div className="build guest">
      <div className="heading">
        <div>
          <div className="code">
            GUEST PREVIEW · {Math.max(0, 2 - used)} OF 2 LEFT IN THIS BROWSER
          </div>
          <h1>{used >= 2 ? "Both guest tests complete" : "Try a strategy"}</h1>
          <p>
            {used >= 2 ? "Your two free account tests are separate from these previews." : "Pick a daily setup and market. Compare results before and after the holdout split."}
          </p>
        </div>
      </div>
      {used >= 2 && <button className="btn primary" onClick={login}>Sign in to test your own rules →</button>}
      <section>
        <fieldset hidden={used >= 2 && !result}
          disabled={busy || used >= 2}
          onChange={() => {
            save(undefined);
            fail("");
          }}
        >
          <div className="fields">
            <label>
              Strategy
              <select value={choice} onChange={(e) => pick(+e.target.value)}>
                {starters.map((s, i) => (
                  <option value={i} key={i}>
                    {
                      [
                        "EMA reclaim",
                        "Channel breakout",
                        "RSI pullback",
                        "Bollinger squeeze",
                      ][i]
                    }
                  </option>
                ))}
              </select>
            </label>
            <label>
              Market
              <select value={market} onChange={(e) => ticker(e.target.value)}>
                <option value="NAS100">NAS100 · Cash index proxy</option>
                <option value="EURUSD">EUR/USD</option>
                <option value="XAUUSD">Gold · Futures proxy</option>
                <option value="AAPL">AAPL · Apple</option>
                <option value="MNQ">MNQ · Futures proxy</option>
              </select>
            </label>
            <label>
              Round trip per unit
              <select value={costs} onChange={(e) => set(+e.target.value)}>
                {[1, 2].map((n) => (
                  <option key={n} value={n}>
                    {n}× · {+(n * ({AAPL:.02,MNQ:.75,NAS100:2,EURUSD:.0002,XAUUSD:.5}[market]??0)).toFixed(6)} price units
                  </option>
                ))}
              </select>
            </label>
          </div>
          <details>
            <summary>Review entry and exit rules</summary>
            <ul>
              {starters[choice].rules.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          </details>
          <p>
            One year of daily Yahoo Finance bars · Last 30% held out · 0.5% risk
            on 25,000 simulated units. Spread and slippage included. No
            commission. MNQ uses whole contracts at $2 per point. NAS100 and gold use research proxies.
          </p>
          {used < 2 && (
            <button className="btn primary" onClick={run}>
              {busy
                ? "Loading prices and testing both periods…"
                : "Run a free backtest"}
            </button>
          )}
        </fieldset>
        {busy && <progress aria-label="Testing strategy" style={{width:"100%"}}/>}
        {error && <p role="alert">{error}</p>}
        {result && (
          <div role="status" className="audit">
            <h2>{label(result.status)}</h2>
            <p>{result.reason}</p>
            <p>
              {result.dates.map((x) => x.slice(0, 10)).join(" – ")} ·
              Independent segment tests can have different trade counts.
            </p>
            <p>{result.source} · Stops can gap to the open. Targets are capped.</p>
            {result.equity && result.equity.length>1 && <Curve points={result.equity}/>}
            <Table
              rows={result.metrics.map((m, i) => [
                ["Full", "Development", "Holdout"][i],
                m,
              ])}
            />
          </div>
        )}
        {(used < 2 || result) && <div className="guestNext">
          <div><strong>Try your own rules</strong>
          <p>Get two free saved backtests, compare variants and export trades. No card required.</p></div>
          <button className={result ? "btn primary" : "btn"} onClick={login}>Sign in or create account →</button>
        </div>}
      </section>
    </div>
  );
}
export function auditKey(r: Run) {
  const a = r.execution_assumptions;
  const start = a?.holdout_start;
  return [
    r.market,
    r.timeframe,
    start || [r.data_start, r.data_bars, a?.holdout_pct].join("/"),
    r.data_end,
  ].join("|");
}
export function Audit({
  runs,
  run,
  copy,
}: {
  runs: Run[];
  run: Run;
  copy: (r: Run) => void;
}) {
  const [other, select] = useState("");
  const matches = runs.filter((r) => auditKey(run) === auditKey(r));
  const older = matches.filter((r) => r.created_at <= run.created_at).length;
  const candidate = runs.find((r) => r.id === other);
  const reason = run.full_metrics?.validation_reason;
  return (
    <>
      <div className="audit">
        <h2>{label(run.validation_status)}</h2>
        <p>
          {typeof reason === "string"
            ? reason
            : "Check the trade count and net return in each period before drawing conclusions."}
        </p>
        <details><summary>Compare trade counts and returns by period</summary><SampleMeters run={run}/>
        <Table rows={[["Full",run.full_metrics],["Development",run.development_metrics],["Holdout",run.holdout_metrics]]}/></details>
        <strong>
          Run #{older} on this{" "}
          {run.execution_assumptions?.holdout_start
            ? "holdout"
            : "historical split"}{" "}
          · {matches.length} in recent saved tests
        </strong>
        {matches.length > 1 && (
          <p className="caution">
            You’ve seen this period more than once. If you adjusted your rules
            after seeing it, use a fresh holdout before trusting the result.
          </p>
        )}
      </div>
      {run.repair && <section>
        <h2>Did changing the rules help?</h2>
        <strong>{run.repair.conclusion}</strong>
        <details><summary>See the {run.repair.trials.length} changes tested</summary><RepairEvidence report={run.repair}/>
        <RepairBars run={run}/>
        {run.repair.diagnosis?.length ? <><h3>What happened during development</h3>
          <ul>{run.repair.diagnosis.map((note,i)=><li key={i}>{note}</li>)}</ul></>:null}
        <p>Original rules preserved · {run.repair.trials.length} variations reviewed on development data.</p>
        {run.repair.paired===true && <p>A pair must earn more than either change alone with no deeper drawdown than either. Differences below are in percentage points (pp). Positive drawdown differences mean more risk.</p>}
        {run.repair.trials.length>0 && <>
          {run.repair.exploratory?<p>Compare trade counts only. No candidate can advance from this sample.</p>:<p>Requires 30 trades, positive net return, profit factor of at least 1.10 and drawdown within 25%. A change must raise return without deepening drawdown. {(run.repair.version??1)>=2?"We rank eligible changes by their median return improvement across three chronological windows.":"Highest eligible return wins."}</p>}
          <div className="scroll" tabIndex={0} role="region" aria-label="Results table, scroll horizontally for more columns"><table><thead><tr>{["Development","Net","Drawdown","Trades","Trades/week","Profit factor","Decision"].map(h=><th key={h}>{h}</th>)}</tr></thead>
          <tbody>{run.repair.trials.map((t,i)=><tr key={i}><td>{i+1}. {t.label}
          {t.parents && <div><b>Pair of {t.parents[0]+1} and {t.parents[1]+1}</b>
            {typeof t.return_gain_pp==="number"&&typeof t.drawdown_change_pp==="number"&&<div>Return vs higher return {t.return_gain_pp.toFixed(2)} pp<br/>Drawdown vs smaller drawdown {t.drawdown_change_pp.toFixed(2)} pp</div>}</div>}
          </td><td>{metric(t.metrics??{},"total_return_pct","%")}</td><td>{metric(t.metrics??{},"max_drawdown_pct","%")}</td><td>{metric(t.metrics??{},"num_trades","")}</td><td>{run.repair?.weeks && typeof t.metrics?.num_trades==="number"?(t.metrics.num_trades/run.repair.weeks).toFixed(2):"—"}</td><td>{metric(t.metrics??{},"profit_factor","")}</td><td>{run.repair?.selected===t.label?"Selected":t.reason}{typeof t.shortfall==="number"&&t.shortfall>0&&<div>{t.shortfall} trades short of target</div>}</td></tr>)}</tbody></table></div>
        </>}
        {(run.repair.version??1)>=2 && <details>
          <summary>How the checks work</summary>
          <p>We split development into three periods, starting each flat. Both strategies need ten trades per period. The change must earn a positive return and beat the original in at least two periods. We also check doubled costs and remove the best trade from net profit to see if the remaining trades still made money.</p>
          <p>Only one candidate reaches the holdout. Both versions need 30 trades there. These are screening rules, not a guarantee of future performance.</p>
          {run.repair.windows && <div className="scroll" tabIndex={0} role="region" aria-label="Results table, scroll horizontally for more columns"><table>
            <thead><tr><th>Net return</th><th>First third</th><th>Middle third</th><th>Last third</th><th>2× costs · full development</th></tr></thead>
            <tbody>{[{label:"Original",windows:run.repair.windows,stress:undefined},...run.repair.trials].map(t=>t.windows && <tr key={t.label}><td>{t.label}</td>{t.windows.map((w,i)=><td key={i}>{metric(w,"total_return_pct","%")} · {metric(w,"num_trades","")} trades</td>)}<td>{metric(t.stress??{},"total_return_pct","%")}</td></tr>)}</tbody>
          </table></div>}
          {run.repair.data_sha256 && <small style={{overflowWrap:"anywhere"}}>Repair v{run.repair.version} · Price data SHA-256 · {run.repair.data_sha256}</small>}
        </details>}
        </details>
        {run.repair.selected && <h3>{run.repair.selected}</h3>}
        {run.repair.holdout && <Table rows={[["Original holdout",run.holdout_metrics],["Candidate holdout",run.repair.holdout],...(run.repair.stress?[["Candidate · 2× costs",run.repair.stress] as [string,Scores]]:[])]}/>}
        {run.repair.patch && run.execution_assumptions?.input && <button className="btn" onClick={()=>copy({...run,execution_assumptions:{...run.execution_assumptions,input:{...run.execution_assumptions!.input!,...run.repair!.patch,repair:false,paired:false}}})}>Review candidate in builder</button>}
        <p>Repeated experiments can fit historical noise. A fresh period is required for confirmation.</p>
      </section>}
      <div className="between">
        {(run.execution_assumptions?.input || run.source_text) && (
          <button className="btn" onClick={() => copy(run)}>
            Duplicate &amp; edit
          </button>
        )}
        {runs.length > 1 && (
          <label>
            Compare with
            <select value={other} onChange={(e) => select(e.target.value)}>
              <option value="">Select a saved test</option>
              {runs
                .filter((r) => r.id !== run.id)
                .map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.strategy_name} · {r.market} · {r.record_hash.slice(0, 6)}
                  </option>
                ))}
            </select>
          </label>
        )}
      </div>
      {candidate && (
        <section>
          <h2>Side-by-side results</h2>
          {auditKey(candidate) !== auditKey(run) && (
            <p className="caution">
              Different instruments, timeframes or test windows. Compare with
              care.
            </p>
          )}
          <Table
            rows={[run, candidate].flatMap((r): [string, Scores][] => [
              [r.record_hash.slice(0, 6) + " · Full", r.full_metrics],
              [r.record_hash.slice(0, 6) + " · Holdout", r.holdout_metrics],
            ])}
          />
        </section>
      )}
    </>
  );
}
export function defaultsFor(s: string) {
  const group = Object.entries(groups).find(([, v]) => v.includes(s))?.[0];
  if (group === "Forex") {
    const pip = s.endsWith("JPY") ? 0.01 : 0.0001;
    return { spread: pip, slippage: pip / 2, unit: "rate · 1 pip = " + pip };
  }
  if (group === "Index futures")
    return { spread: 0.25, slippage: 0.25, unit: "points" };
  if (group === "Stocks" || group === "ETFs")
    return { spread: 0.01, slippage: 0.005, unit: "price / share" };
  if (group === "Crypto")
    return {
      spread: s === "BTCUSD" ? 5 : 0.01,
      slippage: s === "BTCUSD" ? 2.5 : 0.005,
      unit: "quote units",
    };
  if (group === "Commodities" || group === "Rates & currencies")
    return { spread: 0.1, slippage: 0.05, unit: "price units" };
  return { spread: 1, slippage: 0.5, unit: "points" };
}

function Curve({points}:{points:number[]}){
 const low=Math.min(...points),high=Math.max(...points),y=(v:number)=>112-102*(v-low)/(high-low||1);
 return <figure style={{margin:0}}><figcaption>Simulated cumulative P&amp;L · {points.length-1} closed trades · {points.at(-1)?.toFixed(2)} account units</figcaption>
 <svg viewBox="0 0 600 125" role="img" aria-label="Cumulative net profit by closed trade"><path d={"M4 "+y(0)+"H596"} stroke="#879dbc" strokeDasharray="5 5"/>
 <polyline fill="none" stroke="#245ad9" strokeWidth="3" points={points.map((v,i)=>[4+592*i/(points.length-1),y(v)].join(",")).join(" ")}/></svg></figure>
}

