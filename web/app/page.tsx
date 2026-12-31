"use client";
import {ExampleEvidence} from "./evidence-panel";
import { useDashboardRelease } from "./release";
import { useEffect, useRef, useState } from "react";
import {
  LayoutDashboard,
  BookOpen,
  SlidersHorizontal,
  ClipboardList,
  ExternalLink,
  Download,
  Plus,
  Menu,
  X,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChartNoAxesCombined,
  Target,
  TrendingUp,
  TrendingDown,
  Layers3,
  Info,
  Search,
  CreditCard,
  Settings2,
  FileText,
} from "lucide-react";
import {
  AreaChart,
  Area,
  CartesianGrid,
  ResponsiveContainer,
  XAxis,
  YAxis,
  Tooltip,
} from "recharts";
import { Plan, usePlan } from "./plan";
import { Market } from "./market";
import catalog from "./starters.json";
const {starters}=catalog;
import { Guest } from "./audit";
import type { Run } from "./research";
import { Builder } from "./builder";
import {PriceWorkspace} from "./price-action";
import {ChartCandlestick} from "lucide-react";
import {Founders} from "./founders";
import Script from "next/script";
import { Account, useAccount } from "./account";
import { CircleUserRound, MessagesSquare } from "lucide-react";
import ledger from "./ledger.json";
import { date, signed, number, summarize, type Trade } from "./model";

const pages = [
  "Example results",
  "Strategy library",
  "Indicator Lab",
  "Example trades",
  "My dashboard",
  "Strategy builder",
  "Price Action",
];
const icons = [
  LayoutDashboard,
  BookOpen,
  SlidersHorizontal,
  ClipboardList,
  CircleUserRound,
  Plus,
  ChartCandlestick,
];
const names = ["RSI2 Pullback", "EMA Reclaim"];
const reasons: Record<string, string> = {
  SL: "Stop loss",
  TP: "Profit target",
  TIME: "Time exit",
  SIGNAL: "Signal exit",
};
function download(rows: Trade[]) {
  const url = URL.createObjectURL(
    new Blob(
      [
        [
          "Signal UTC,Entry UTC,Exit UTC,Entry,Exit,Stop,Target,Net P&L,R,Exit reason,Cost",
          ...rows.map((t) => [...t.slice(0, 10), t[10] ?? ""].join(",")),
        ].join("\n"),
      ],
      { type: "text/csv" },
    ),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = "vectoralgo-trades.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
export default function Page() {
  const [outcome, setOutcome] = useState<import("./research").Outcome>();
  const [page, setPage] = useState(4),
    [drawer, setDrawer] = useState(false),
    [ema, setEma] = useState(false),
    [cost, setCost] = useState(false),
    [threshold, setThreshold] = useState<"45" | "50">("50"),
    [period, setPeriod] = useState("All trades"),
    [metric, setMetric] = useState<"balance" | "drawdown">("balance"),
    [query, setQuery] = useState(""),
    [offset, setOffset] = useState(0),
    [detail, setDetail] = useState<Trade | null>(null),
    [modal, setModal] = useState("");
  useEffect(() => {
    if (new URLSearchParams(location.search).get("start") === "sandbox")
      setPage(5);
  }, []);
  const [duplicate, clone] = useState<Run>();
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (modal) dialog.current?.showModal();
    else dialog.current?.close();
  }, [modal]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDrawer(false);
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  const navigate = (n: number) => {
    setDrawer(false);
    setModal("");
    setQuery("");
    setOffset(0);
    setOutcome(undefined);
    setPage(n);
    window.scrollTo(0, 0);
  };
  const account = useAccount((uid) => {
    const resume = uid && sessionStorage.getItem("va-view:" + uid);
    navigate(new URLSearchParams(location.search).has("billing") ? 4 : resume==="price" ? 6 : resume==="builder" ? 5 : 4);
  });
  useEffect(() => {
    if (!account.user) return;
    const key = "va-view:" + account.user.id;
    if (page === 5) sessionStorage.setItem(key, "builder");
    else if(page===6) sessionStorage.setItem(key,"price");
    else sessionStorage.removeItem(key);
  }, [page, account.user?.id]);
  useDashboardRelease(account.user?.id, page === 4 && !outcome && !modal && !detail);
  const plan = usePlan(account.db, account.user?.id);
  useEffect(()=>{
    const link=()=>window.dispatchEvent(new CustomEvent("va-member",{detail:account.user?account.db:null}));
    link();window.addEventListener("va-ready",link);
    return ()=>window.removeEventListener("va-ready",link);
  },[account.user,account.db]);
  const [starter, setStarter] = useState({ i: 0, id: 0 });
  const locked = !!plan.tier && !plan.tier.paid && !plan.tier.left;
  const all = (
    ema ? ledger[cost ? "double_cost" : "base_cost"][threshold] : ledger.pull
  ) as Trade[];
  const start = !ema && period === "Holdout" ? 100 : 0;
  const rows = all.slice(
    start,
    !ema && period === "Development" ? 100 : undefined,
  );
  const initial = 25000 + all.slice(0, start).reduce((a, r) => a + r[7], 0);
  const stats = summarize(rows, initial);
  const matches = rows
    .map((t, i) => ({ t, id: i + start + 1 }))
    .reverse()
    .filter(({ t, id }) =>
      [
        date(t[1]),
        date(t[2]),
        reasons[t[9]] || t[9],
        String(id),
        t[7] > 0 ? "win" : "loss",
      ]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
    );
  const limit = page === 3 ? 12 : 5;
  const dd = metric === "drawdown";
  const color = dd ? "#d66954" : "#315ff6";
  const settings = (
    <div className="flex items-center flex-wrap gap-2">
      <label className="select">
        <Layers3 size={16} />
        <select
          aria-label="Strategy"
          value={ema ? 1 : 0}
          onChange={(e) => {
            setEma(e.target.value === "1");
            setPeriod("All trades");
            setOffset(0);
            setQuery("");
          }}
        >
          {names.map((n, i) => (
            <option value={i} key={n}>
              {n}
            </option>
          ))}
        </select>
        <ChevronDown size={15} />
      </label>
      {ema ? (
        <>
          <button
            className="btn"
            onClick={() => {
              setThreshold(threshold === "50" ? "45" : "50");
              setOffset(0);
            }}
          >
            RSI &gt; {threshold}
          </button>
          <button
            className="btn"
            onClick={() => {
              setCost(!cost);
              setOffset(0);
            }}
          >
            {cost ? "Double costs" : "Base costs"} <Settings2 size={15} />
          </button>
        </>
      ) : (
        <div className="switch">
          {["All trades", "Development", "Holdout"].map((x) => (
            <button
              key={x}
              aria-pressed={x === period}
              onClick={() => {
                setPeriod(x);
                setOffset(0);
              }}
            >
              {x}
            </button>
          ))}
        </div>
      )}
    </div>
  );
  return (
    <div className="shell">
      {drawer && (
        <button
          aria-label="Dismiss navigation"
          className="shade"
          onClick={() => setDrawer(false)}
        />
      )}
      <aside className={drawer ? "shown" : ""}>
        <div className="brand">
          <svg width="37" height="37" viewBox="0 0 72 72" fill="#91aaff">
            <circle cx="14" cy="15" r="7" />
            <circle cx="28" cy="59" r="5" />
            <circle cx="46" cy="14" r="4" />
            <circle cx="9" cy="39" r="4" />
            <path
              d="M22 33 38 11M35 42 48 24M40 58 56 36M55 29 66 14"
              stroke="#91aaff"
              strokeWidth="9"
              strokeLinecap="round"
            />
          </svg>
          <div>
            Vector Algo<span>AI</span>
            <em>“Edge Over Ego.”</em>
          </div>
        </div>
        <div className="navTitle">Workspace</div>
        {[4, 5, 6, 1].map((i) => {
          const n = pages[i];
          const Icon = icons[i];
          return (
            <button
              key={n}
              className={"nav " + (page === i ? "current" : "")}
              onClick={() => navigate(i)}
            >
              <Icon size={19} />
              {n}
            </button>
          );
        })}
        <div className="navTitle">Practice &amp; help</div>
        <a className="nav" href="/forum.html"><MessagesSquare size={18} /> Feedback forum</a>
        <button
          className={"nav " + (page === 2 ? "current" : "")}
          onClick={() => navigate(2)}
        >
          <SlidersHorizontal size={18} />
          Indicator Lab
        </button>
        <button
          className={"nav " + ([0, 3].includes(page) ? "current" : "")}
          onClick={() => navigate(0)}
        >
          <LayoutDashboard size={18} />
          Example backtest
        </button>
        <button
          className="nav"
          onClick={() => {
            setDrawer(false);
            setModal("Guide");
          }}
        >
          <FileText size={18} />
          Quick guide
        </button>
        <div
          style={{
            marginTop: "auto",
            borderTop: "1px solid #ffffff24",
            paddingTop: 12,
          }}
        >
          <button
            className="nav"
            onClick={() => {
              navigate(4);
              plan.refresh();
            }}
          >
            <CreditCard size={18} />
            {plan.tier?.owner ? "Owner account" : account.user ? "Plan & billing" : "Sign in"}
          </button>
          <a className="nav" href="mailto:info@vectoralgoai.com">
            <ExternalLink size={16} />
            Contact support
          </a>
        </div>
      </aside>
      <main>
        <header>
          <button
            aria-label="Menu"
            className="mobile"
            onClick={() => setDrawer(true)}
          >
            <Menu />
          </button>
          <span>Strategy Lab</span>
          <ChevronRight size={14} />
          <strong>{pages[page]}</strong>
          <div className="grow" />
          {account.user ? (
            <button className="preview" onClick={account.logout}>
              Sign out
            </button>
          ) : page === 4 ? null : (
            <button className="preview" onClick={() => navigate(4)}>
              Sign in
            </button>
          )}
        </header>
        <div className="wrap">
          <Script src="/visits.js" strategy="afterInteractive"/>
          {page===4&&plan.tier?.owner&&account.db&&account.user&&<Founders key={"founders:"+account.user.id} db={account.db}/>}
          {account.db && account.user && (page === 4 || page === 5) && (
            <Plan key={"plan:"+account.user.id} db={account.db} plan={plan} email={account.user.email} />
          )}
          <div hidden={page !== 5 || !account.user}>
            <Builder
              key={(account.user?.id || "guest") + starter.id}
              initial={starter.i}
              restore={starter.id === 0}
              duplicate={
                duplicate?.user_id === account.user?.id ? duplicate : undefined
              }
              locked={locked}
              updatePlan={plan.refresh}
              db={account.db}
              uid={account.user?.id}
              home={(result) => {
                navigate(4);
                setOutcome(result);
                plan.refresh();
              }}
            />
          </div>
          {page === 6 ? <PriceWorkspace key={"price:"+(account.user?.id || "guest")} db={account.db} uid={account.user?.id} login={()=>navigate(4)}/> : page === 5 ? (
            account.user || account.checking ? null : (
              <Guest initial={starter.i}
              login={() => navigate(4)} />
            )
          ) : page === 4 ? (
            <Account
              account={account}
              locked={locked}
              practice={() => navigate(2)}
              library={() => navigate(1)}
              refreshPlan={plan.refresh}
              outcome={outcome}
              build={() => navigate(5)}
              examples={() => navigate(5)}
              duplicate={(r) => {
                clone(r);
                setStarter({ i: 0, id: starter.id + 1 });
                navigate(5);
              }}
            />
          ) : (
            <>
              {" "}
              <div className="heading">
                <div>
                  <h1>{page === 0 ? "Strategy overview" : pages[page]}</h1>
                  <p>
                    {
                      [
                        "Explore historical simulations and inspect individual trades.",
                        "Choose a starting point. Edit its rules and review them for free.",
                        "140 studies · Combine two for free. Simulations here do not use saved backtests.",
                        "Search simulated trades by date, number, outcome or exit.",
                      ][page]
                    }
                  </p>
                </div>
                <div className="flex gap-2">
                  {(page === 0 || page === 3) && (
                    <>
                      <button
                        className="btn"
                        onClick={() =>
                          account.user ? download(rows) : navigate(4)
                        }
                      >
                        <Download size={16} />
                        {account.user ? "Export CSV" : "Sign in to export"}
                      </button>
                      <button
                        className="btn primary"
                        onClick={() => navigate(5)}
                      >
                        <Plus size={18} />
                        New strategy
                      </button>
                    </>
                  )}
                </div>
              </div>
              {(page === 0 || page === 3) && (
                <div className="toolbar">
                  {settings}
                  <span className="meta">
                    NAS100 · {ema ? "1h · Holdout only" : "Daily"} ·{" "}
                    {date(rows[0][1])} – {date(rows.at(-1)![2])}
                  </span>
                </div>
              )}
              {page === 0 && (
                <>
                  <div className="kpis">
                    {(
                      [
                        [
                          "Net return",
                          signed(stats.percent) + "%",
                          signed(stats.pnl) + " units",
                          TrendingUp,
                        ],
                        [
                          "Profit factor",
                          stats.factor,
                          "Gross profit / gross loss",
                          Layers3,
                        ],
                        [
                          "Win rate",
                          number(stats.rate) + "%",
                          stats.wins + " winning trades",
                          Target,
                        ],
                        [
                          "Max drawdown",
                          number(stats.dd) + "%",
                          "Closed equity",
                          TrendingDown,
                        ],
                      ] as const
                    ).map(([label, val, note, Icon], i) => (
                      <section key={label} className={"kpi k" + i}>
                        <div>
                          <span>{label}</span>
                          <Icon size={18} />
                        </div>
                        <b
                          style={{
                            color:
                              i === 3 || (i === 0 && stats.pnl < 0)
                                ? "#c73c50"
                                : i === 0
                                  ? "#00846c"
                                  : undefined,
                          }}
                        >
                          {val}
                        </b>
                        <small>{note}</small>
                      </section>
                    ))}
                  </div>
                  <div className="graphs">
                    <section>
                      <div className="between">
                        <h2>{dd ? "Drawdown" : "Equity curve"}</h2>
                        <div className="switch">
                          {(["balance", "drawdown"] as const).map((x) => (
                            <button
                              key={x}
                              aria-pressed={x === metric}
                              onClick={() => setMetric(x)}
                            >
                              {x === "balance" ? "Equity" : "Drawdown"}
                            </button>
                          ))}
                        </div>
                      </div>
                      <p className="sub">
                        After modeled costs ·{" "}
                        {dd ? "% below peak" : "Account units by closed trade"}
                      </p>
                      <div className="curve">
                        <ResponsiveContainer width="100%" height="100%">
                          <AreaChart
                            data={stats.curve}
                            margin={{ top: 12, right: 14, left: 0, bottom: 0 }}
                          >
                            <defs>
                              <linearGradient
                                id="tint"
                                x1="0"
                                x2="0"
                                y1="0"
                                y2="1"
                              >
                                <stop
                                  offset="0%"
                                  stopColor={color}
                                  stopOpacity=".23"
                                />
                                <stop
                                  offset="100%"
                                  stopColor={color}
                                  stopOpacity=".01"
                                />
                              </linearGradient>
                            </defs>
                            <CartesianGrid
                              vertical={false}
                              stroke="#e5ebf5"
                              strokeDasharray="4 4"
                            />
                            <XAxis
                              dataKey="i"
                              minTickGap={23}
                              tickFormatter={(i) => "#" + (start + i)}
                              tickLine={false}
                              axisLine={false}
                              tickMargin={10}
                            />
                            <YAxis
                              width={57}
                              tickFormatter={(v) =>
                                dd
                                  ? v.toFixed(1) + "%"
                                  : v.toLocaleString("en-US")
                              }
                              domain={["auto", "auto"]}
                              tickLine={false}
                              axisLine={false}
                            />
                            <Tooltip
                              labelFormatter={(_, p) => p?.[0]?.payload.stamp}
                              formatter={(v) => [
                                number(Number(v)) + (dd ? "%" : ""),
                                dd ? "Drawdown" : "Equity",
                              ]}
                            />
                            <Area
                              type="linear"
                              dataKey={metric}
                              stroke={color}
                              strokeWidth={2.2}
                              fill="url(#tint)"
                              baseValue={dd ? 0 : "dataMin"}
                              animationDuration={420}
                            />
                          </AreaChart>
                        </ResponsiveContainer>
                      </div>
                    </section>
                    <section className="breakdown">
                      <div className="between">
                        <h2>Trade outcomes</h2>
                        <button
                          aria-label="Calculation details"
                          onClick={() => setModal("Guide")}
                        >
                          <Info size={17} />
                        </button>
                      </div>
                      <p className="sub">
                        {ema
                          ? "VA-001 · EMA Reclaim"
                          : "VA-003 · RSI2 Pullback"}
                      </p>
                      <div
                        className="outcomeRing"
                        style={{
                          background:
                            "conic-gradient(#09ab91 " +
                            stats.rate +
                            "%,#ff8290 0)",
                        }}
                      >
                        <div>
                          <b>{rows.length}</b>
                          <span>Trades</span>
                        </div>
                      </div>
                      {["Winners", "Losses"].map((l, i) => (
                        <div className="outcome" key={l}>
                          <i
                            style={{ background: i ? "#ff8290" : "#09ab91" }}
                          />
                          {l}
                          <div className="grow" />
                          <strong>
                            {i ? rows.length - stats.wins : stats.wins}
                          </strong>
                          <span>
                            {number(i ? 100 - stats.rate : stats.rate)}%
                          </span>
                        </div>
                      ))}
                    </section>
                  </div>
                </>
              )}
              {page===0 && <ExampleEvidence key={String(ema)+period+threshold+cost} trades={rows}/>}
              {(page === 0 || page === 3) && (
                <section className="journal">
                  <div className="between">
                    <h2>{page === 0 ? "Recent trades" : "Trade history"}</h2>
                    {page === 0 ? (
                      <button className="textbtn" onClick={() => navigate(3)}>
                        View all trades
                      </button>
                    ) : (
                      <label className="search">
                        <Search size={16} />
                        <input
                          aria-label="Find trades"
                          placeholder="Find trades"
                          value={query}
                          onChange={(e) => {
                            setQuery(e.target.value);
                            setOffset(0);
                          }}
                        />
                      </label>
                    )}
                  </div>
                  <div className="scroll" tabIndex={0} role="region" aria-label="Results table, scroll horizontally for more columns">
                    <table>
                      <thead>
                        <tr>
                          {[
                            "Trade",
                            "Entry date",
                            "Exit date",
                            "Entry price",
                            "Exit price",
                            "Net P&L",
                            "Return (R)",
                            "",
                          ].map((h) => (
                            <th key={h}>{h}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {matches
                          .slice(offset, offset + limit)
                          .map(({ t, id }) => (
                            <tr
                              key={id}
                              onClick={() => {
                                setDetail(t);
                                setModal("Trade #" + id);
                              }}
                            >
                              <td>
                                <button className="textbtn">#{id}</button>
                              </td>
                              <td>{date(t[1])}</td>
                              <td>{date(t[2])}</td>
                              <td>{number(t[3])}</td>
                              <td>{number(t[4])}</td>
                              <td
                                className={t[7] > 0 ? "positive" : "negative"}
                              >
                                {signed(t[7])}
                              </td>
                              <td>{signed(t[8])}R</td>
                              <td>
                                <ChevronRight size={16} />
                              </td>
                            </tr>
                          ))}
                      </tbody>
                    </table>
                  </div>
                  {!matches.length && <p>No matching trades.</p>}
                  {page === 3 && (
                    <div className="pager">
                      {matches.length} trades
                      <button
                        className="btn"
                        disabled={!offset}
                        onClick={() => setOffset(offset - limit)}
                      >
                        <ChevronLeft size={16} />
                        Previous
                      </button>
                      <button
                        className="btn"
                        disabled={offset + limit >= matches.length}
                        onClick={() => setOffset(offset + limit)}
                      >
                        Next
                        <ChevronRight size={16} />
                      </button>
                    </div>
                  )}
                </section>
              )}
              {page === 1 && (
                <div className="library">
                  {starters.map((item, i) => (
                    <section key={item.id}>
                      <div className="code">
                        {item.id} · {item.market} · {item.timeframe}
                      </div>
                      <h2>{item.name}</h2>
                      <p>{item.rules[0]}</p>
                      <details>
                        <summary>Exit and risk rules</summary>
                        {item.rules.slice(1).map((rule) => (
                          <p key={rule}>{rule}</p>
                        ))}
                      </details>
                      <button
                        className="btn primary"
                        style={{ marginTop: 16 }}
                        onClick={() => {
                          clone(undefined);
                          setStarter({ i, id: starter.id + 1 });
                          navigate(5);
                        }}
                      >
                        Use in builder
                      </button>
                    </section>
                  ))}
                </div>
              )}
              {page === 2 && (
                <Market
                  key={account.user?.id || "guest"}
                  db={account.db}
                  uid={account.user?.id}
                  login={() => navigate(4)}
                />
              )}
              <footer>Historical simulations · No live execution</footer>
            </>
          )}
        </div>
        <nav className="policyLinks" aria-label="Customer information">
          <a href="/policies.html#plans">Plans and early pricing</a>
          <a href="/policies.html#terms">Terms</a>
          <a href="/policies.html#privacy">Privacy</a>
          <a href="/policies.html#refunds">Refunds</a>
        </nav>
      </main>
      <dialog ref={dialog} onClose={() => setModal("")}>
        <div className="between">
          <h2>{modal}</h2>
          <button aria-label="Close" onClick={() => setModal("")}>
            <X size={20} />
          </button>
        </div>
        {modal === "Guide" ? (
          <>
            <p>
              Start in the Strategy library or write your own rules. Review them
              for free, then approve and run. Each newly saved test uses one of
              your two free backtests.
            </p>
            <p>
              The example backtests are public simulations from VectorAlgoAI.
              Returns use recorded net profit and loss on 25,000 simulated
              units. VA-003 holdout starts after trade 100 with the existing
              balance. VA-001 shows only the later sample, rebased to 25,000
              units. Closed-trade drawdown excludes open losses.
            </p>
            <p>
              Use Indicator Lab for practice. In Strategy builder, review your
              rules before running a test. My dashboard shows your latest saved
              tests.
            </p>
            <button className="btn primary" onClick={() => navigate(5)}>
              Open strategy builder <ChevronRight size={15} />
            </button>
          </>
        ) : (
          detail && (
            <>
              <p>{names[Number(ema)]} · NAS100 · Long · New York time</p>
              {[
                ["Signal", date(detail[0], ema)],
                ["Entry", date(detail[1], ema)],
                ["Exit", date(detail[2], ema)],
                ["Stop price", number(detail[5])],
                ["Entry price", number(detail[3])],
                ["Exit price", number(detail[4])],
                ["Exit rule", reasons[detail[9]] || detail[9]],
                ["Net P&L", signed(detail[7]) + " units"],
              ].map(([l, v]) => (
                <div className="line" key={l}>
                  <span>{l}</span>
                  <b>{v}</b>
                </div>
              ))}
            </>
          )
        )}
      </dialog>
    </div>
  );
}

