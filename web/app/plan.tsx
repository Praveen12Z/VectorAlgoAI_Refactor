import { useEffect, useState } from "react";
import type { SupabaseClient } from "@supabase/supabase-js";
import { CreditCard, ShieldCheck } from "lucide-react";
type Tier = {
  uid: string;
  paid: boolean;
  owner: boolean;
  left: number;
  manage: boolean;
  cancelling: boolean;
};
export function usePlan(db?: SupabaseClient, uid?: string) {
  const [tier, save] = useState<Tier>(),
    [attempt, tick] = useState(0),
    [failed, fail] = useState(false);
  function refresh() {
    tick((i) => i + 1);
  }
  useEffect(() => {
    save(previous => previous?.uid === uid ? previous : undefined);
    fail(false);
    if (!db || !uid) return;
    const c = new AbortController();
    async function read(client: SupabaseClient, id: string) {
      const [sub, used] = await Promise.all([
        client
          .from("subscriptions")
          .select("status,cancel_at_period_end")
          .eq("user_id", id)
          .abortSignal(c.signal)
          .maybeSingle(),
        client
          .from("research_records")
          .select("record_hash")
          .eq("user_id", id)
          .in("record_hash", ["trial-run-1", "trial-run-2"])
          .abortSignal(c.signal),
      ]);
      if (sub.error || used.error) throw Error();
      const status = sub.data?.status || "none",
        paid = ["active", "trialing", "owner"].includes(status);
      if (!c.signal.aborted)
        save({
          uid: id,
          paid,
          owner: status === "owner",
          left: Math.max(0, 2 - used.data.length),
          manage: !["none", "canceled", "incomplete_expired"].includes(status),
          cancelling: !!sub.data?.cancel_at_period_end,
        });
    }
    read(db, uid).catch(() => {
      if (!c.signal.aborted) { save(undefined); fail(true); }
    });
    window.addEventListener("focus", refresh);
    window.addEventListener("pageshow", refresh);
    return () => {
      c.abort();
      window.removeEventListener("focus", refresh);
      window.removeEventListener("pageshow", refresh);
    };
  }, [db, uid, attempt]);
  return { tier: tier?.uid === uid ? tier : undefined, failed, refresh };
}
export function Plan({
  db,
  plan,
  email,
}: {
  email?: string;
  db: SupabaseClient;
  plan: ReturnType<typeof usePlan>;
}) {
  const { tier, failed, refresh } = plan;
  const [busy, set] = useState(false),
    [error, warn] = useState("");
  const [back, returned] = useState("");
  const [delayed, delay] = useState(false);
  useEffect(() => {
    const url = new URL(location.href);
    const state = url.searchParams.get("billing");
    if (state) {
      returned(state);
      url.searchParams.delete("billing");
      history.replaceState(history.state, "", url);
    }
    function resume() { set(false); }
    window.addEventListener("pageshow", resume);
    return () => window.removeEventListener("pageshow", resume);
  }, []);
  const waiting = back === "success" && !tier?.paid;
  useEffect(() => {
    if (!waiting && back !== "return") return;
    const timers = [2500, 8000, 20000, 45000].map(time => setTimeout(refresh, time));
    timers.push(setTimeout(() => delay(true), 46000));
    return () => timers.forEach(clearTimeout);
  }, [waiting, back]);
  useEffect(() => {
    if (tier?.paid && back === "success") returned("confirmed");
  }, [tier?.paid, back]);
  async function open() {
    if (!tier || busy || (waiting && !tier.manage)) return;
    set(true);
    warn("");
    try {
      const {
        data: { session },
      } = await db.auth.getSession();
      if (!session || session.user.id !== tier.uid) { warn("Your session changed. Sign in again before opening billing."); set(false); return; }
      const { data, error } = await db.functions.invoke("lab-billing", {
        body: { action: tier.manage ? "portal" : "checkout" },
      });
      if (error) {
        const response = error.context as Response | undefined;
        const reason = await response?.clone?.().json().catch(() => null);
        warn(response?.status === 401 ? "Your session expired. Sign in again."
          : reason?.code === "checkout_pending" ? "Another checkout is open. Return to that tab or wait for it to expire."
          : response?.status === 409 ? "Checkout is paused. Refresh access and check your current plan before trying again."
          : "Billing is temporarily unavailable. Try again shortly.");
        set(false);
        refresh();
        return;
      }
      if (
        typeof data?.url !== "string" ||
        new URL(data.url).origin !==
          (tier.manage
            ? "https://billing.stripe.com"
            : "https://checkout.stripe.com")
      )
        throw Error();
      location.assign(data.url);
    } catch {
      warn("Stripe could not open. Check your connection and try again.");
      set(false);
      refresh();
    }
  }
  if (!tier)
    return (
      <div role="status" className="tier">
        {failed ? "Unable to verify your plan." : "Checking your plan…"}
        {failed && (
          <button className="btn" onClick={refresh}>
            Retry
          </button>
        )}
      </div>
    );
  const identity = (
    <small style={{ overflowWrap: "anywhere" }}>
      Signed in as {email}
      <button type="button" className="textbtn" onClick={refresh}>Refresh access</button>
    </small>
  );
  if (tier.owner)
    return (
      <div className="tier">
        <div>
          <strong><ShieldCheck size={18} /> Owner account</strong>
          {identity}
          <small>Full backtesting access · No free tests deducted</small>
        </div>
      </div>
    );
  return (
    <div className="tier">
      <div>
        <strong>
          <ShieldCheck size={18} />
          {tier.paid
            ? (tier.cancelling ? "Trader · Renewal off" : "Trader · Active")
            : tier.manage ? "Trader · Check billing"
            : tier.left ? "Explorer · " + tier.left + " of 2 free tests left"
            : "Explorer · Both free tests used"}
        </strong>
        {identity}
        {!tier.paid && !tier.manage && (
          <div className="slots">
            {[0, 1].map((i) => (
              <i
                key={i}
                style={{ background: i < tier.left ? "#11a696" : "#ccdaec" }}
              />
            ))}
          </div>
        )}
        <small>
          {tier.paid
            ? tier.cancelling
              ? "Access continues until the end of this billing period. Check the end date in Stripe."
              : "Keep testing and saving strategies. Update payment details or cancel in Manage billing."
            : tier.manage ? "Access is pending. Check payment details in Manage billing." : tier.left
              ? "Each new saved test counts, including zero-trade runs. Reviewing rules is free."
              : "Subscribe to run more tests. Your saved results and Indicator Lab stay available."}
        </small>
        <p><strong>Trader · €18.99/month</strong> · No fixed monthly backtest limit while active. Individual run limits apply.</p>
        <p>The first 100 paying subscribers keep €18.99/month while continuously subscribed. Request a full refund within 14 days of your first payment.</p>
        <p>Renews monthly. Cancel in Manage billing. <a href="/policies.html" target="_blank" rel="noopener">Plans, terms, refunds and privacy</a></p>
        {waiting && <p role="status">{delayed
          ? "Access is still pending. If you have a receipt, contact support with its reference. Please do not pay twice."
          : "Confirming your payment with Stripe. Access will refresh automatically."}</p>}
        {back === "confirmed" && tier.paid && <p role="status">Trader access confirmed. You can run your next test.</p>}
        {back === "cancelled" && <p role="status">Checkout cancelled. Your saved results are still available.</p>}
        {error && <p role="alert">{error}</p>}
        {(error || delayed || tier.manage) && <p><a href="mailto:info@vectoralgoai.com?subject=Billing%20support">Contact billing support</a></p>}
      </div>
      <div>
        <button
          className="btn primary"
          disabled={busy}
          onClick={waiting && !tier.manage ? refresh : open}
        >
          <CreditCard size={16} />
          {busy
            ? "Opening Stripe…"
            : waiting && !tier.manage ? "Check access again" : tier.manage
              ? "Manage billing"
              : "Get Trader · €18.99/month"}
        </button>
        <small>
          {tier.manage
            ? "Stripe billing portal"
            : waiting ? "Awaiting confirmation" : "Monthly via Stripe · Cancel in Manage billing"}
        </small>
      </div>
    </div>
  );
}

