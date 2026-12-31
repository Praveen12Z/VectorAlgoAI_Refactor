from api.main import Idea, compile_idea
from core.strategy_contract import _rule_statement

def preview(target):
    return compile_idea(Idea(name="Preview", text="Trade long when EMA9 crosses above EMA21. Use ATR14 with a 1.5 ATR stop and "+target, market="NQ", timeframe="1h", years=1, spread=.25, slippage=.25,commission=1,holdout=30))

def test_proposed_defaults():
    result = preview("a profit target.")
    assert result["risk"]["risk_per_trade_pct"] == .5
    source = result["strategy_contract"]["source"]
    assert "twice the initial stop distance" in str(source["assumptions"])
    assert "does not block entries" in str(result["strategy_contract"])

def test_explicit_choices():
    result = preview("a 3R target. Risk 1%.")
    assert result["risk"]["risk_per_trade_pct"] == 1
    assert "twice the initial stop distance" not in str(result)
    assert "3.0R" in str(result)

def test_atr_condition():
    assert "below its 20-bar average" in _rule_statement(dict(component="atr_relative_filter",params=dict(period=14,op="<",average_period=20)))
