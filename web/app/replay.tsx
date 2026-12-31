import {inspect} from "./price-quality";
import {FeedCheck} from "./feed-check";
import { useMemo, useEffect, useState } from "react";
import type { SupabaseClient } from "@supabase/supabase-js";
import type { Fill } from "./history";
import { matchesReplay } from "./replay-time";
import type { Run } from "./research";
import { signed } from "./model";
type Bar = [string, number, number, number, number];
type Match = { entry: number; exit: number; why: string[]; zones?:[string,number,number][] };
type Result = {
  original: boolean;
  snapshot: { bars: Bar[]; trades: (Match | null)[] };
};
import {displayPrice} from "./price-format";
const green = "#008677",
  red = "#cb3556",
  blue = "#255cdb";
const date = (s: string) => s.replace("T", " ").replace(/:00(?=[+-]|Z|$)/, "");
export function Replay({
  db,
  run,
  fills,
  index,
  choose,
}: {
  db: SupabaseClient;
  run: Run;
  fills: Fill[];
  index: number;
  choose: (n: number) => void;
}) {
  const fmt=(n?:number)=>displayPrice(run.market,n);
  const [result, set] = useState<Result>(),
    [failed, fail] = useState(false),
    [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 90000);
    let alive = true;
    async function read() {
      const url = process.env.NEXT_PUBLIC_BACKTEST_API;
      const {
        data: { session },
      } = await db.auth.getSession();
      if (!url || !session || session.user.id !== run.user_id) throw Error();
      const r = await fetch(url.replace(/\/$/, "") + "/replay", {
        method: "POST",
        redirect: "error",
        cache: "no-store",
        signal: controller.signal,
        headers: {
          Authorization: "Bearer " + session.access_token,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ record_hash: run.record_hash }),
      });
      if (!r.ok) throw Error();
      const data: Result = await r.json();
      const { bars, trades } = data.snapshot;
      if (
        trades.length !== fills.length ||
        !bars.every(
          (b) =>
            typeof b[0] === "string" &&
            b.length === 5 &&
            b.slice(1).every(Number.isFinite),
        ) ||
        !trades.every(
          (x, i) =>
            !x ||
            (Array.isArray(x.why) &&
              x.why.every((w) => typeof w === "string") &&
              matchesReplay(bars, x, fills[i], run.timeframe)),
        )
      )
        throw Error();
      if (alive) set(data);
    }
    read()
      .catch(() => {
        if (alive) fail(true);
      })
      .finally(() => clearTimeout(timer));
    return () => {
      alive = false;
      clearTimeout(timer);
      controller.abort();
    };
  }, [attempt, db, run.record_hash, run.user_id, run.timeframe, fills]);
  const t = fills[index],
    match = result?.snapshot.trades[index];
  const long = t.direction === "long";
  return (
    <section id="replay" style={{ scrollMarginTop: 80, minWidth: 0 }}>
      <div className="between" style={{ flexWrap: "wrap", gap: 10 }}>
        <h2>Trade replay</h2>
        <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
          <button
            className="btn"
            aria-label="Previous trade"
            disabled={!index}
            onClick={() => choose(index - 1)}
          >
            ←
          </button>
          <b>
            {index + 1} / {fills.length}
          </b>
          <button
            className="btn"
            aria-label="Next trade"
            disabled={index === fills.length - 1}
            onClick={() => choose(index + 1)}
          >
            →
          </button>
        </div>
      </div>
      <p>
        {run.market} · {run.timeframe} · {long ? "Long" : "Short"} ·{" "}
        {date(t.entry_time)} ·{" "}
        <b style={{ color: t.pnl < 0 ? red : green }}>Net {signed(t.pnl)}</b>
      </p>
      <div className="ledgerFacts">
        {[
          [long ? "Buy entry" : "Sell entry", t.entry_price, blue],
          ["Initial stop-loss", t.initial_stop, red],
          ["Take-profit", t.initial_target, green],
          [long ? "Sell exit" : "Buy exit", t.exit_price, "#183459"],
        ].map(([label, n, c]) => (
          <div key={label}>
            {label}
            <b style={{ color: String(c) }}>{fmt(n as number)}</b>
          </div>
        ))}
      </div>
      {failed ? (
        <p role="status">
          Couldn’t load the candles. Your saved fills are still available.{" "}
          <button
            className="btn"
            onClick={() => {
              fail(false);
              retry(attempt + 1);
            }}
          >
            Retry
          </button>
        </p>
      ) : !result ? (
        <p role="status">Loading price history…</p>
      ) : !match ? (
        <p>We couldn’t verify this trade against the available candles.</p>
      ) : (
        <>
          <p className="sub">
            {result.original
              ? "Candles saved with this backtest"
              : "Reconstructed from current historical data · values may differ from the original test"}
          </p>
          <Candles market={run.market} bars={result.snapshot.bars} t={t} m={match} key={index} />
          <FeedCheck key={run.record_hash} bars={result.snapshot.bars} market={run.market} frame={run.timeframe}/>
          <div
            style={{
              background: "#f1f6ff",
              padding: 16,
              borderRadius: 12,
              marginTop: 14,
              lineHeight: 1.6,
            }}
          >
            <b>Why this trade opened</b>
            <div>
              Signal at{" "}
              {date(t.signal_time || result.snapshot.bars[match.entry - 1][0])}{" "}
              · Filled at the next open
            </div>
            <ul>
              {match.why.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
            <b>
              Exit ·{" "}
              {t.exit_reason === "SL"
                ? "Stop-loss"
                : t.exit_reason === "TP"
                  ? "Take-profit"
                  : t.exit_reason.replaceAll("_", " ")}
            </b>{" "}
            at {fmt(t.exit_price)} · {date(t.exit_time)}
          </div>
        </>
      )}
    </section>
  );
}
export function Candles({ bars, t, m, market }: { market?:string; bars: Bar[]; t: Fill; m: Match }) {
  const fmt=(n?:number)=>displayPrice(market,n);
  const range=useMemo(()=>inspect(bars),[bars]);
  const [daily,toggle]=useState(true);
  const home = Math.min(bars.length, Math.max(42, m.exit - m.entry + 18));
  const start = Math.max(0, Math.min(m.entry - 10, bars.length - home));
  const [n, zoom] = useState(home),
    [pos, pan] = useState(start),
    [focus, hover] = useState(-1);
  const slice = bars.slice(pos, pos + n);
  const levels: Array<[string, number | undefined, string]> = [
    ["SL", t.initial_stop, red],
    ["TP", t.initial_target, green],
    ["IN", t.entry_price, blue],
  ];
  const prices = [
    ...(daily?range.slice(pos,pos+n).flatMap(v=>[v.low,v.high]):[]),
    ...levels.flatMap(([, v]) => (typeof v === "number" ? [v] : [])),
    t.exit_price,...(m.zones??[]).flatMap(([,a,b])=>[a,b]),
  ];
  const lo = Math.min(...prices, ...slice.map((b) => b[3])),
    hi = Math.max(...prices, ...slice.map((b) => b[2]));
  const y = (v: number) => 275 - (222 * (v - lo)) / (hi - lo || 1),
    x = (i: number) => 12 + ((i - pos + 0.5) * 680) / n;
  const k =
    focus >= pos && focus < pos + n
      ? focus
      : Math.max(pos, Math.min(m.entry, pos + n - 1));
  const b = bars[k];
  function resize(size: number) {
    zoom(size);
    pan(
      Math.max(
        0,
        Math.min(bars.length - size, Math.round(pos + (n - size) / 2)),
      ),
    );
  }
  function marker(i: number, v: number, buy: boolean) {
    if (i < pos || i >= pos + n) return null;
    const a = Math.max(25, Math.min(675, x(i))),
      h = buy ? 309 : 20,
      c = buy ? green : red;
    return (
      <g>
        <path
          stroke={c}
          strokeWidth={1.6}
          d={["M", a, h, "L", x(i), y(v)].join(" ")}
        />
        <circle cx={x(i)} cy={y(v)} r={4.5} fill={c} stroke="white" />
        <rect x={a - 24} y={h - 11} width="48" height="22" rx="6" fill={c} />
        <text
          x={a}
          y={h + 5}
          textAnchor="middle"
          fill="white"
          fontWeight="bold"
        >
          {buy ? "BUY" : "SELL"}
        </text>
      </g>
    );
  }
  return (
    <div>
      <div className="between" style={{ flexWrap: "wrap", gap: 8 }}>
        <small>
          {date(b[0])} · O {fmt(b[1])} · H {fmt(b[2])} · L {fmt(b[3])} · C{" "}
          {fmt(b[4])}
          <br/>UTC through this bar · <b style={{color:green}}>Day high {fmt(range[k].high)}</b> · <b style={{color:red}}>Day low {fmt(range[k].low)}</b> · {range[k].warning}
          <button type="button" className="btn" aria-pressed={daily} onClick={()=>toggle(!daily)}>{daily?"Hide":"Show"} daily H/L</button>
          <br/>Amber marks · flat bars or ranges and opening gaps over 6× the previous 20-bar median range. First day may be partial.
        </small>
        <div>
          <button
            className="btn"
            aria-label="Zoom out"
            disabled={n === bars.length}
            onClick={() => resize(Math.min(bars.length, n * 2))}
          >
            −
          </button>{" "}
          <button
            className="btn"
            aria-label="Zoom in"
            disabled={n <= 10}
            onClick={() => resize(Math.ceil(n / 2))}
          >
            +
          </button>{" "}
          <button
            className="btn"
            onClick={() => {
              zoom(home);
              pan(start);
              hover(-1);
            }}
          >
            Fit trade
          </button>
        </div>
      </div>
      <div style={{ overflowX: "auto" }}>
        <svg
          viewBox="0 0 810 355"
          style={{ width: "100%", minWidth: 570, fontSize: 14 }}
          role="img"
          aria-label="Trade candles with buy and sell fills, entry and initial risk levels"
          onPointerLeave={() => hover(-1)}
          onPointerMove={(e) => {
            const r = e.currentTarget.getBoundingClientRect();
            hover(
              pos +
                Math.floor(
                  ((((e.clientX - r.left) * 810) / r.width - 12) * n) / 680,
                ),
            );
          }}
        >
          {Array.from({ length: 5 }, (_, i) => {
            const v = lo + ((hi - lo) * i) / 4;
            return (
              <g key={i}>
                <path stroke="#e0e8f4" d={"M10 " + y(v) + "h690"} />
                <text x="805" y={y(v) + 4} textAnchor="end" fill="#546885">
                  {fmt(v)}
                </text>
              </g>
            );
          })}
          {levels.slice(0,2).map(([name,value,color])=>typeof value==="number"&&<rect key={name} fill={color} opacity=".10" x={Math.max(12,x(m.entry)-340/n)} width={Math.max(0,Math.min(692,x(m.exit)+340/n)-Math.max(12,x(m.entry)-340/n))} y={Math.min(y(value),y(t.entry_price))} height={Math.abs(y(value)-y(t.entry_price))}/>)}
          {m.entry-1>=pos&&m.entry-1<pos+n&&m.zones?.map(([name,a,b])=><rect key={name} x={x(m.entry-1)-340/n} y={y(b)} width={680/n} height={Math.max(2,y(a)-y(b))} fill="#8651d4" opacity=".55"/>)}
          {range.slice(pos,pos+n).map((v,i)=><g key={i}>
           {daily&&(["high","low"] as const).map(key=><line key={key} x1={x(pos+i)-340/n} x2={x(pos+i)+340/n} y1={y(v[key])} y2={y(v[key])} stroke={key==="high"?green:red} strokeWidth={2}/>)}
           {v.warning&&<circle cx={x(pos+i)} cy={43} r={3} fill="#d97706"><title>{v.warning}</title></circle>}
          </g>)}
          {slice.map(([s, o, h, l, c], i) => {
            const a = x(pos + i),
              w = Math.max(0.6, 450 / n),
              color = c >= o ? green : red;
            return (
              <g key={s}>
                <path d={["M", a, y(h), "V", y(l)].join(" ")} stroke={color} />
                <rect
                  x={a - w / 2}
                  y={Math.min(y(c), y(o))}
                  width={w}
                  height={Math.max(1, Math.abs(y(c) - y(o)))}
                  fill={color}
                />
              </g>
            );
          })}
          {levels.map(
            ([label, v, c]) =>
              typeof v === "number" && (
                <g key={label}>
                  <path
                    stroke={c}
                    strokeWidth="1.5"
                    strokeDasharray="5 4"
                    d={"M10 " + y(v) + "h680"}
                  />
                  <text
                    x="12"
                    y={y(v) - 4}
                    fill={c}
                    stroke="white"
                    strokeWidth="3"
                    paintOrder="stroke"
                    fontWeight="bold"
                  >
                    {label}
                  </text>
                </g>
              ),
          )}
          <path
            stroke="#768bad"
            strokeDasharray="3 4"
            d={"M" + x(k) + " 35v255"}
          />
          {marker(m.entry, t.entry_price, t.direction === "long")}
          {marker(m.exit, t.exit_price, t.direction === "short")}
          {[0, 0.5, 1].map((f) => (
            <text
              key={f}
              x={12 + f * 680}
              y={346}
              fill="#506480"
              textAnchor={f === 0 ? "start" : f === 1 ? "end" : "middle"}
            >
              {date(slice[Math.floor(f * (n - 1))][0]).slice(0, 16)}
            </text>
          ))}
        </svg>
        <small>Shading shows initial risk and target during the trade. {m.zones?.length?"Purple marks signal-bar zones · "+m.zones.map(([z,a,b])=>z+" "+fmt(a)+"–"+fmt(b)).join(", "):""}</small>
      </div>
      <input
        type="range"
        aria-label="Pan through price history"
        style={{ width: "100%", accentColor: blue }}
        min="0"
        max={bars.length - n}
        value={pos}
        onChange={(e) => pan(+e.target.value)}
      />
    </div>
  );
}
