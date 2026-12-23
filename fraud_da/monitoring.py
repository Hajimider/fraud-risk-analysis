import pandas as pd

from .stats import p_limits, p_prime_sigma

BASELINE_DAYS = 30


def daily_monitoring(df: pd.DataFrame):
    daily = (
        df.groupby("rel_day")
        .agg(n=("isFraud", "size"), frauds=("isFraud", "sum"), fraud_amount=("fraud_amount", "sum"))
        .reset_index()
        .sort_values("rel_day")
    )
    daily["rate"] = daily.frauds / daily.n
    daily["rolling7"] = daily.rate.rolling(7, min_periods=1).mean()
    daily["in_baseline"] = daily.rel_day.lt(daily.rel_day.min() + BASELINE_DAYS)
    baseline = daily.loc[daily.in_baseline]
    baseline_rate = float(baseline.frauds.sum() / baseline.n.sum())
    sigma_z = p_prime_sigma(baseline_rate, baseline.rate, baseline.n, baseline.rel_day)
    daily["baseline_rate"] = baseline_rate
    daily["sigma_z"] = sigma_z
    daily["lower"], daily["upper"] = p_limits(baseline_rate, daily.n, sigma_z)
    daily["classic_lower"], daily["classic_upper"] = p_limits(baseline_rate, daily.n)

    # Shift before rolling: the day being evaluated never contributes to its own baseline.
    calendar = daily.set_index("rel_day")[["n", "frauds"]].reindex(
        range(int(daily.rel_day.min()), int(daily.rel_day.max()) + 1), fill_value=0
    )
    past = calendar.shift().rolling(BASELINE_DAYS, min_periods=BASELINE_DAYS).sum()
    daily["rolling_baseline_rate"] = daily.rel_day.map(past.frauds / past.n.where(past.n > 0))

    # Estimate over-dispersion independently for each day from its preceding 30 days.
    # The shift above prevents the day under evaluation from entering either estimate.
    rolling_sigma = {}
    for day in daily.rel_day.astype(int):
        window = calendar.loc[max(calendar.index.min(), day - BASELINE_DAYS): day - 1]
        valid = window.loc[window.n.gt(0)]
        if len(valid) >= 2 and (valid.index.to_series().diff().eq(1).any()):
            window_rate = float(valid.frauds.sum() / valid.n.sum())
            estimate = p_prime_sigma(window_rate, valid.frauds / valid.n, valid.n, valid.index)
            rolling_sigma[day] = max(1.0, float(estimate)) if pd.notna(estimate) else sigma_z
        else:
            rolling_sigma[day] = sigma_z
    daily["rolling_sigma_z"] = daily.rel_day.map(rolling_sigma).fillna(sigma_z).clip(lower=1.0)
    daily["rolling_lower"], daily["rolling_upper"] = p_limits(
        daily.rolling_baseline_rate, daily.n, daily.rolling_sigma_z
    )
    for name, lower, upper in (
        ("anomaly", "lower", "upper"),
        ("classic_anomaly", "classic_lower", "classic_upper"),
        ("rolling_anomaly", "rolling_lower", "rolling_upper"),
    ):
        daily[name] = daily.rate.lt(daily[lower]) | daily.rate.gt(daily[upper])
    return daily, daily.loc[daily.anomaly]
