import type { SupabaseClient } from "@supabase/supabase-js";
export type Fill = {
  entry_time: string;
  exit_time: string;
  direction: string;
  exit_reason: string;
  pnl: number;
  entry_price: number;
  exit_price: number;
  trading_cost?: number;
  size?: number;
  initial_stop?: number;
  initial_target?: number;
  rr?: number;
  signal_time?: string;
};
export function unpack(
  row: {
    user_id: string;
    id: string;
    trade_records: Fill[];
    strategy_yaml: string;
  },
  uid: string,
  id: string,
  count: number,
) {
  if (!uid || row?.user_id !== uid || row.id !== id)
    throw Error("Wrong record");
  const fills = row.trade_records;
  if (
    !Array.isArray(fills) ||
    fills.length !== count ||
    !fills.every(
      (t) =>
        t &&
        Number.isFinite(t.pnl) &&
        typeof t.entry_time === "string" &&
        typeof t.exit_time === "string" &&
        [t.entry_price, t.exit_price].every(Number.isFinite),
    )
  )
    throw Error("Incomplete ledger");
  const capital = Number(
    row.strategy_yaml?.match(
      /^risk:\s*\n(?:[ \t]+[^\n]*\n)*?[ \t]+capital:[ \t]*([\d.]+(?:e[+-]?\d+)?)\s*$/im,
    )?.[1],
  );
  let net = 0,
    peak = 0,
    wins = 0;
  const point = (i: number, stamp: string) => ({
    i,
    stamp,
    balance: capital > 0 ? capital + net : net,
    drawdown:
      capital > 0 ? ((net - peak) / (capital + peak)) * 100 : net - peak,
  });
  const curve = [point(0, "Start")];
  fills.forEach((f, i) => {
    net += f.pnl;
    peak = Math.max(net, peak);
    if (f.pnl > 0) wins++;
    curve.push(point(i + 1, f.exit_time));
  });
  return { curve, fills, capital, net, wins };
}
export async function readLedger(
  db: SupabaseClient,
  uid: string,
  id: string,
  count: number,
  signal: AbortSignal,
) {
  const { data, error } = await db
    .from("research_records")
    .select("id,user_id,trade_records,strategy_yaml")
    .eq("user_id", uid)
    .eq("id", id)
    .abortSignal(signal)
    .single();
  if (error) throw Error("Unable to load ledger");
  return unpack(data, uid, id, count);
}
export function csv(fills: Fill[]) {
  const fields: (keyof Fill)[] = [
    "signal_time",
    "entry_time",
    "exit_time",
    "direction",
    "entry_price",
    "exit_price",
    "initial_stop",
    "initial_target",
    "size",
    "trading_cost",
    "pnl",
    "rr",
    "exit_reason",
  ];
  function cell(value: unknown) {
    if (typeof value === "number") return String(value);
    const s = String(value ?? "");
    return (
      '"' + (/^\s*[=+@-]/.test(s) ? "'" : "") + s.replaceAll('"', '""') + '"'
    );
  }
  return [
    fields.join(","),
    ...fills.map((f) => fields.map((k) => cell(f[k])).join(",")),
  ].join("\r\n");
}
