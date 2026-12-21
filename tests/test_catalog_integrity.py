"""API smoke checks exercise every guest preset with synthetic OHLCV."""
import json
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest

from api.main import guest_summary


@pytest.mark.parametrize("market", ["NAS100","MNQ","EURUSD","XAUUSD","AAPL"])
@pytest.mark.parametrize("starter",range(4))
def test_guest_output_is_serializable(market,starter):
    price,scale={"NAS100":(20000,55),"MNQ":(20000,8),"EURUSD":(1.1,.002),
                 "XAUUSD":(2000,6),"AAPL":(180,.7)}[market]
    rng=np.random.default_rng(411)
    n=650
    p=price+np.cumsum(rng.normal(0,scale,n))
    f=pd.DataFrame(dict(open=p,high=p+scale,low=p-scale,
                       close=p+rng.uniform(-scale,scale,n),volume=1000),
                   index=pd.date_range("2022-01-01",periods=n,freq="D"))
    guest_summary.cache_clear()
    try:
        with patch("api.main.load_ohlcv",return_value=f):
            result=guest_summary(starter,market,1,1)
        json.dumps(result,allow_nan=False)
        assert len(result["equity"])==result["metrics"][0]["num_trades"]+1
        assert result["equity"][0]==0
    finally:
        guest_summary.cache_clear()
