import pandas as pd

from .stats import laney_p_limits, p_limits


def daily_monitoring(df: pd.DataFrame):
    g = (
        df.groupby("rel_day")
        .agg(n=("isFraud", "size"), frauds=("isFraud", "sum"), fraud_amount=("fraud_amount", "sum"))
        .reset_index()
    )
    g["rate"] = g.frauds / g.n
    g["rolling7"] = g.rate.rolling(7, min_periods=1).mean()
    baseline = g.head(30)
    p = baseline.frauds.sum() / baseline.n.sum() if len(baseline) else 0.0
    lim = g.apply(lambda r: p_limits(p, int(r.n)), axis=1)
    g["lower"] = [v[0] for v in lim]
    g["upper"] = [v[1] for v in lim]
    if len(baseline) > 1 and 0 < p < 1:
        z = (baseline.rate - p) / (p * (1 - p) / baseline.n).pow(0.5)
        sigma_z = max(float(z.diff().abs().mean() / 1.128), 1.0)
    else:
        sigma_z = 1.0
    g["sigma_z"] = sigma_z
    laney = g.apply(lambda r: laney_p_limits(p, int(r.n), sigma_z), axis=1)
    g["lower_laney"] = [v[0] for v in laney]
    g["upper_laney"] = [v[1] for v in laney]
    return g, g[(g.rate < g.lower) | (g.rate > g.upper)]
