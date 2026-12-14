import type { SupabaseClient } from "@supabase/supabase-js";
export type Run = {
  id: string;
  user_id: string;
  record_hash: string;
  strategy_name: string;
  observations?: unknown;
  repair?: {
    conclusion:string; selected?:string;
    trials:{label:string;metrics?:Metrics;reason:string}[];
    holdout?:Metrics; stress?:Metrics;
    patch?:Partial<Pick<import("./builder").Idea,"cooldown"|"zones"|"text">>;
  };
  source_text?: string;
  execution_assumptions?: {
    input?: import("./builder").Idea;
    holdout_start?: string;
    holdout_pct?: number;
    cost_model?: {
      spread_points: number;
      slippage_points_per_side: number;
      commission_per_unit_round_turn: number;
    };
  };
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
function readReport(value:unknown): Run["repair"] {
  const r=value as Run["repair"];
  if (!r || typeof r.conclusion!=="string" || !Array.isArray(r.trials) ||
      r.trials.length>5 || !r.trials.every(t=>t && typeof t.label==="string" && typeof t.reason==="string")) return;
  if (r.patch && !Object.keys(r.patch).every(k=>["zones","cooldown","text"].includes(k))) return;
  return r;
}
export function owned(rows: (Omit<Run,"repair">&{repair?:unknown})[], uid: string):Run[] {
  if (!uid || !Array.isArray(rows) || rows.some((row) => row.user_id !== uid))
    throw new Error("Unverified results");
  return rows.filter((row) => !reserved.includes(row.record_hash)).map(({repair,...row})=>
    repair ? {...row,repair:readReport(repair)} : row);
}
export type Outcome = { hash: string; reused: boolean };
export async function research(
  db: SupabaseClient,
  uid: string,
  signal: AbortSignal,
  hash?: string,
) {
  const query = () =>
    db
      .from("research_records")
      .select(
        "id,user_id,record_hash,strategy_name,source_text,execution_assumptions,market,timeframe,validation_status,data_start,data_end,created_at,data_bars,observations:regime_analysis->observations,repair:regime_analysis->repair_v1,full_metrics,holdout_metrics,development_metrics",
      )
      .eq("user_id", uid);
  const { data, error } = await query()
    .not("record_hash", "in", "(" + reserved.join(",") + ")")
    .order("created_at", { ascending: false })
    .limit(25)
    .abortSignal(signal);
  if (error || !data) throw new Error("Unable to load research");
  const rows = owned(data, uid);
  if (!hash || rows.some((r) => r.record_hash === hash)) return rows;
  if (!/^[a-f0-9]{64}$/.test(hash)) throw Error("Invalid record");
  const extra = await query()
    .eq("record_hash", hash)
    .limit(1)
    .abortSignal(signal);
  if (extra.error || !extra.data || extra.data[0]?.record_hash !== hash)
    throw Error("Saved test unavailable");
  return [...owned(extra.data, uid), ...rows];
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
