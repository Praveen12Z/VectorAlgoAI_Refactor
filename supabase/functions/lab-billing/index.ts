import Stripe from "npm:stripe@18.5.0";
import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

export function env(name: string): string {
  const value = Deno.env.get(name);
  if (!value) throw new Error(`Missing server configuration: ${name}`);
  return value;
}

export const stripe = new Stripe(env("STRIPE_SECRET_KEY"));
export const admin = createClient(
  env("SUPABASE_URL"),
  env("SUPABASE_SERVICE_ROLE_KEY"),
  {
    auth: { persistSession: false, autoRefreshToken: false },
  },
);

export async function authenticatedUser(req: Request) {
  const token = (req.headers.get("Authorization") || "").replace(
    /^Bearer\s+/i,
    "",
  );
  if (!token) throw new Error("Missing authorization token");
  const { data, error } = await admin.auth.getUser(token);
  if (error || !data.user) throw new Error("Invalid or expired session");
  return data.user;
}

const site = "https://app.vectoralgoai.com";
const headers = {
  "Access-Control-Allow-Origin": site,
  "Access-Control-Allow-Headers":
    "authorization, apikey, content-type, x-client-info",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
  "Cache-Control": "no-store",
};
const reply = (data: unknown, status = 200) =>
  Response.json(data, { headers, status });
Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers });
  if (req.method !== "POST") return reply({}, 405);
  const action = (await req.json().catch(() => null))?.action;
  if (!["offer", "checkout", "portal"].includes(action)) return reply({}, 400);
  const user =
    action === "offer" ? null : await authenticatedUser(req).catch(() => null);
  if (action !== "offer" && (!user?.email_confirmed_at || user.is_anonymous))
    return reply({}, 401);
  try {
    if (action === "portal" && user) {
      const { data, error } = await admin
        .from("subscriptions")
        .select("stripe_customer_id")
        .eq("user_id", user.id)
        .maybeSingle();
      if (error || !data?.stripe_customer_id) return reply({}, 404);
      const portal = await stripe.billingPortal.sessions.create({
        customer: data.stripe_customer_id,
        return_url: site + "/?billing=return",
      });
      return reply({ url: portal.url });
    }
    const price = await stripe.prices.retrieve(env("STRIPE_PRICE_ID"));
    const valid =
      price.active &&
      price.unit_amount === 1899 &&
      price.currency === "eur" &&
      price.recurring?.interval === "month" &&
      price.recurring.interval_count === 1;
    if (action === "offer")
      return reply({
        live: price.livemode,
        valid,
        amount: price.unit_amount,
        currency: price.currency,
        interval: price.recurring?.interval,
      });
    if (!valid || !price.livemode || !user) return reply({}, 409);
    const { data, error } = await admin
      .from("subscriptions")
      .select("stripe_customer_id,status")
      .eq("user_id", user.id)
      .maybeSingle();
    if (
      error ||
      !["none", "canceled", "incomplete_expired"].includes(
        data?.status || "none",
      )
    )
      return reply({}, 409);
    let id = data?.stripe_customer_id;
    if (!id) {
      const c = await stripe.customers.create(
        { email: user.email, metadata: { supabase_user_id: user.id } },
        { idempotencyKey: "lab-customer-" + user.id },
      );
      id = c.id;
      const saved = await admin
        .from("subscriptions")
        .upsert(
          {
            user_id: user.id,
            stripe_customer_id: id,
            updated_at: new Date().toISOString(),
            ...(!data ? { status: "none" } : {}),
          },
          { onConflict: "user_id" },
        );
      if (saved.error) return reply({}, 503);
    }
    const current = await stripe.subscriptions.list({
      customer: id,
      status: "all",
      limit: 100,
    });
    if (
      current.has_more ||
      current.data.some(
        (s) => !["canceled", "incomplete_expired"].includes(s.status),
      )
    )
      return reply({}, 409);
    const open = await stripe.checkout.sessions.list({
      customer: id,
      status: "open",
      limit: 20,
    });
    const prior = open.data.find(
      (s) =>
        s.mode === "subscription" &&
        s.client_reference_id === user.id &&
        s.success_url === site + "/?billing=success" &&
        s.metadata?.price === price.id,
    );
    if (prior?.url) return reply({ url: prior.url });
    const session = await stripe.checkout.sessions.create(
      {
        mode: "subscription",
        customer: id,
        line_items: [{ price: price.id, quantity: 1 }],
        client_reference_id: user.id,
        metadata: { supabase_user_id: user.id, price: price.id },
        subscription_data: { metadata: { supabase_user_id: user.id } },
        success_url: site + "/?billing=success",
        cancel_url: site + "/?billing=cancelled",
      },
      {
        idempotencyKey:
          "lab-" +
          user.id +
          "-" +
          price.id +
          "-" +
          Math.floor(Date.now() / 300000),
      },
    );
    return reply({ url: session.url });
  } catch {
    return reply({}, 503);
  }
});
