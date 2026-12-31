"use client";
import { ValidationLab } from "./validation-lab";
import { Diagnosis } from "./diagnosis-panel";
import { Audit } from "./audit";
import { Journal } from "./journal";
import { useEffect, useState, type FormEvent } from "react";
import {
  createClient,
  type SupabaseClient,
  type User,
} from "@supabase/supabase-js";
import { ArrowRight, LockKeyhole, Mail, RefreshCw } from "lucide-react";
import { config, research, type Run } from "./research";
const project = config(
  process.env.NEXT_PUBLIC_SUPABASE_URL,
  process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY,
);
let singleton: SupabaseClient | undefined;
export function useAccount(open: (uid?: string) => void) {
  const [db, setDb] = useState<SupabaseClient>(),
    [user, setUser] = useState<User | null>(null),
    [checking, setChecking] = useState(!!project),
    [fault, setFault] = useState(false);
  useEffect(() => {
    if (!project) return;
    const client = (singleton ??= createClient(project.url, project.key, {
      auth: {
        detectSessionInUrl: false,
        storage: window.sessionStorage,
        storageKey: "vector-lab-session",
      },
    }));
    setDb(client);
    let revision = 0;
    let verifiedId: string | undefined;
    const { data } = client.auth.onAuthStateChange((event, session) => {
      const id = ++revision;
      if (!session) {
        verifiedId = undefined;
        setUser(null);
        setChecking(false);
        return;
      }
      if (
        event === "TOKEN_REFRESHED" ||
        event === "SIGNED_IN" ||
        event === "INITIAL_SESSION"
      ) {
        setUser((prev) => (prev?.id === session.user.id ? prev : null));
        setFault(false);
        setTimeout(async () => {
          if (id !== revision) return;
          try {
            const result = await client.auth.getUser();
            if (id !== revision) return;
            if (
              result.error ||
              !result.data.user ||
              result.data.user.id !== session.user.id
            )
              throw Error();
            setUser(result.data.user);
            // A focus event can confirm the same signed-in session.
            if (verifiedId !== result.data.user.id) open(result.data.user.id);
            verifiedId = result.data.user.id;
          } catch {
            if (id === revision) {
              setUser(null);
              verifiedId = undefined;
              setFault(true);
            }
          } finally {
            if (id === revision) setChecking(false);
          }
        }, 0);
      }
    });
    return () => {
      revision++;
      data.subscription.unsubscribe();
    };
  }, []);
  async function logout() {
    if (user) {
      sessionStorage.removeItem("va-builder:" + user.id);
      sessionStorage.removeItem("va-view:" + user.id);
    }
    setUser(null);
    open();
    try {
      await db?.auth.signOut({ scope: "local" });
    } finally {
      sessionStorage.removeItem("vector-lab-session");
      window.location.reload();
    }
  }
  return { db, user, checking, fault, logout };
}
export function Account({
  duplicate,
  locked,
  practice,
  library,
  refreshPlan,
  account,
  examples,
  build,
  outcome,
}: {
  duplicate: (r: Run) => void;
  locked: boolean;
  practice: () => void;
  library: () => void;
  refreshPlan: () => void;
  account: ReturnType<typeof useAccount>;
  examples: () => void;
  build: () => void;
  outcome?: import("./research").Outcome;
}) {
  const { db, user, checking, fault } = account;
  if (checking) return <p role="status">Checking your session…</p>;
  if (user && db)
    return (
      <Saved
        duplicate={duplicate}
        locked={locked}
        practice={practice}
        library={library}
        refreshPlan={refreshPlan}
        outcome={outcome}
        build={build}
        key={user.id}
        db={db}
        user={user}
      />
    );
  return (
    <section className="entryDesk">
      <div className="entryIntro">
        <b>STRATEGY LAB</b>
        <h1>Would your rules hold up after costs?</h1>
        <p>Test your trading idea against historical prices. Inspect simulated trades and see how the same rules performed on data held back from the first test.</p>
        <button className="btn" onClick={examples}>Try a free guest backtest <ArrowRight size={16}/></button>
        <small>Two example runs per browser · No sign-in</small>
      </div>
      <div className="signin">
        <div className="authIcon"><LockKeyhole size={21}/></div>
        <h2>Sign in or create an account</h2>
        <p>Test your own rules with two free saved backtests. No card required.</p>
      {fault && (
        <p role="alert">
          Your session could not be verified. Please sign in again.
        </p>
      )}
      {db ? (
        <Login db={db} />
      ) : (
        <p role="alert">
          Sign-in is temporarily unavailable. Please refresh or contact
          info@vectoralgoai.com.
        </p>
      )}
        <p className="entryTerms">Explorer includes two saved tests. Trader costs €18.99/month with no fixed monthly backtest limit. <a href="/policies.html#plans">Early pricing and refunds</a></p>
        <a href="mailto:info@vectoralgoai.com?subject=Sign-in%20help">Need help signing in?</a>
      </div>
    </section>
  );
}
export function Login({ db }: { db: SupabaseClient }) {
  const [email, setEmail] = useState(""),
    [code, setCode] = useState(""),
    [sent, setSent] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [wait, setWait] = useState(0);
  useEffect(() => {
    if (!wait) return;
    const t = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(t);
  }, [wait]);
  async function send(verify: boolean) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const address = email.toLowerCase().trim();
      const { error } = verify
        ? await db.auth.verifyOtp({
            email: address,
            token: code.trim(),
            type: "email",
          })
        : await db.auth.signInWithOtp({
            email: address,
            options: { shouldCreateUser: true },
          });
      if (error) throw error;
      if (!verify) {
        setSent(true);
        setWait(60);
        setCode("");
      }
    } catch (reason) {
      if (!verify && reason instanceof Error && "status" in reason && reason.status === 429) {
        const seconds = reason.message.match(/after (\d+) seconds?/i);
        setSent(true);
        setWait(seconds ? Math.min(3600, Number(seconds[1]) + 1) : 60);
        setError(seconds
          ? "A code was requested recently. Enter the latest code from your inbox or wait to resend."
          : "Email requests are temporarily limited. Use a recent code if you have one or try again later.");
        return;
      }
      setError(
        verify
          ? "We could not verify that code. Check the latest email or request a new code."
          : "Unable to send a code. Check the email address and try again in a minute.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <form
      onSubmit={(e: FormEvent) => {
        e.preventDefault();
        void send(sent);
      }}
    >
      {sent ? (
        <>
          <p>
            Enter the code sent to <strong>{email}</strong>.
          </p>
          <label>
            Email code
            <input
              required
              autoFocus
              autoComplete="one-time-code"
              inputMode="numeric"
              pattern="[0-9]{6,10}"
              maxLength={10}
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
          </label>
        </>
      ) : (
        <label>
          Email address
          <input
            type="email"
            placeholder="you@example.com"
            autoComplete="email"
            value={email}
            required
            onChange={(e) => setEmail(e.target.value)}
          />
        </label>
      )}
      {error && <p role="alert">{error}</p>}
      <button disabled={busy} className="btn primary">
        <Mail size={17} />
        {busy
          ? "Please wait…"
          : sent
            ? "Verify and sign in"
            : "Email me a code"}
      </button>
      {sent ? (
        <div className="between">
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setSent(false);
              setError("");
              setCode("");
            }}
          >
            Change email
          </button>
          <button
            type="button"
            disabled={busy || !!wait}
            onClick={() => send(false)}
          >
            Resend{wait ? " in " + wait + "s" : " code"}
          </button>
        </div>
      ) : (
        <>
        <button className="textbtn" type="button" disabled={busy}
          onClick={(event) => {
            if (!event.currentTarget.form?.reportValidity()) return;
            setEmail(email.trim().toLowerCase());
            setError("");
            setSent(true);
          }}>I already have a code</button>
        <small>
          New here? Verifying your email creates a free account. Signing in uses
          no backtests.
        </small>
        </>
      )}
    </form>
  );
}
function Saved({
  duplicate,
  locked,
  practice,
  library,
  refreshPlan,
  db,
  user,
  build,
  outcome,
}: {
  duplicate: (r: Run) => void;
  locked: boolean;
  practice: () => void;
  library: () => void;
  refreshPlan: () => void;
  db: SupabaseClient;
  user: User;
  build: () => void;
  outcome?: import("./research").Outcome;
}) {
  const [runs, setRuns] = useState<Run[] | null>(null),
    [failed, setFailed] = useState(false),
    [retry, setRetry] = useState(0),
    [idx, setIdx] = useState(0),
    [sample, setSample] = useState<
      "full_metrics" | "holdout_metrics" | "development_metrics"
    >("full_metrics");
  useEffect(() => {
    const controller = new AbortController();
    setFailed(false);
    setRuns(null);
    setIdx(0);
    research(db, user.id, controller.signal, outcome?.hash)
      .then((data) => {
        if (!controller.signal.aborted) {
          setIdx(
            Math.max(
              0,
              data.findIndex((r) => r.record_hash === outcome?.hash),
            ),
          );
          setRuns(data);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [db, user.id, retry, outcome?.hash]);
  const run = runs?.[idx],
    metrics = run?.[sample];
  return (
    <div className="personal">
      <div className="heading">
        <div>
          <h1>My dashboard</h1>
          <p>{user.email}</p>
        </div>
        <button
          className="btn"
          onClick={() => {
            setRetry(retry + 1);
            refreshPlan();
          }}
        >
          <RefreshCw size={15} />
          Refresh
        </button>
      </div>
      {outcome && run?.record_hash === outcome.hash && (
        <div role="status" className="savedNotice">
          {outcome.reused
            ? "Opened your existing result. No additional free test was used."
            : "Backtest saved. Your results are ready."}
        </div>
      )}
      {failed ? (
        <section role="alert">
          We couldn’t load your tests. Refresh to try again.
        </section>
      ) : !runs ? (
        <p role="status">Loading saved tests…</p>
      ) : !run ? (
        <div className="startGrid">
          <section>
            <div className="code">STRATEGY BUILDER</div>
            <h2>{locked ? "Review a draft" : "Test your first strategy"}</h2>
            <p>
              Write entry, exit and risk rules. Check costs, drawdown and
              individual trades after a run.
            </p>
            <button className="btn primary" onClick={build}>
              {locked ? "Open builder" : "Build a strategy"}{" "}
              <ArrowRight size={16} />
            </button>
            <button className="textbtn" onClick={library}>
              Browse 4 starters
            </button>
          </section>
          <section>
            <div className="code">INDICATOR LAB · FREE</div>
            <h2>Explore 140 indicators</h2>
            <p>
              Combine two studies on market history or import your own CSV.
              Practice without using a test.
            </p>
            <button className="btn" onClick={practice}>
              Open Indicator Lab <ArrowRight size={16} />
            </button>
          </section>
        </div>
      ) : (
        <>
          <label>
            Saved tests · Showing {runs.length}
            <select
              value={idx}
              onChange={(e) => {
                setIdx(Number(e.target.value));
                setSample("full_metrics");
              }}
            >
              {runs.map((r, i) => (
                <option key={r.id} value={i}>
                  {r.strategy_name} · {r.market} · {r.timeframe} ·{" "}
                  {r.created_at.slice(0, 10)} · {r.record_hash.slice(0, 6)}
                </option>
              ))}
            </select>
          </label>
          <Audit key={run.id} runs={runs} run={run} copy={duplicate} />
          <ValidationLab key={"lab:"+run.id} db={db} run={run} runs={runs} />
          <section>
            <h2>{run.strategy_name}</h2>
            <p>
              {run.market} · {run.timeframe} · {run.data_start?.slice(0, 10)} –{" "}
              {run.data_end?.slice(0, 10)}
            </p>

            <p>
              {run.data_bars} historical bars ·{" "}
              {run.full_metrics?.data_coverage?.source ?? "Source not recorded"}{" "}
              · {run.full_metrics?.data_coverage?.symbol ?? run.market}
            </p>
            {run.full_metrics?.data_coverage?.candle_quality&&<details>
              <summary>Price checks · {run.full_metrics.data_coverage.candle_quality.flagged} unusual candles across {run.full_metrics.data_coverage.candle_quality.checked} bars</summary>
              <p>{run.full_metrics.data_coverage.candle_quality.large_range} extreme ranges · {run.full_metrics.data_coverage.candle_quality.gap} large opening gaps · {run.full_metrics.data_coverage.candle_quality.flat} flat candles. Categories may overlap. Range and gap alerts use six times the previous 20-bar median range. No bars removed.</p>
              {run.full_metrics.data_coverage.candle_quality.latest.map(t=><div key={t}>{t}</div>)}
            </details>}
          </section>
          <div className="switch">
            {(
              [
                "full_metrics",
                "development_metrics",
                "holdout_metrics",
              ] as const
            ).map((s, i) => (
              <button
                key={s}
                aria-pressed={sample === s}
                onClick={() => setSample(s)}
              >
                {["Full test", "Development", "Holdout"][i]}
              </button>
            ))}
          </div>
          <div className="kpis">
            {[
              ["Net return", "total_return_pct", "%"],
              ["Max drawdown", "max_drawdown_pct", "%"],
              ["Profit factor", "profit_factor", ""],
              ["Trades", "num_trades", ""],
            ].map(([label, key, unit]) => {
              const n = metrics?.[key];
              return (
                <section className="kpi" key={key}>
                  <span>{label}</span>
                  <b>
                    {typeof n === "number" && Number.isFinite(n)
                      ? n.toFixed(key === "num_trades" ? 0 : 2) + unit
                      : "—"}
                  </b>
                </section>
              );
            })}
          </div>
          <Diagnosis key={run.id+sample} metrics={metrics??{}} period={sample==="full_metrics"?"Full test":sample==="development_metrics"?"Development":"Holdout"}/>
          {Array.isArray(run.observations) && run.observations.length > 0 && (
            <section>
              <details>
                <summary>Market regimes · Development vs holdout</summary>
                {run.observations.map((o, i) => (
                  <p key={i}>{String(o)}</p>
                ))}
              </details>
            </section>
          )}
          {sample === "full_metrics" ? (
            <Journal key={run.id} db={db} uid={user.id} run={run} />
          ) : (
            <p>
              The saved journal covers the full test. Select Full test to
              inspect individual trades.
            </p>
          )}
        </>
      )}
      {run && (
        <button className="btn primary" onClick={build}>
          Open Strategy builder <ArrowRight size={16} />
        </button>
      )}
    </div>
  );
}

