import type { SupabaseClient } from "@supabase/supabase-js";
export type Run = {
  id: string;
  user_id: string;
  record_hash: string;
  strategy_name: string;
  market: string;
  timeframe: string;
  validation_status: string;
  data_start: string;
  data_end: string;
  created_at: string;
  data_bars: number;
  full_metrics: Metrics & {
    data_coverage?: { source?: string; symbol?: string };
  };
  holdout_metrics: Metrics;
  development_metrics: Metrics;
};
type Metrics = Record<string, number | null>;
const reserved = ["trial-run-1", "trial-run-2"];
export function owned(rows: Run[], uid: string) {
  if (!uid || !Array.isArray(rows) || rows.some((row) => row.user_id !== uid))
    throw new Error("Unverified results");
  return rows.filter((row) => !reserved.includes(row.record_hash));
}
export async function research(
  db: SupabaseClient,
  uid: string,
  signal: AbortSignal,
) {
  const { data, error } = await db
    .from("research_records")
    .select(
      "id,user_id,record_hash,strategy_name,market,timeframe,validation_status,data_start,data_end,created_at,data_bars,full_metrics,holdout_metrics,development_metrics",
    )
    .eq("user_id", uid)
    .not("record_hash", "in", "(" + reserved.join(",") + ")")
    .order("created_at", { ascending: false })
    .limit(25)
    .abortSignal(signal);
  if (error || !data) throw new Error("Unable to load research");
  return owned(data, uid);
}
export function config(url?: string, key?: string) {
  if (
    !url ||
    !/^https:\/\/[a-z0-9-]+\.supabase\.co\/?$/.test(url) ||
    !key ||
    !/^sb_publishable_[a-zA-Z0-9_-]+$/.test(key)
  )
    return null;
  return { url, key };
}
