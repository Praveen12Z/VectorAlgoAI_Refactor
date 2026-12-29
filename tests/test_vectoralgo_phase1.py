"""VectorAlgoAI phase 1 regression checks against c50cda43d871.

Run from the API repository root with python -m pytest -q test_vectoralgo_phase1.py.
The two ledger cases use the app's pinned EURUSD hourly public archive.
These assertions expose failures in the original build. They do not patch the app.
"""
from types import SimpleNamespace
import numpy as np
import pandas as pd
import pytest
from fastapi import HTTPException
from api.main import Idea, compile_idea
from api.intraday import load_snapshot
from api.robustness import portfolio
from core.backtester_adapter import ExecutionCostModel, run_backtest_v2

PROMPT = ("Trade NAS100 long on 1h when EMA20 is above EMA50. "
          "Enter when price closes back above EMA20 and RSI14 above 50. "
          "Use ATR14 with a 1.5 ATR stop, target 2R, risk 0.5%, account 25000.")


def compile_text(text):
    return compile_idea(Idea(name='Verification', market='NAS100', timeframe='1h',
                            years=1, holdout=30, spread=1, slippage=.5,
                            commission=0, text=text))


@pytest.mark.parametrize('i', range(10))
def test_supported_variants(i):
    stop, reward = 1+i/10, 2+i/10
    prompt = (PROMPT.replace('above 50', f'above {45+i}')
              .replace('1.5 ATR',f'{stop} ATR').replace('2R',f'{reward}R'))
    d = compile_text(prompt)
    assert d['entry']['long'][-1]['right'] == 45+i
    assert [v['multiple'] for v in d['exit']['long']] == pytest.approx([stop,stop*reward])


@pytest.mark.parametrize('risk', ['0.5%', '.5%', '0,5%'])
def test_percentage_or_reject(risk):
    try:
        d = compile_text(PROMPT.replace('0.5%',risk))
    except HTTPException as error:
        assert risk != '0.5%' and error.status_code == 422
        return
    assert d['risk']['risk_per_trade_pct'] == pytest.approx(.5)


@pytest.mark.parametrize('old,new', [
    ('long','short'), ('long','sell short'), ('long','go short'),
    ('long','short only'), ('above EMA50','below EMA50'),
    ('back above','back below'), ('NAS100','EURUSD'), ('1h','15m'),
    ('2R','2R and trail at 1R'), ('25000.','25000. Only on Mondays.'),
    ('25000.','25000. Avoid FOMC.'), ('25000.','25000. Only before 10:30 UTC.'),
    ('25000.','25000. Exit after 5 bars.')])
def test_changed_instruction_cannot_silently_run_original(old,new):
    baseline = compile_text(PROMPT)
    try:
        variant = compile_text(PROMPT.replace(old,new))
    except HTTPException as error:
        assert error.status_code == 422
        return
    keys = ('entry','exit','risk','execution_v2','indicators','market','timeframe','flex_v1')
    assert any(variant.get(k) != baseline.get(k) for k in keys), new


def test_portfolio_minimum_after_partial_date():
    leg = pd.Series(np.zeros(30))
    try:
        result = portfolio([leg,leg.copy()], [.5,.5])
    except ValueError as exc:
        assert '30' in str(exc)
        return
    assert result['days'] >= 30


@pytest.mark.parametrize('side,sign', [('long',1),('short',-1)])
def test_two_year_ledger(side, sign):
    f = load_snapshot('EURUSD','1h',2).copy()
    f['dist'] = .0015
    f['ma'] = f.close.rolling(20).mean()
    cfg = SimpleNamespace(raw=dict(
        entry={side:[dict(left='close',op='>' if sign==1 else '<',right='ma')]},
        exit={side:[dict(type='atr_sl',atr_col='dist',multiple=1),
                    dict(type='fill_rr_tp',multiple=2)]},
        risk=dict(capital=25000,risk_per_trade_pct=.5),
        execution_v2=dict(model='fx',inverse=False)))
    costs = ExecutionCostModel(.0001,.00005,.00001)
    metrics,_,_,ledger = run_backtest_v2(f,cfg,costs)
    # Independent reference uses integer units of 0.00001 USD per EUR.
    bars = f[['open','high','low','close']].to_numpy()
    ticks = np.rint(bars*100000).astype('int64')
    np.testing.assert_allclose(ticks/100000,bars,rtol=0,atol=1e-12)
    cash, expected, i = 25000., [], 20
    while i < len(ticks):
        if sign*(20*ticks[i-1,3]-ticks[i-20:i,3].sum()) <= 0:
            i += 1
            continue
        start = i
        p = ticks[i,0]
        sl, tp = p-sign*150, p+sign*300
        qty = cash*.005/.00171
        while True:
            op, high, low, close = ticks[i]
            worst,best = (low,high) if sign == 1 else (high,low)
            if sign*(op-sl) <= 0:
                out = op
            elif sign*(op-tp) >= 0:
                out = tp
            elif sign*(worst-sl) <= 0:
                out = sl
            elif sign*(best-tp) >= 0:
                out = tp
            elif i == len(ticks)-1:
                out = close
            else:
                i += 1
                continue
            break
        pnl = qty*((out-p)*sign-21)/100000
        cash += pnl
        expected.append((f.index[start],f.index[i],p/100000,out/100000,qty,qty*.00021,pnl))
        i += 1
    print(side, 'reference count',len(expected),'engine count',len(ledger))
    for j,(ref,trade) in enumerate(zip(expected,ledger.itertuples())):
        assert ref[:2] == (trade.entry_time,trade.exit_time), f'Order {j+1}'
        actual = [trade.entry_price,trade.exit_price,trade.size,trade.trading_cost,trade.pnl]
        np.testing.assert_allclose(ref[2:],actual,atol=1e-7,rtol=1e-8)
    assert len(ledger) == len(expected)
    assert metrics['total_return_pct'] == pytest.approx(100*(cash/25000-1))


@pytest.mark.parametrize('old,new,op,level,target', [
    ('above 50','at or below 30','<=',30,3),
    ('above 50','below 30','<',30,3),
    ('2R','3 ATR','>',50,3),
    ('2R','3R','>',50,4.5)])
def test_comparison_and_target(old,new,op,level,target):
    try:
        d = compile_text(PROMPT.replace(old,new))
    except HTTPException as error:
        assert error.status_code == 422 and op == '<='
        return
    rule = d['entry']['long'][-1]
    assert (rule['op'],rule['right']) == (op,level)
    assert d['exit']['long'][-1]['multiple'] == pytest.approx(target)
