"use client";
import {displayPrice} from "./price-format";
import { StressPanel } from "./stress-panel";
import { Replay } from "./replay";
import { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Download, ChevronRight } from "lucide-react";
import type { SupabaseClient } from "@supabase/supabase-js";
import { readLedger, csv, type Fill } from "./history";
import { number, signed } from "./model";
import type { Run } from "./research";
const stamp = (x?: string) =>
  x?.replace("T", " ").replace(/:\d\d(?:\.\d+)?(?=[+-]\d\d:\d\d$|Z$)/, "") ??
  "—";
const quantity = (v?: number) =>
  typeof v === "number"
    ? v.toLocaleString("en-US", { maximumFractionDigits: 8 })
    : "—";
function download(data: Fill[], id: string) {
  const url = URL.createObjectURL(
    new Blob([csv(data)], { type: "text/csv;charset=utf-8" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = "trades-" + id + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
export function Journal({
  db,
  uid,
  run,
}: {
  db: SupabaseClient;
  uid: string;
  run: Run;
}) {
  const count = run.full_metrics?.num_trades;
  const [selected, setSelected] = useState(Math.max(0, (count ?? 1) - 1));
  const [data, setData] = useState<Awaited<ReturnType<typeof readLedger>>>(),
    [failed, setFailed] = useState(false),
    [dd, setDd] = useState(false),
    [filter, setFilter] = useState("All"),
    [limit, setLimit] = useState(8),
    [active, setActive] = useState(-1);
  useEffect(() => {
    if (!count) return;
    const c = new AbortController();
    readLedger(db, uid, run.id, count, c.signal)
      .then((result) => {
        if (!c.signal.aborted) setData(result);
      })
      .catch(() => {
        if (!c.signal.aborted) setFailed(true);
      });
    return () => c.abort();
  }, [db, uid, run.id, count]);
  if (count === 0) return <p>No trades closed during this test.</p>;
  if (!count || failed)
    return (
      <p role="status">
        A complete trade ledger is unavailable for this test. Refresh to retry.
      </p>
    );
  if (!data) return <p role="status">Loading your saved trades…</p>;
  const { fills, curve, net, wins, capital } = data;
  const rows = fills
    .map((t, i) => ({ t, i }))
    .reverse()
    .filter(
      ({ t }) =>
        filter === "All" || (filter === "Winners" ? t.pnl > 0 : t.pnl < 0),
    );
  const color = dd ? "#d0445c" : "#295dec",
    unit = dd && capital > 0 ? "%" : "";
  const title = dd
    ? "Closed drawdown"
    : capital > 0
      ? "Closed equity"
      : "Cumulative net P&L";
  return (
    <>
      <StressPanel fills={fills} capital={capital} />
      <section className="ledgerChart">
        <div className="between">
          <h2>{title}</h2>
          <div className="switch">
            <button aria-pressed={!dd} onClick={() => setDd(false)}>
              {capital > 0 ? "Equity" : "Net P&L"}
            </button>
            <button aria-pressed={dd} onClick={() => setDd(true)}>
              Drawdown
            </button>
          </div>
        </div>
        <div className="ledgerFacts">
          <div>
            Net P&L
            <b className={net < 0 ? "negative" : "positive"}>{signed(net)}</b>
          </div>
          <div>
            Win rate<b>{number((wins / count) * 100)}%</b>
          </div>
          <div>
            Winners
            <b>
              {wins} of {count}
            </b>
          </div>
          {capital > 0 && (
            <div>
              Ending balance<b>{number(capital + net)}</b>
            </div>
          )}
        </div>
        <div className="curve">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart
              data={curve}
              margin={{ top: 8, right: 12, bottom: 0, left: 0 }}
            >
              <defs>
                <linearGradient id="savedFill" x1="0" x2="0" y1="0" y2="1">
                  <stop stopColor={color} stopOpacity=".22" />
                  <stop offset="100%" stopColor={color} stopOpacity=".02" />
                </linearGradient>
              </defs>
              <CartesianGrid
                vertical={false}
                stroke="#e0e8f4"
                strokeDasharray="4 4"
              />
              <XAxis
                dataKey="i"
                minTickGap={22}
                tickFormatter={(v) => "#" + v}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                width={67}
                domain={["auto", "auto"]}
                tickFormatter={(v) =>
                  Number(v.toFixed(2)).toLocaleString("en-US") + unit
                }
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                labelFormatter={(_, p) => stamp(p?.[0]?.payload?.stamp)}
                formatter={(v) => [number(Number(v)) + unit, title]}
              />
              <Area
                type="linear"
                dataKey={dd ? "drawdown" : "balance"}
                stroke={color}
                fill="url(#savedFill)"
                strokeWidth={2.3}
                baseValue={dd ? 0 : "dataMin"}
                isAnimationActive={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
        <p className="sub">
          Each point represents a closed trade. The engine’s maximum drawdown
          can also include open losses. Amounts are in account units.
        </p>
      </section>
      <Replay
        db={db}
        run={run}
        fills={fills}
        index={selected}
        choose={setSelected}
      />
      <section className="journal privateJournal">
        <div className="between">
          <h2>Trade journal</h2>
          <div className="switch">
            {["All", "Winners", "Losses"].map((x) => (
              <button
                key={x}
                aria-pressed={filter === x}
                onClick={() => {
                  setFilter(x);
                  setActive(-1);
                  setLimit(8);
                }}
              >
                {x}
              </button>
            ))}
          </div>
          <button
            className="btn"
            disabled={!rows.length}
            onClick={() =>
              download(
                rows.map((r) => r.t).reverse(),
                run.record_hash.slice(0, 8),
              )
            }
          >
            <Download size={15} />
            Export {rows.length} trades
          </button>
        </div>
        {!rows.length && <p>No trades match this filter.</p>}
        {rows.slice(0, limit).map(({ t, i }) => (
          <div key={i} className="tradeBox">
            <button
              aria-expanded={active === i}
              onClick={() => setActive(active === i ? -1 : i)}
            >
              <span>
                #{i + 1} · {String(t.direction ?? "").toUpperCase()}
              </span>
              <span>{stamp(t.entry_time)}</span>
              <span>{String(t.exit_reason ?? "").replaceAll("_", " ")}</span>
              <b className={t.pnl < 0 ? "negative" : "positive"}>
                {signed(t.pnl)}
              </b>
              <ChevronRight size={16} />
            </button>
            {active === i && (
              <div className="tradeDetails">
                <button
                  className="btn"
                  onClick={() => {
                    setSelected(i);
                    document
                      .getElementById("replay")
                      ?.scrollIntoView({ block: "start" });
                  }}
                >
                  Show on chart
                </button>
                {[
                  ["Signal", stamp(t.signal_time)],
                  ["Entry", stamp(t.entry_time)],
                  ["Exit", stamp(t.exit_time)],
                  ["Entry price", displayPrice(run.market,t.entry_price)],
                  ["Exit price", displayPrice(run.market,t.exit_price)],
                  ["Size", quantity(t.size)],
                  ["Initial stop", displayPrice(run.market,t.initial_stop)],
                  ["Initial target", displayPrice(run.market,t.initial_target)],
                  ["Trading cost", quantity(t.trading_cost)],
                  [
                    "Return in R",
                    typeof t.rr === "number" ? signed(t.rr) : "—",
                  ],
                ].map(([label, v]) => (
                  <div key={label}>
                    <small>{label}</small>
                    <div>{v}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
        {rows.length > limit && (
          <div className="pager">
            <button className="btn" onClick={() => setLimit(limit + 20)}>
              Show more trades
            </button>
          </div>
        )}
      </section>
    </>
  );
}
