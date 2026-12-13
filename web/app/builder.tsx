"use client";
import { useState } from "react";
import { ArrowRight, Copy } from "lucide-react";
import type { SupabaseClient } from "@supabase/supabase-js";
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
export function Builder({
  initial,
  locked,
  updatePlan,
  db,
  uid,
  home,
}: {
  initial: number;
  locked: boolean;
  updatePlan: () => void;
  db?: SupabaseClient;
  uid?: string;
  home: (result?: import("./research").Outcome) => void;
}) {
  const [idea, setIdea] = useState(() =>
      initial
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
            <h2>Trading rules</h2>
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
            <div className="fields">
              <label>
                Market
                <select
                  value={idea.market}
                  onChange={(e) => update({ market: e.target.value })}
                >
                  {Object.entries(groups).map(([g, items]) => (
                    <optgroup key={g} label={g}>
                      {items.map((s) => (
                        <option key={s}>{s}</option>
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
                        e.target.value === "1d"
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
          </section>
          <section>
            <h2>Costs and validation</h2>
            <p>Replace the example costs with your own estimates.</p>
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
            {review && (
              <>
                <h2>Confirm the interpreted rules</h2>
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
