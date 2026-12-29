"""Only diagnostic. Do not feed fitted offsets back into the execution engine."""
import numpy as np
import pandas as pd
from core.nq_contracts import sessions

FIELDS=["open","high","low","close"]


def attribution(primary, reference):
    # These intervals are specific to the pinned 2025 export and legacy pack.
    # Split the early changes in the reference from the customary US roll dates.
    shared=primary.index.intersection(reference.index)
    days=sessions(shared)
    delta=primary.loc[shared,FIELDS].to_numpy()-reference.loc[shared,FIELDS].to_numpy()
    periods=[]
    for start,stop,transition in [
        ("2025-03-21","2025-06-09",False), ("2025-06-09","2025-06-16",True),
        ("2025-06-16","2025-09-01",False), ("2025-09-01","2025-09-15",True),
        ("2025-09-15","2025-12-13",False)]:
        selected=(days>=start)&(days<stop)
        if not selected.any():
            continue
        d=delta[selected]
        item=dict(start=start,until_exclusive=stop,bars=len(d),roll_window=transition)
        if not transition:
            offset=float(np.median(d[:,3]))
            error=np.max(np.abs(d-offset),axis=1)
            item.update(median_close_offset=offset,parallel=int((error==0).sum()),
                        within_one_point=int(((error>0)&(error<=1)).sum()),
                        above_one_point=int((error>1).sum()),
                        largest_residual_points=float(error.max()))
            if "volume" in primary and "volume" in reference:
                dates=shared[selected]
                volume=primary.loc[dates,"volume"]-reference.loc[dates,"volume"]
                cancelled=(volume!=0)&((volume==-volume.shift(1,freq="h").reindex(dates))|
                                      (volume==-volume.shift(-1,freq="h").reindex(dates)))
                item["residual_with_volume_difference"]=int(((error>0)&volume.ne(0)).sum())
                item["adjacent_volume_cancellation"]=int(((error>0)&cancelled).sum())
        periods.append(item)
    return dict(periods=periods,parallel=sum(p.get("parallel",0) for p in periods),
                roll_window=sum(p["bars"] for p in periods if p["roll_window"]),
                other=sum(p["bars"]-p["parallel"] for p in periods if not p["roll_window"]))
