"""USD research profiles. Prices and spread inputs remain in native quote units."""
import numpy as np
from core.market_catalog import GROUPS, SYMBOLS
from core.strategy_contract import machine_fingerprint, rules_fingerprint

# CME contract specifications. Cash proxies such as NAS100 remain abstract units.
FUTURES = {"MNQ": (.25, 2), "NQ": (.25, 20), "ES": (.25, 50),
           "MES": (.25, 5), "CL": (.01, 1000), "MCL": (.01, 100)}
SESSIONS = {"London": ("Europe/London", 480, 1020),
            "New York": ("America/New_York", 570, 960),
            "Tokyo": ("Asia/Tokyo", 540, 1080)}


class MissingInputs(ValueError):
    pass


def profile(market):
    if market in FUTURES:
        tick, value = FUTURES[market]
        return dict(model="contracts", quote="USD", tick=tick, multiplier=value)
    if market in GROUPS["Forex"]:
        q = market[3:]
        pair = None if q=="USD" or market.startswith("USD") else (
            q+"USD" if q+"USD" in SYMBOLS else "USD"+q)
        if pair and pair not in SYMBOLS:
            raise MissingInputs("USD conversion is unavailable for this currency.")
        return dict(model="fx", quote=q, multiplier=1, pair=pair,
                    inverse=market.startswith("USD"))
    return dict(model="proxy", multiplier=1, quote="research units")


def configure(d, idea):
    if idea.session != "Any" and idea.timeframe == "1d":
        raise MissingInputs("Choose intraday bars for a session filter.")
    p = profile(idea.market)
    d["execution_v2"] = dict(**p, cooldown=idea.cooldown, session=idea.session,
                             zones=idea.zones, gap_policy="conservative")
    c = d["strategy_contract"]
    c["machine_fingerprint"] = machine_fingerprint(d)
    terms = f"{idea.cooldown} bars blocked after SL · entry opens in {idea.session} session · conservative target fills, gap stops at open."
    if p["model"]=="contracts":
        terms += f" Whole contracts at USD {p['multiplier']}/point, tick {p['tick']}. Skip if one exceeds risk. No margin check."
    elif p["model"]=="fx":
        terms += f" USD account, base units. Quote {p['quote']}. Conversion uses " + (
            p['pair']+" prior close." if p["pair"] else "pair prices." if p["inverse"] else "USD directly.")
    else:
        terms += " Fractional research units with one unit per point."
    c["rules"].append(dict(rule_id="EXEC-V2",domain="execution",component="execution_v2",
        statement=terms,parameters=d["execution_v2"].copy(),status="executable",
        material=True,executor="execution_v2",reason="Explicit execution assumptions"))
    c["coverage"]["total_rules"]+=1
    c["coverage"]["executable"]+=1
    c["rules_fingerprint"]=rules_fingerprint(c["rules"])
    return d


def prepare(df,cfg,years,loader,*,frozen=False):
    p=cfg.raw["execution_v2"]
    if p["session"]!="Any" and df.index.tz is None:
        raise MissingInputs("Session filtering requires timestamps with a known timezone.")
    spec=cfg.raw.get("flex_v1",{})
    volume_used=any(isinstance(t,str) and (t=="volume" or t.startswith("volsma"))
                    for side in ("long","short","exit_long","exit_short")
                    for group in spec.get(side,[]) for a,_,b in group for t in (a,b))
    if volume_used and ("volume" not in df or not np.isfinite(df.volume).all() or (df.volume<=0).any()):
        raise MissingInputs("This history has missing or zero volume. Remove the volume condition or change the feed.")
    if frozen:
        if p.get("pair") and "quote_usd" not in df:
            raise MissingInputs("Missing original conversion prices.")
        return df
    if p.get("pair"):
        try:
            # Match the same timestamp and only use a completed prior bar.
            other=loader(p["pair"],cfg.timeframe,years)
            close=other.close.reindex(df.index)
            if not np.isfinite(close).all() or (close<=0).any():
                raise ValueError()
            df=df.copy()
            df["quote_usd"] = close if p["pair"].endswith("USD") else 1/close
        except Exception as exc:
            raise MissingInputs("Matching FX conversion bars unavailable. Try another timeframe.") from exc
    return df


def allowed(index, session):
    if session=="Any":
        return np.ones(len(index), dtype=bool)
    tz,start,end=SESSIONS[session]
    local=index.tz_convert(tz)
    minute=local.hour*60+local.minute
    return (minute>=start)&(minute<end)&(local.dayofweek<5)
