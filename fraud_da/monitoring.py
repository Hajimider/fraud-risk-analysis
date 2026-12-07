import pandas as pd

from .stats import p_limits


def daily_monitoring(df: pd.DataFrame):
    daily = (
        df.groupby("rel_day")
        .agg(n=("isFraud", "size"), frauds=("isFraud", "sum"), fraud_amount=("fraud_amount", "sum"))
        .reset_index()
        .sort_values("rel_day")
    )
    daily["rate"] = daily.frauds / daily.n
    daily["rolling7"] = daily.rate.rolling(7, min_periods=1).mean()
    baseline = daily.head(30)
    baseline_rate = baseline.frauds.sum() / baseline.n.sum() if len(baseline) else 0.0
    daily[["lower", "upper"]] = daily.apply(
        lambda row: pd.Series(p_limits(baseline_rate, int(row.n))), axis=1
    )
    daily["baseline_rate"] = baseline_rate
    anomalies = daily[(daily.rate < daily.lower) | (daily.rate > daily.upper)]
    return daily, anomalies
