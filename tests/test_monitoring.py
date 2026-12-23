import numpy as np
import pandas as pd
import pytest

from fraud_da.monitoring import BASELINE_DAYS, daily_monitoring
from fraud_da.transform import transform
from run_analysis import align_daily


def test_monitoring(sample):
    x = transform(sample)
    x["fraud_amount"] = x.TransactionAmt.where(x.isFraud == 1, 0)
    daily, _bad = daily_monitoring(x)
    assert {"lower", "upper", "baseline_rate", "rolling7"} <= set(daily.columns)
    assert (daily.lower <= daily.upper).all()
    assert (daily.rate.between(daily.lower, daily.upper) | daily.rel_day.isin(_bad.rel_day)).all()


def test_rolling_baseline_has_no_same_day_leakage_and_exact_flags():
    rows = []
    # 40 consecutive days, 100 transactions each; day 30 spikes to 100% fraud
    for day in range(40):
        frauds = 10 if day < 30 else (100 if day == 30 else 5)
        for i in range(100):
            rows.append(
                {
                    "rel_day": day,
                    "isFraud": 1 if i < frauds else 0,
                    "fraud_amount": 10.0 if i < frauds else 0.0,
                }
            )
    df = pd.DataFrame(rows)
    daily, _ = daily_monitoring(df)

    # First 30 days cannot have a full 30-day prior rolling baseline
    assert daily.loc[daily.rel_day < BASELINE_DAYS, "rolling_baseline_rate"].isna().all()
    # Day 30 rolling baseline uses ONLY days 0..29 (all 10/100 = 0.10), zero leakage from day 30's 1.0
    day30 = daily.loc[daily.rel_day == 30].iloc[0]
    assert day30.rolling_baseline_rate == pytest.approx(0.10)
    assert bool(day30.rolling_anomaly) is True
    assert bool(day30.classic_anomaly) is True

    # Mutate day 30 labels and confirm day 30's rolling_baseline_rate does NOT change
    df_mut = df.copy()
    df_mut.loc[df_mut.rel_day == 30, "isFraud"] = 0
    df_mut.loc[df_mut.rel_day == 30, "fraud_amount"] = 0.0
    daily_mut, _ = daily_monitoring(df_mut)
    day30_mut = daily_mut.loc[daily_mut.rel_day == 30].iloc[0]
    assert day30_mut.rolling_baseline_rate == pytest.approx(0.10)
    # Day 31 reflects the change in day 30 (29*10 + 0) / 3000 vs (29*10 + 100) / 3000
    assert daily.loc[daily.rel_day == 31, "rolling_baseline_rate"].iloc[0] == pytest.approx(390 / 3000)
    assert daily_mut.loc[daily_mut.rel_day == 31, "rolling_baseline_rate"].iloc[0] == pytest.approx(
        290 / 3000
    )

    # Exact flag consistency for classic_anomaly and rolling_anomaly
    expected_classic = (daily.rate < daily.classic_lower) | (daily.rate > daily.classic_upper)
    expected_rolling = (daily.rate < daily.rolling_lower) | (daily.rate > daily.rolling_upper)
    assert daily.classic_anomaly.tolist() == expected_classic.tolist()
    assert daily.rolling_anomaly.tolist() == expected_rolling.tolist()

    # Exact classic 3-sigma limits check for p=0.10, n=100
    width = 3.0 * np.sqrt(0.10 * 0.90 / 100)
    assert day30.classic_lower == pytest.approx(0.10 - width)
    assert day30.classic_upper == pytest.approx(0.10 + width)


def test_align_daily_exact_match_and_mismatch_errors():
    sql = pd.DataFrame(
        {
            "rel_day": [0, 1],
            "transactions": [10, 20],
            "frauds": [1, 4],
            "fraud_rate": [0.1, 0.2],
            "fraud_amount": [50.0, 200.0],
            "rolling_7d_rate": [0.1, 0.15],
        }
    )
    model = pd.DataFrame(
        {
            "rel_day": [0, 1],
            "n": [10, 20],
            "frauds": [1, 4],
            "fraud_amount": [50.0, 200.0],
            "rate": [0.1, 0.2],
            "rolling7": [0.1, 0.15],
            "anomaly": [False, True],
        }
    )
    aligned = align_daily(sql, model)
    assert aligned.rel_day.tolist() == [0, 1]
    assert aligned.n.tolist() == [10, 20]
    assert aligned.anomaly.tolist() == [False, True]

    with pytest.raises(ValueError, match="不一致"):
        align_daily(sql.assign(transactions=[11, 20]), model)
    with pytest.raises(ValueError, match="不一致"):
        align_daily(sql.assign(frauds=[2, 4]), model)
    with pytest.raises(ValueError, match="不一致"):
        align_daily(sql.assign(rel_day=[0, 2]), model)
