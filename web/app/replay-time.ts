import type { Fill } from "./history";

// Bar timestamps identify the open. Only a scheduled session liquidation is
// recorded at the end of the final 15-minute candle.
export function matchesReplay(
  bars: readonly (readonly [string, ...number[]])[],
  {entry, exit}: {entry:number; exit:number},
  fill: Pick<Fill,"entry_time"|"exit_time"|"exit_reason"|"signal_time">,
  timeframe: string,
): boolean {
  if (!Number.isInteger(entry) || !Number.isInteger(exit) ||
      entry < 1 || exit < entry || exit >= bars.length) return false;
  const sessionClose = fill.exit_reason === "session_close";
  if (sessionClose && timeframe !== "15m") return false;
  const delay = sessionClose ? 15 * 60_000 : 0;
  return (!fill.signal_time || Date.parse(bars[entry-1][0]) === Date.parse(fill.signal_time)) &&
    Date.parse(bars[entry][0]) === Date.parse(fill.entry_time) &&
    Date.parse(bars[exit][0]) + delay === Date.parse(fill.exit_time);
}
