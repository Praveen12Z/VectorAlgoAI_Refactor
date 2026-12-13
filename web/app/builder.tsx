"use client";
import { useState } from "react";
import { ArrowRight, Copy } from "lucide-react";
import type { SupabaseClient } from "@supabase/supabase-js";
import { defaultsFor } from "./audit";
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
  name: starters[0].name,
  text: starters[0].prompt.replace("NAS100 ", "").replace("on 1h ", ""),
  market: "NAS100",
  timeframe: "1h",
  years: 2,
  spread: 1,
  slippage: 0.5,
  commission: 0,
  holdout: 30,
};
export type Idea = typeof defaults;
export function Builder({
  duplicate,
  initial,
  locked,
  updatePlan,
  db,
  uid,
  home,
}: {
  duplicate?: import("./research").Run;
  initial: number;
  locked: boolean;
  updatePlan: () => void;
  db?: SupabaseClient;
  uid?: string;
  home: (result?: import("./research").Outcome) => void;
}) {
  const [search, find] = useState("");
  const source = duplicate?.execution_assumptions,
    cost = source?.cost_model,
    years = duplicate?.full_metrics?.data_coverage as
      { requested_years?: number } | undefined;
  const [idea, setIdea] = useState<Idea>(() =>
      duplicate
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
            ...source?.input,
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
          : defaults,
    ),
    [review, setReview] = useState<Review>(),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [copy, setCopy] = useState(false),
    [accepted, setAccepted] = useState(false);
  function update(change: Partial<typeof defaults>) {
    setIdea({ ...idea, ...change });
    setReview(undefined);
    setAccepted(false);
    setError("");
    setCopy(false);
  }
  function selectMarket(market: string) {
    const { spread, slippage } = defaultsFor(market);
    update({ market, spread, slippage, commission: 0 });
    find("");
  }
  async function request() {
    if (locked || busy || !db || !uid || !enabled) return;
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
          review ? { idea, review: review.review, approved: accepted } : idea,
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
          <p>Choose an example or write your own entry, exit and risk rules.</p>
        </div>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void request();
        }}
      >
        <fieldset disabled={busy}>
          <section>
            <h2>1. Rules</h2>
            {duplicate && (
              <p>
                Copied draft · Check the original rules and costs before
                running. Historical coverage can change.
              </p>
            )}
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
                      timeframe: s.timeframe,
                      market: s.market,
                      spread: 1,
                      slippage: 0.5,
                      commission: 0,
                      years: i === 2 ? 10 : 2,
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
            </div>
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
                rows={5}
                minLength={8}
                required
                maxLength={1500}
                value={idea.text}
                onChange={(e) => update({ text: e.target.value })}
              />
            </label>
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
            <h2>2. Market &amp; costs</h2>
            <label>
              Find a market
              <input
                value={search}
                type="search"
                placeholder="Search tickers or asset classes"
                onChange={(e) => find(e.target.value)}
              />
            </label>
            {search.trim() && (
              <div className="hits">
                {Object.entries(groups).map(([g, items]) => {
                  const hits = items.filter((s) =>
                    (g + " " + s)
                      .toLowerCase()
                      .includes(search.trim().toLowerCase()),
                  );
                  return hits.length ? (
                    <div key={g}>
                      <b>{g}</b>
                      {hits.map((s) => (
                        <button
                          type="button"
                          className="btn"
                          key={s}
                          onClick={() => selectMarket(s)}
                        >
                          {s} · {defaultsFor(s).unit}
                        </button>
                      ))}
                    </div>
                  ) : null;
                })}
              </div>
            )}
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
                      timeframe: e.target.value,
                      years:
                        e.target.value === "15m"
                          ? 1
                          : e.target.value === "1d"
                            ? idea.years
                            : Math.min(2, idea.years),
                    })
                  }
                >
                  {["15m", "1h", "4h", "1d"].map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </select>
              </label>
              <label>
                History
                <select
                  disabled={idea.timeframe === "15m"}
                  value={idea.timeframe === "15m" ? 0 : idea.years}
                  onChange={(e) => update({ years: +e.target.value })}
                >
                  {(idea.timeframe === "15m"
                    ? [0]
                    : idea.timeframe === "1d"
                      ? [1, 2, 5, 10]
                      : [1, 2]
                  ).map((y) => (
                    <option key={y} value={y}>
                      {y ? y + "y" : "60 days"}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <p>
              Yahoo Finance historical data. Availability varies. Index and
              futures series can differ from broker prices.
            </p>
            {idea.timeframe !== "1d" && (
              <p className="caution">
                Intraday Yahoo bars can have session gaps, missing volume and
                different prices from your broker.{" "}
                {idea.timeframe === "15m"
                  ? "Only up to 60 days are available."
                  : ""}
              </p>
            )}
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
            <p className="audit">
              <b>
                Round trip per unit ·{" "}
                {Number.isFinite(
                  idea.spread + idea.slippage * 2 + idea.commission,
                )
                  ? +(
                      idea.spread +
                      idea.slippage * 2 +
                      idea.commission
                    ).toFixed(9)
                  : "—"}{" "}
                account units
              </b>
              <br />
              Spread + twice the slippage + commission. Assumes 1 account unit
              per price point. No FX conversion or futures multiplier.
            </p>
          </section>
          <section id="confirm">
            <h2>3. Run &amp; audit</h2>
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
                {review.assumptions.map((a, i) => (
                  <p key={i}>
                    {a.field} = {JSON.stringify(a.value)} · {a.reason}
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
                    disabled={busy || (!!review && !accepted)}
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
