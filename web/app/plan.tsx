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
    save(undefined);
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
      if (!c.signal.aborted) fail(true);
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
    [error, warn] = useState(false);
  const [back, returned] = useState("");
  useEffect(() => {
    const url = new URL(location.href),
      state = url.searchParams.get("billing");
    if (state) {
      returned(state);
      url.searchParams.delete("billing");
      history.replaceState(null, "", url);
    }
    if (state !== "success") return;
    const timers = [2500, 8000, 20000].map((time) => setTimeout(refresh, time));
    return () => timers.forEach(clearTimeout);
  }, []);
  async function open() {
    if (!tier || busy) return;
    set(true);
    warn(false);
    try {
      const {
        data: { session },
      } = await db.auth.getSession();
      if (!session || session.user.id !== tier.uid) throw Error();
      const { data, error } = await db.functions.invoke("lab-billing", {
        body: { action: tier.manage ? "portal" : "checkout" },
      });
      if (
        error ||
        typeof data?.url !== "string" ||
        new URL(data.url).origin !==
          (tier.manage
            ? "https://billing.stripe.com"
            : "https://checkout.stripe.com")
      )
        throw Error();
      location.assign(data.url);
    } catch {
      warn(true);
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
            ? "Strategy Lab · Active"
            : tier.left
              ? tier.left + " of 2 free backtests left"
              : "Free tests used"}
        </strong>
        {identity}
        {!tier.paid && (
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
              ? "Cancels at period end"
              : "Subscription includes saved strategy tests."
            : tier.left
              ? "Each new saved test counts, including zero-trade runs. Reviewing rules is free."
              : "Subscribe to run more tests. Your saved results and Indicator Lab stay available."}
        </small>
        {back === "success" && !tier.paid && (
          <p role="status">
            Waiting for Stripe confirmation.{" "}
            <button className="textbtn" onClick={refresh}>
              Check again
            </button>
          </p>
        )}
        {back === "cancelled" && <p>Checkout cancelled.</p>}
        {error && (
          <p role="alert">
            Stripe couldn’t open.{" "}
            <a href="mailto:info@vectoralgoai.com">Contact billing support</a>
          </p>
        )}
      </div>
      <div>
        <button
          className="btn primary"
          disabled={busy || (back === "success" && !tier.manage)}
          onClick={open}
        >
          <CreditCard size={16} />
          {busy
            ? "Opening Stripe…"
            : tier.manage
              ? "Manage billing"
              : "Subscribe · €18.99/month"}
        </button>
        <small>
          {tier.manage
            ? "Stripe billing portal"
            : "Recurring via Stripe · Cancel anytime"}
        </small>
      </div>
    </div>
  );
}
