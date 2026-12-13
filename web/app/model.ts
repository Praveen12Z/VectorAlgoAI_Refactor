export type Trade = [
  string,
  string,
  string,
  number,
  number,
  number,
  number | null,
  number,
  number,
  string,
  number?,
];
export const number = (x: number) =>
  x.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
export const signed = (x: number) => (x > 0 ? "+" : "") + number(x);
export function date(t: string, hour = false) {
  return new Date(t).toLocaleString("en-US", {
    timeZone: "America/New_York",
    month: "short",
    day: "numeric",
    year: "numeric",
    ...(hour ? { hour: "2-digit", minute: "2-digit", hour12: false } : {}),
  });
}
export function summarize(rows: Trade[], initial = 25000) {
  let pnl = 0,
    peak = initial,
    gain = 0,
    loss = 0,
    wins = 0,
    dd = 0;
  const curve = [
    { i: 0, balance: initial, drawdown: 0, stamp: date(rows[0][1]) },
  ];
  rows.forEach((t, index) => {
    pnl += t[7];
    if (t[7] > 0) {
      gain += t[7];
      wins++;
    } else loss -= t[7];
    const balance = initial + pnl;
    peak = Math.max(peak, balance);
    const drawdown = 100 * (balance / peak - 1);
    dd = Math.min(dd, drawdown);
    curve.push({ i: index + 1, balance, drawdown, stamp: date(t[2]) });
  });
  return {
    pnl,
    curve,
    dd,
    wins,
    rate: (wins * 100) / rows.length,
    factor: loss ? number(gain / loss) : "—",
    percent: (100 * pnl) / initial,
  };
}
