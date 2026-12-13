"""Research symbols. Futures series and indices are not execution feeds."""
import re

GROUPS = {
    "Indices": dict(NAS100="^NDX", US30="^DJI", SPX500="^GSPC", RUS2000="^RUT",
                    VIX="^VIX", NASDAQ="^IXIC", DAX40="^GDAXI", UK100="^FTSE",
                    FRA40="^FCHI", EURO50="^STOXX50E", IT40="FTSEMIB.MI",
                    JP225="^N225", HK50="^HSI", AUS200="^AXJO", NIFTY50="^NSEI",
                    SENSEX="^BSESN", TSX="^GSPTSE", IBEX35="^IBEX", SMI="^SSMI"),
    "Index futures": {s: s+"=F" for s in "NQ MNQ ES MES YM MYM RTY M2K NKD".split()},
    "Forex": {s: s+"=X" for s in (
        "EURUSD GBPUSD AUDUSD NZDUSD USDJPY USDCHF USDCAD EURGBP EURJPY EURCHF "
        "EURAUD EURCAD EURNZD GBPJPY GBPCHF GBPAUD GBPCAD GBPNZD AUDJPY AUDCHF "
        "AUDNZD AUDCAD NZDJPY NZDCHF NZDCAD CADJPY CADCHF CHFJPY USDINR "
        "USDCNH USDMXN USDZAR USDTRY USDNOK USDSEK USDSGD USDHKD USDDKK "
        "EURINR EURSEK EURNOK EURDKK EURPLN EURTRY GBPINR AUDINR"
    ).split()},
    "Commodities": dict(XAUUSD="GC=F", XAGUSD="SI=F", WTI="CL=F", BRENT="BZ=F",
                        **{s:s+"=F" for s in "GC MGC SI HG PL PA CL MCL NG RB HO ZC ZW ZS ZL ZM KC CC SB CT LE HE".split()}),
    "Rates & currencies": {s:s+"=F" for s in "ZT ZF ZN ZB UB 6E 6B 6A 6J 6C 6S".split()},
    "Crypto": {s+"USD":s+"-USD" for s in (
        "BTC ETH SOL BNB XRP ADA DOGE AVAX LINK LTC BCH DOT UNI XLM TRX NEAR "
        "ATOM AAVE SHIB SUI HBAR TON ICP ETC XMR FIL APT ARB OP"
    ).split()},
    "ETFs": {s:s for s in (
        "SPY QQQ QQQM DIA IWM VOO VTI VT EFA EEM TLT SHY IEF HYG LQD GLD SLV USO "
        "GDX XLF XLK XLE XLV XLY XLU XLP XLI XLB XLC XLRE SMH SOXX ARKK TQQQ SQQQ IBIT"
    ).split()},
    "Stocks": {s:s for s in (
        "AAPL MSFT NVDA AMZN META GOOGL GOOG TSLA AMD AVGO NFLX INTC ORCL CRM "
        "ADBE PLTR COIN HOOD ARM MU QCOM TSM ASML IBM CSCO AMAT SHOP UBER BRK-B "
        "JPM BAC GS WFC MS C V MA AXP PYPL UNH JNJ PFE LLY MRK ABBV NVO WMT COST "
        "HD PG KO PEP MCD DIS NKE SBUX XOM CVX CAT BA GE F GM BABA SAP.DE "
        "SIE.DE BMW.DE VOW3.DE MC.PA AIR.PA ENI.MI ISP.MI UCG.MI RACE.MI "
        "RELIANCE.NS TCS.NS INFY.NS HDFCBANK.NS SBIN.NS ICICIBANK.NS 7203.T 0700.HK"
    ).split()},
}
GROUPS["Forex"].update(USDJPY="JPY=X", USDCHF="CHF=X")
SYMBOLS = {k:v for group in GROUPS.values() for k,v in group.items()}
SYMBOLS["GOLD"] = "GC=F"


def normalize_market(value):
    symbol = str(value or "").strip().upper()
    if not re.fullmatch(r"\^?[A-Z0-9][A-Z0-9.-]{0,24}(?:=[FX])?", symbol) or ".." in symbol:
        raise ValueError("Enter one Yahoo ticker such as AAPL, RELIANCE.NS or ES=F.")
    return symbol


def source_note(symbol):
    ticker = SYMBOLS.get(symbol, symbol)
    if symbol in {"XAUUSD","XAGUSD","GOLD","WTI","BRENT"}:
        return f"{ticker} · Futures proxy. Spot and CFD prices can differ."
    if ticker.endswith("=F"):
        return f"{ticker} · Futures research series. Rolls and contract sizing can affect results."
    if ticker.startswith("^") or symbol in GROUPS["Indices"]:
        return f"{ticker} · Index reference. Broker quotes may differ."
    return f"Yahoo Finance · {ticker} · Historical bars subject to availability"
