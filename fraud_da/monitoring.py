import pandas as pd

from .stats import p_limits


def daily_monitoring(df: pd.DataFrame):
    g = (
        df.groupby("rel_day")
        .agg(n=("isFraud", "size"), frauds=("isFraud", "sum"), fraud_amount=("fraud_amount", "sum"))
        .reset_index()
    )
    g["rate"] = g.frauds / g.n
    g["rolling7"] = g.rate.rolling(7, min_periods=1).mean()
    b = g.head(30)
    p = b.frauds.sum() / b.n.sum() if len(b) else 0
    lim = g.apply(lambda r: p_limits(p, int(r.n)), axis=1)
    g["lower"] = [v[0] for v in lim]
    g["upper"] = [v[1] for v in lim]
    return g, g[(g.rate < g.lower) | (g.rate > g.upper)]
