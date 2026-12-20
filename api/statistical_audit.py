"""Observational diagnostics on the original strategy only, after repair selection."""
import numpy as np
import pandas as pd

VERSION = "risk-models-1"


def outcomes(trades):
    if trades is None or not len(trades):
        return np.empty(0)
    risk = trades.risk_amount.to_numpy(float)
    net = trades.pnl.to_numpy(float)
    if not np.isfinite(risk).all() or (risk <= 0).any() or not np.isfinite(net).all():
        raise ValueError("Missing or invalid risk or net P&L")
    return net / risk


def summarize(r):
    n = len(r)
    result = dict(n=n)
    if not n:
        return result
    result.update(mean=float(r.mean()), without_best=float((r.sum()-r.max())/(n-1)) if n>1 else None)
    if n < 30:
        return result
    # Circular moving blocks. Preserve adjacent outcomes, including partial last blocks.
    k = max(3, round(n ** (1/3)))
    rng = np.random.default_rng(6321)
    means = []
    offsets = np.arange(k)
    for _ in range(40):
        starts = rng.integers(n, size=(50, (n+k-1)//k, 1))
        sample = r[((starts+offsets)%n).reshape(50,-1)[:,:n]]
        means.extend(sample.mean(axis=1))
    low, high = np.quantile(means, [.025,.975])
    result.update(low=float(low), high=float(high), block=k, draws=len(means))
    return result


def design(prices, trades):
    # Entry decisions must be observable at the signal close, before the next open.
    close = prices.close.astype(float)
    change = close.pct_change(fill_method=None)
    features = pd.concat([change, close.pct_change(5,fill_method=None),
                          close.pct_change(20,fill_method=None), change.rolling(20).std(),
                          (prices.high-prices.low)/close], axis=1)
    when = pd.DatetimeIndex(trades.signal_time)
    entered = pd.DatetimeIndex(trades.entry_time)
    if not when.is_monotonic_increasing or (when >= entered).any() or not when.isin(prices.index).all():
        raise ValueError("Cannot verify signal timing")
    side = trades.direction.map({"long":1., "short":-1.}).to_numpy()
    x = features.loc[when].to_numpy(copy=True)
    x[:,:3] *= side[:,None]
    return np.column_stack((x,side))


def predict(train, y, test):
    """Fixed penalty, training-only scaling. No search over features or thresholds."""
    mu, sd = train.mean(0), train.std(0)
    def scale(a):
        return np.c_[np.ones(len(a)), np.clip((a-mu)/np.where(sd>1e-10,sd,1.),-5,5)]
    a, b = scale(train), scale(test)
    penalty = np.eye(a.shape[1])*10
    penalty[0,0] = 0
    ridge = np.linalg.solve(a.T@a+penalty,a.T@y)
    win = (y>0).astype(float)
    beta = np.zeros(a.shape[1])
    def sigmoid(z):
        return 1/(1+np.exp(-np.clip(z,-32,32)))
    for _ in range(20):
        p = sigmoid(a@beta)
        h = a.T@((p*(1-p))[:,None]*a)+penalty
        step = np.linalg.solve(h,a.T@(p-win)+penalty@beta)
        beta -= step
        if np.max(np.abs(step))<1e-8:
            break
    else:
        raise ValueError("Logistic fit did not converge")
    return sigmoid(b@beta), b@ridge


def audit(prices, validation):
    dev, hold = (validation[k]["trades"] for k in ("development","holdout"))
    y,z = outcomes(dev), outcomes(hold)
    result = dict(version=VERSION, development=summarize(y), holdout=summarize(z))
    if len(y)<100 or len(z)<30:
        return dict(result, reason="Models require 100 development trades and 30 holdout trades.")
    try:
        split = validation["development"]["period"][2]
        if (dev.exit_time.max() >= prices.index[split] or hold.signal_time.min() < prices.index[split]):
            raise ValueError("Crossing split")
        x,t = design(prices.iloc[:split],dev), design(prices,hold)
        usable = np.isfinite(x).all(axis=1)
        later = np.isfinite(t).all(axis=1)
        x,y,t,z = x[usable],y[usable],t[later],z[later]
        if len(y)<100 or len(z)<30 or min(sum(y>0),sum(y<=0))<15:
            return dict(result,reason="After indicator warm-up, need 100 training and 30 later trades with at least 15 wins and 15 non-wins in training.")
        p,r = predict(x,y,t)
        def mse(actual, estimate):
            return float(np.mean((actual-estimate)**2))
        result["models"] = dict(train=len(y),test=len(z),
            brier=mse(z>0,p),base_brier=mse(z>0,float(np.mean(y>0))),
            rmse=mse(z,r)**.5,base_rmse=mse(z,y.mean())**.5)
    except (ValueError, KeyError, AttributeError, TypeError, np.linalg.LinAlgError):
        result["reason"]="Model check unavailable. Signal timing, inputs or fit could not be verified."
    return result
