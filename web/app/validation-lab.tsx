"use client";
import { useEffect, useRef, useState } from "react";
import type { SupabaseClient } from "@supabase/supabase-js";
import type { Run } from "./research";
import { FlaskConical, Download } from "lucide-react";

type Performance = {
  trades: number;
  net: number;
  drawdown: number;
  fees: number;
};
type Sample = {
  n: number;
  mean?: number;
  low?: number;
  high?: number;
  dd50?: number;
  dd95?: number;
  breach?: number;
  block?: number;
  cases: (Performance & { factor: number })[];
};
type Grid = {
  days: number;
  trials: number;
  cells: (Performance & {
    stop: number;
    target: number;
    p: number;
    adjusted: number;
  })[];
  folds: (Performance & {
    train: string;
    through: string;
    start: string;
    end: string;
    baseline: number;
    pick: number | null;
  })[];
  combined: Performance | null;
  dsr: null | {
    probability: number;
    winner: number;
    sharpe: number;
    hurdle: number;
  };
  pbo: null | { probability: number; dropped: number };
};
type Basket = Performance & {
  days: number;
  start: string;
  end: string;
  missing: number[];
  weights: number[];
  legs: (Performance & { market: string; hash: string })[];
  components: Performance[];
  correlation: (number | null)[][];
};
type Position = {
  direction: string;
  entry_price: number;
  entry_time: string;
  size: number;
  exit_time: string;
  pnl: number;
};
type Paper = {
  start: string;
  feed: string;
  as_of?: string;
  bars: number;
  latest: string;
  pending: boolean;
  closed: number;
  net: number;
  marked: number;
  drawdown: number;
  active: Position | null;
  trades: Position[];
};
type Results = {
  stress: { development: Sample; holdout: Sample };
  grid: Grid;
  markets: Basket;
  portfolio: Basket;
  start: Paper;
  paper: Paper;
};
type Action = keyof Results;
const fmt = (n?: number | null, d = 2) =>
  n == null || !Number.isFinite(n) ? "—" : n.toFixed(d);
const pct = (n: number) => fmt(n) + "%";
const date = (s: string) => s.slice(0, 10);
function Table({
  heads,
  rows,
}: {
  heads: string[];
  rows: (number | string)[][];
}) {
  return (
    <div className="vl-scroll" tabIndex={0} role="region" aria-label="Results table, scroll horizontally for more columns">
      <table>
        <thead>
          <tr>
            {heads.map((h, i) => (
              <th key={i}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((v, j) => (
                <td key={j}>{v}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function SampleView({ s, title }: { s: Sample; title: string }) {
  return (
    <article>
      <h3>
        {title} · {s.n} trades
      </h3>
      {s.low != null ? (
        <>
          <div className="vl-metrics">
            <span>
              Mean per trade<b>{fmt(s.mean)} R</b>
            </span>
            <span>
              95% bootstrap interval
              <b>
                {fmt(s.low)} to {fmt(s.high)} R
              </b>
            </span>
            <span>
              Median / 95th percentile drawdown
              <b>
                {fmt(s.dd50)}% / {fmt(s.dd95)}%
              </b>
            </span>
            <span>
              Drawdown ≥ 25%<b>{pct(100 * (s.breach ?? 0))} of paths</b>
            </span>
          </div>
          <p>
            2,000 circular block samples of {s.block} trades per block. 2,000
            shuffled sequences keep each net cash outcome fixed. This measures
            closed-trade drawdown from reordering, without resizing.
          </p>
        </>
      ) : (
        <p>Fewer than 30 trades. Intervals and sequencing are withheld.</p>
      )}
      <Table
        heads={[
          "All costs",
          "Trades",
          "Net return",
          "Max drawdown",
          "Total costs",
        ]}
        rows={s.cases.map((v) => [
          v.factor + "×",
          v.trades,
          pct(v.net),
          pct(v.drawdown),
          fmt(v.fees),
        ])}
      />
    </article>
  );
}
function Surface({ g }: { g: Grid }) {
  const [selected, select] = useState(4);
  const c = g.cells[selected];
  const label = (i: number) =>
    g.cells[i].stop + "× / " + g.cells[i].target + "×";
  return (
    <article>
      <h3>Parameter sensitivity · {g.days} development dates</h3>
      <p>
        Rows scale the stop. Columns scale the target setting. Select a cell to
        inspect it. Each test restarts flat in six consecutive blocks, with
        prior prices available to indicators. Returns compound across blocks.
      </p>
      <div className="vl-heat">
        <small>Stop ↓</small>
        {[0.8, 1, 1.2].map((n) => (
          <b key={n}>{n}×</b>
        ))}
        {[0, 1, 2].map((k) => (
          <div key={k} style={{ display: "contents" }}>
            <b>{g.cells[k * 3].stop}×</b>
            {g.cells.slice(k * 3, k * 3 + 3).map((v, i) => (
              <button
                type="button"
                key={i}
                aria-pressed={selected === k * 3 + i}
                onClick={() => select(k * 3 + i)}
                aria-label={
                  "Stop and target " +
                  label(k * 3 + i) +
                  ", return " +
                  pct(v.net)
                }
                style={{
                  background:
                    "rgba(" +
                    (v.net < 0 ? "219,85,54" : "0,151,121") +
                    "," +
                    (0.06 +
                      (0.24 * Math.abs(v.net)) /
                        Math.max(
                          0.001,
                          ...g.cells.map((z) => Math.abs(z.net)),
                        )) +
                    ")",
                }}
              >
                {pct(v.net)}
                <small>{v.trades} trades</small>
              </button>
            ))}
          </div>
        ))}
      </div>
      <p>
        <strong>{label(selected)}</strong> · {pct(c.drawdown)} daily drawdown ·
        One-sided p {fmt(c.p, 4)} · Holm adjusted {fmt(c.adjusted, 4)}
      </p>
      <p>
        2,000 centered block resamples test positive mean daily returns. Holm
        adjusts for {g.trials} attempts. Include prior searches in the total.
        Additional attempts count as p = 1. Flat series receive p = 1.
      </p>
      <h3>Rolling walk-forward</h3>
      <p>
        Each row ranks the previous three blocks by daily Sharpe with at least
        30 training trades. The winner runs on the next unseen block. Your final
        holdout is excluded.
      </p>
      <Table
        heads={[
          "Training dates",
          "Next block",
          "Stop / target",
          "Trades",
          "Original",
          "Selected",
          "Drawdown",
        ]}
        rows={g.folds.map((f) => [
          date(f.train) + " – " + date(f.through),
          date(f.start) + " – " + date(f.end),
          f.pick == null ? "Insufficient" : label(f.pick),
          f.trades ?? "—",
          pct(f.baseline),
          f.pick == null ? "—" : pct(f.net),
          f.pick == null ? "—" : pct(f.drawdown),
        ])}
      />
      <p>
        {g.combined
          ? "Three linked tests · " +
            pct(g.combined.net) +
            " net · " +
            pct(g.combined.drawdown) +
            " max daily drawdown"
          : "No combined result. At least one training window lacked an eligible strategy."}
      </p>
      <h3>Selection risk</h3>
      <div className="vl-metrics">
        <span>
          Deflated Sharpe probability
          <b>{g.dsr ? pct(100 * g.dsr.probability) : "Insufficient"}</b>
        </span>
        <span>
          Backtest overfitting (PBO)
          <b>{g.pbo ? pct(100 * g.pbo.probability) : "Insufficient"}</b>
        </span>
      </div>
      {g.dsr && (
        <p>
          Best development cell {label(g.dsr.winner)} · daily Sharpe{" "}
          {fmt(g.dsr.sharpe, 4)} against a selection hurdle of{" "}
          {fmt(g.dsr.hurdle, 4)}. Uses skewness, kurtosis and observed Sharpe
          dispersion, assuming {g.trials} independent attempts. Correlated
          trials and returns limit interpretation.
        </p>
      )}
      {g.pbo && (
        <p>
          70 symmetric splits of eight equal blocks, excluding {g.pbo.dropped}{" "}
          leading dates. PBO counts training winners at or below median test
          rank within this grid. Low PBO alone cannot establish positive
          returns.
        </p>
      )}
      {(!g.dsr || !g.pbo) && (
        <p>
          Requires nine distinct paths with 30 trades each, nonzero variation
          and identifiable ranks. Degenerate samples are withheld.
        </p>
      )}
    </article>
  );
}
function Allocation({ data: d }: { data: Basket }) {
  const labels = d.legs.map((l) => l.market + " · " + l.hash.slice(0, 5));
  return (
    <article>
      <h3>Common holdout · {d.days} dates</h3>
      <p>
        {d.start} – {d.end} · {pct(d.net)} net · {pct(d.drawdown)} maximum daily
        drawdown
      </p>
      <Table
        heads={[
          "Saved test",
          "Start weight",
          "Full holdout trades",
          "Common return",
          "Common drawdown",
          "Missing dates",
        ]}
        rows={d.components.map((v, i) => [
          labels[i],
          pct(100 * d.weights[i]),
          d.legs[i].trades,
          pct(v.net),
          pct(v.drawdown),
          d.missing[i],
        ])}
      />
      <h3>Daily return correlation</h3>
      <Table
        heads={["Test", ...labels]}
        rows={d.correlation.map((row, i) => [
          labels[i],
          ...row.map((x) => fmt(x)),
        ])}
      />
      <p>
        Each sleeve uses its saved sizing and costs. Starting weights drift
        without rebalancing. The first shared date is excluded. Missing dates
        carry forward at zero return. Correlations use paired observations only.
        No shared margin, currency hedging or execution netting.
      </p>
    </article>
  );
}
function Forward({ p }: { p: Paper }) {
  return (
    <article>
      <h3>Frozen since {new Date(p.start).toUTCString()}</h3>
      <p>{p.feed}</p>
      {!p.as_of ? (
        <p>Refresh after at least two complete new candles.</p>
      ) : (
        <>
          <p>
            {p.bars} post-start candles · latest bar {p.latest} · checked{" "}
            {new Date(p.as_of).toUTCString()}
          </p>
          {p.pending ? (
            <p>Waiting for two complete candles after registration.</p>
          ) : (
            <>
              <div className="vl-metrics">
                <span>
                  Closed trades<b>{p.closed}</b>
                </span>
                <span>
                  Realized net<b>{fmt(p.net)}</b>
                </span>
                <span>
                  Marked return<b>{pct(p.marked)}</b>
                </span>
                <span>
                  Drawdown<b>{pct(p.drawdown)}</b>
                </span>
              </div>
              <p>
                {p.active
                  ? "Open " +
                    p.active.direction +
                    " · " +
                    p.active.size +
                    " units at " +
                    p.active.entry_price
                  : "Flat"}{" "}
                ·{" "}
                {p.closed < 30
                  ? "Too few completed trades to judge."
                  : "Review this forward sample separately."}
              </p>
              {p.trades.length > 0 && (
                <Table
                  heads={["Latest entries", "Side", "Exit", "Net"]}
                  rows={p.trades.map((t) => [
                    t.entry_time,
                    t.direction,
                    t.exit_time,
                    fmt(t.pnl),
                  ])}
                />
              )}
            </>
          )}
        </>
      )}
    </article>
  );
}
export function ValidationLab({
  run,
  runs,
  db,
}: {
  run: Run;
  runs: Run[];
  db: SupabaseClient;
}) {
  const [busy, setBusy] = useState<Action>(),
    [reports, save] = useState<Partial<Results>>({}),
    [error, warn] = useState("");
  const [trials, attempts] = useState(9),
    [ids, choose] = useState<string[]>([]),
    [weights, weight] = useState<Record<string, number>>({});
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  const all = [run.record_hash, ...ids];
  const values = all.map((id) => weights[id] ?? 100 / all.length);
  function reset() {
    save((old) => ({ ...old, markets: undefined, portfolio: undefined }));
    warn("");
  }
  async function check(action: Action) {
    const controller = new AbortController();
    active.current = controller;
    const timer = setTimeout(() => controller.abort(), 150000);
    setBusy(action);
    warn("");
    const multi = action === "portfolio" || action === "markets";
    try {
      const url = process.env.NEXT_PUBLIC_BACKTEST_API;
      const {
        data: { session },
      } = await db.auth.getSession();
      if (!url || !session || session.user.id !== run.user_id)
        throw Error("Sign in again.");
      const r = await fetch(url.replace(/\/$/, "") + "/validation", {
        method: "POST",
        cache: "no-store",
        redirect: "error",
        signal: controller.signal,
        headers: {
          "Content-Type": "application/json",
          Authorization: "Bearer " + session.access_token,
        },
        body: JSON.stringify({
          record_hash: run.record_hash,
          action,
          trials: action === "grid" ? trials : 9,
          others: multi ? ids : [],
          weights: action === "portfolio" ? values : [],
        }),
      });
      const reply = await r.json();
      if (
        !r.ok ||
        reply.record_hash !== run.record_hash ||
        reply.action !== action ||
        reply.version !== "validation-1"
      )
        throw Error(
          typeof reply.detail === "string"
            ? reply.detail
            : "Check the inputs and try again.",
        );
      save((old) => ({ ...old, [action]: reply.result }));
    } catch (e) {
      warn(
        controller.signal.aborted
          ? "Request timed out. The original test is unchanged."
          : e instanceof Error
            ? e.message
            : "Validation unavailable.",
      );
    } finally {
      clearTimeout(timer);
      setBusy(undefined);
    }
  }
  function button(a: Action, label: string, disabled = false) {
    return (
      <button
        className="btn"
        type="button"
        disabled={!!busy || disabled}
        onClick={() => void check(a)}
      >
        {busy === a ? "Working…" : label}
      </button>
    );
  }
  function download() {
    const data = JSON.stringify(
      {
        version: "validation-1",
        record_hash: run.record_hash,
        market: run.market,
        timeframe: run.timeframe,
        reports,
      },
      null,
      2,
    );
    const url = URL.createObjectURL(
      new Blob([data], { type: "application/json" }),
    );
    const a = document.createElement("a");
    a.href = url;
    a.download = "validation-" + run.record_hash.slice(0, 12) + ".json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return (
    <section className="vl">
      <div className="between">
        <h2>
          <FlaskConical size={18} /> Validation lab
        </h2>
        {Object.keys(reports).some((k) => reports[k as Action]) && (
          <button type="button" className="btn" onClick={download}>
            <Download size={15} /> Export JSON
          </button>
        )}
      </div>
      <p>
        {run.market} · {run.timeframe} · {run.record_hash.slice(0, 8)} · Check
        the approved rules before interpreting results. Reports are exploratory
        and do not change the saved verdict. Export before leaving.
      </p>
      <details>
        <summary>Uncertainty, Monte Carlo &amp; cost stress</summary>
        <p>
          Replay development and holdout independently at 1×, 1.5×, 2× and 3×
          spread, slippage and commission. Sizing is recalculated.
        </p>
        {button("stress", "Run stress tests")}
        {reports.stress && (
          <>
            <SampleView s={reports.stress.development} title="Development" />
            <SampleView s={reports.stress.holdout} title="Holdout" />
          </>
        )}
      </details>
      <details>
        <summary>Walk-forward, sensitivity &amp; overfitting</summary>
        <p>
          A 3 × 3 search on development dates only. Requires 84 dates and
          scalable stop and target rules. The declared count affects Holm and
          deflated Sharpe. PBO covers this grid only.
        </p>
        <label>
          Total attempts including this grid
          <input
            disabled={!!busy}
            type="number"
            step={1}
            min={9}
            max={10000}
            value={trials || ""}
            onChange={(e) => {
              attempts(+e.target.value);
              save((r) => ({ ...r, grid: undefined }));
            }}
          />
        </label>
        {button(
          "grid",
          "Run validation grid",
          !Number.isInteger(trials) || trials < 9 || trials > 10000,
        )}
        {reports.grid && <Surface g={reports.grid} />}
      </details>
      <details>
        <summary>Cross-market &amp; portfolio validation</summary>
        <p>
          Select up to four additional saved tests with overlapping holdouts.
          Market comparison requires the same rules across distinct markets and
          uses equal weights. Portfolio tests accept different rules.
        </p>
        {runs.map((r) => {
          const id = r.record_hash,
            isCurrent = id === run.record_hash;
          return (
            <div className="vl-leg" key={id}>
              <label>
                <input
                  type="checkbox"
                  checked={all.includes(id)}
                  disabled={
                    !!busy ||
                    isCurrent ||
                    (!ids.includes(id) && ids.length >= 4)
                  }
                  onChange={(e) => {
                    choose(
                      e.target.checked
                        ? [...ids, id]
                        : ids.filter((k) => k !== id),
                    );
                    weight({});
                    reset();
                  }}
                />
                {r.market} · {r.timeframe} · {r.strategy_name} ·{" "}
                {id.slice(0, 5)}
              </label>
              {all.includes(id) && (
                <input
                  aria-label={"Portfolio weight percent " + id.slice(0, 5)}
                  type="number"
                  disabled={!!busy}
                  min={0}
                  max={100}
                  step="any"
                  value={weights[id] ?? +(100 / all.length).toFixed(4)}
                  onChange={(e) => {
                    weight({ ...weights, [id]: +e.target.value });
                    reset();
                  }}
                />
              )}
            </div>
          );
        })}
        <p>
          Portfolio weights · {pct(values.reduce((a, b) => a + b, 0))} of 100%
        </p>
        {button("markets", "Compare markets", !ids.length)}{" "}
        {button(
          "portfolio",
          "Test portfolio",
          !ids.length ||
            values.some((v) => v <= 0) ||
            Math.abs(values.reduce((a, b) => a + b, 0) - 100) > 0.001,
        )}
        {reports.markets && (
          <>
            <h3>Market comparison</h3>
            <Allocation data={reports.markets} />
          </>
        )}
        {reports.portfolio && (
          <>
            <h3>Portfolio</h3>
            <Allocation data={reports.portfolio} />
          </>
        )}
      </details>
      <details>
        <summary>Forward paper validation</summary>
        <p>
          Start once for this saved test. The server records the current time.
          Refresh manually to simulate completed intraday candles from Yahoo
          Finance, including proxy instruments. This feed may differ from the
          archive. No orders are sent.
        </p>
        <p>
          500 prior candles warm the indicators. The simulation rebuilds on
          refresh, so feed revisions can change results. It stops reporting when
          the provider loses the warm-up history. No daily or separate
          currency-conversion feeds.
        </p>
        {button("start", "Start or view paper clock")}{" "}
        {button("paper", "Refresh paper results")}
        {(reports.paper || reports.start) && (
          <Forward p={(reports.paper || reports.start)!} />
        )}
      </details>
      {busy && (
        <p role="status">
          Running {busy} · Large histories can take a minute. Keep this page
          open.
        </p>
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
