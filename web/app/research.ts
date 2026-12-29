import type { SupabaseClient } from "@supabase/supabase-js";
export type Run = {
  id: string;
  user_id: string;
  record_hash: string;
  strategy_name: string;
  observations?: unknown;
  repair?: {
    research_status?:"unverified"|"more_evidence"|"forward_test_only";
    original_stress?: {development?:Metrics;holdout?:Metrics};
    holdout_shuffle?: {runs:number;trades:number;p50:number;p95:number};
    development_breakdown?:Record<string, Record<string,{trades:number;losses:number;net:number}>>;
    paired?:boolean; selected_index?:number; weeks?:number; min_weekly?:number; exploratory?:boolean;
    conclusion:string; selected?:string; version?:number; diagnosis?:string[]; data_sha256?:string; windows?:Metrics[];
    trials:{label:string;parents?:[number,number];return_gain_pp?:number;drawdown_change_pp?:number;shortfall?:number;metrics?:Metrics;reason:string;windows?:Metrics[];stress?:Metrics;median_gain?:number}[];
    holdout?:Metrics; stress?:Metrics;
    patch?:Partial<Pick<import("./builder").Idea,"cooldown"|"zones"|"text"|"session">>;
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
    data_coverage?: { source?: string; symbol?: string; candle_quality?: {checked:number;flagged:number;large_range:number;gap:number;flat:number;latest:string[]} };
  };
  holdout_metrics: Metrics;
  development_metrics: Metrics;
};
type Metrics = Record<string, number | null>;
const reserved = ["trial-run-1", "trial-run-2"];
function readReport(value:unknown): Run["repair"] {
  const r=value as Run["repair"];
  if (!r || typeof r.conclusion!=="string" || !Array.isArray(r.trials) ||
      r.trials.length>((r.version===5||r.version===6)&&r.paired===true?8:5) || !r.trials.every(t=>t && typeof t.label==="string" && typeof t.reason==="string")) return;
  const windowsOK = (items?:Metrics[]) => items==null || (Array.isArray(items) && items.length===3 && items.every(m=>m && typeof m==="object"));
  if ((r.diagnosis && (!Array.isArray(r.diagnosis) || !r.diagnosis.every(s=>typeof s==="string"))) ||
      !windowsOK(r.windows) || r.trials.some(t=>!windowsOK(t.windows)) ||
      (r.selected!=null && typeof r.selected!=="string") ||
      (r.data_sha256!=null && typeof r.data_sha256!=="string")) return;
  const paired=(r.version===5||r.version===6)&&r.paired===true;
  const singles=r.trials.filter(t=>!t.parents).length;
  if(singles>5||r.trials.length-singles>3)return;
  for(const [i,t] of r.trials.entries()){
    if(t.parents!==undefined){
      if(!paired||!Array.isArray(t.parents)||t.parents.length!==2||
          !t.parents.every(n=>Number.isInteger(n)&&n>=0&&n<i&&!r.trials[n].parents)||
          t.parents[0]>=t.parents[1])return;
    }
  }
  const chosen=r.selected_index;
  if(chosen!==undefined&&(!Number.isInteger(chosen)||r.trials[chosen]?.label!==r.selected))return;
  const pairChosen=paired&&chosen!==undefined&&!!r.trials[chosen]?.parents;
  if((r.version===5||r.version===6)&&r.patch&&(chosen===undefined||!r.selected||r.exploratory||!r.holdout||!r.stress))return;
  if (r.patch && (typeof r.patch!=="object" || Array.isArray(r.patch) || Object.keys(r.patch).length<1 ||
      Object.keys(r.patch).length>(pairChosen?2:1) ||
      (r.patch.session!==undefined&&(!paired||!["London","New York","Tokyo"].includes(r.patch.session))) ||
      (r.patch.text!==undefined && typeof r.patch.text!=="string") ||
      (r.patch.zones!==undefined && !["standard","strict","early"].includes(r.patch.zones)) ||
      (r.patch.cooldown!==undefined && ![1,3].includes(r.patch.cooldown)))) return;
  if (r.patch && !Object.keys(r.patch).every(k=>["zones","cooldown","text","session"].includes(k))) return;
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
