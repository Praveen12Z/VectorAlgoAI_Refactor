import { useState, useRef } from "react";
import type { SupabaseClient } from "@supabase/supabase-js";
import {Attachment,info} from "./archive";
import catalog from "./starters.json";
const {groups}=catalog;
type Prices = {
  label: string;
  source: string;
  rows: [string, number, number, number, number, number | null][];
};
export function Market({
  db,
  uid,
  login,
}: {
  db?: SupabaseClient;
  uid?: string;
  login: () => void;
}) {
  const ref = useRef<HTMLIFrameElement>(null);
  const [tf, time] = useState("1h"),
    [bars, show] = useState<Prices>(),
    [busy, set] = useState(false),
    [error, warn] = useState("");
  const [symbol,choose]=useState("NAS100"),[arch,mode]=useState(false),[years,windowSize]=useState(2),[file,attach]=useState("");
  const pack=info(symbol,tf);
  function reset(){mode(false);windowSize(2);attach("");show(undefined);warn("")}
  async function fetchBars(form: HTMLFormElement) {
    if (!uid || !db) return login();
    if(arch&&pack?.file_required&&!file){warn("Attach the verified research archive.");return}
    set(true);
    warn("");
    const fields = new FormData(form);
    try {
      const {
        data: { session },
      } = await db.auth.getSession();
      if (!session || session.user.id !== uid) throw Error();
      const r = await fetch(
        process.env.NEXT_PUBLIC_BACKTEST_API + "/indicator-history",
        {
          method: "POST",
          headers: {
            Authorization: "Bearer " + session.access_token,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            archive:arch,attachment:arch&&file?file:undefined,market: fields.get("market"),
            timeframe: tf,
            years: Number(fields.get("years")),
          }),
          redirect: "error",
          signal: AbortSignal.timeout(90000),
        },
      );
      if (!r.ok) throw Error();
      const data: Prices = await r.json();
      if (!data.rows.length) throw Error();
      show(data);
      ref.current?.contentWindow?.postMessage({ history: data }, "*");
    } catch {
      warn(
        "Couldn’t load that market. The simulation below is unchanged. Try daily bars or a CSV.",
      );
    } finally {
      set(false);
    }
  }
  const last = bars?.rows.at(-1),
    prev = bars?.rows.at(-2);
  return (
    <>
      <section>
        <form
          className="marketbar"
          onSubmit={(e) => {
            e.preventDefault();
            void fetchBars(e.currentTarget);
          }}
        >
          <label>
            Market or Yahoo ticker
            <input
              name="market"
              list="symbols"
              required
              value={symbol} disabled={busy} onChange={e=>{choose(e.target.value.toUpperCase());reset()}}
              maxLength={30}
            />
          </label>
          <datalist id="symbols">
            {Object.entries(groups).flatMap(([group, tickers]) =>
              tickers.map((t) => (
                <option key={group + t} value={t}>
                  {group}
                </option>
              )),
            )}
          </datalist>
          <label>
            Timeframe
            <select value={tf} disabled={busy} onChange={(e) => {time(e.target.value);reset()}}>
              {["5m", "15m", "1h", "4h", "1d"].map((f) => (
                <option key={f}>{f}</option>
              ))}
            </select>
          </label>
          <label>
            History
            <select disabled={busy} name="years" value={arch?years:["5m","15m"].includes(tf)?1:years} onChange={e=>windowSize(+e.target.value)}>
            {(arch&&pack?Object.keys(pack.windows).map(Number):Array.from({length:["5m","15m"].includes(tf)?1:tf==="1d"?15:2},(_,i)=>i+1)).map(y=><option key={y} value={y}>{!arch&&["5m","15m"].includes(tf)?"60d + cache":y+"y"}</option>)}
            </select>
          </label>
          <button className="btn primary" disabled={busy}>
            {busy
              ? "Loading…"
              : uid
                ? "Load market history"
                : "Sign in for market data"}
          </button>
        </form>
        {pack&&<label className="approve"><input type="checkbox" disabled={busy} checked={arch} onChange={e=>{reset();mode(e.target.checked)}}/> Use multi-year archive</label>}
        {arch&&pack&&<Attachment market={symbol} tf={tf} years={years} attach={attach}/>}
        {error && <p role="alert">{error}</p>}
        {bars && last && prev && (
          <div>
            <div className="ledgerFacts">
              <div>
                Loaded series<b>{bars.label}</b>
              </div>
              <div>
                Last close
                <b>
                  {last[1].toLocaleString("en-US", {
                    maximumFractionDigits: 7,
                  })}
                </b>
              </div>
              <div>
                Last bar change
                <b>{((last[1] / prev[1] - 1) * 100).toFixed(2)}%</b>
              </div>
              <div>
                Bars<b>{bars.rows.length}</b>
              </div>
            </div>
            <p>
              {bars.rows[0][0].slice(0, 10)} – {last[0].slice(0, 10)} ·{" "}
              {bars.source} {last[5] === null ? "Volume unavailable." : ""}
            </p>
          </div>
        )}
      </section>
      <iframe
        ref={ref}
        sandbox="allow-scripts allow-downloads"
        title="Indicator Lab"
        src="./lab.html"
        onLoad={() => {
          if (bars)
            ref.current?.contentWindow?.postMessage({ history: bars }, "*");
        }}
      />
    </>
  );
}
