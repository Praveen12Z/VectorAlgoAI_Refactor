import pandas as pd
import pytest
import yaml
from core.market_catalog import GROUPS, SYMBOLS, normalize_market
from core.data_loader import get_symbol
from core.ai_strategy_builder import build_strategy_from_text
from core.strategy_catalog import CATALOG
from core.schema_to_yaml_compiler import compile_schema_to_yaml
from components.market_tools import lab_page, market_payload


def test_catalog_and_custom_tickers():
    for group in GROUPS.values():
        for symbol, ticker in group.items():
            assert get_symbol(normalize_market(symbol)) == ticker
    assert len(SYMBOLS) > 250
    assert get_symbol("MNQ") == "MNQ=F"
    assert get_symbol("NAS100") == "^NDX"
    assert get_symbol(normalize_market(" bbva.mc ")) == "BBVA.MC"
    for invalid in ("", "../file", "AAPL MSFT", "<script>"):
        with pytest.raises(ValueError):
            normalize_market(invalid)


def test_market_passes_through_to_strategy():
    schema = build_strategy_from_text(CATALOG[0]["prompt"].replace("NAS100", "MNQ"))
    schema.update(market="MNQ",timeframe="1h")
    strategy = yaml.safe_load(compile_schema_to_yaml(schema, market="MNQ", timeframe="1h"))
    assert strategy["market"] == "MNQ"


def test_input_order_and_unavailable_volume():
    df = pd.DataFrame(dict(open=1, close=2, high=3, low=0.5, volume=0),
                      index=pd.date_range("2020-01-01",periods=12))
    payload = market_payload(df, "NAS100", "1d")
    assert payload["rows"][0][1:] == [2,1,3,0.5,None]
    assert "__MARKET_DATA__" not in lab_page(payload)
    assert "</script><bad>" not in lab_page({"label":"</script><bad>"})
