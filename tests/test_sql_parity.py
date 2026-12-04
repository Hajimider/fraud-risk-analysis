from pathlib import Path

import pytest

from fraud_da.db import query
from fraud_da.transform import transform


def test_sql_pandas_parity(sample):
    x = transform(sample)
    x["fraud_amount"] = x.TransactionAmt.where(x.isFraud == 1, 0)
    kpi = query(x, Path("sql/01_kpi_overview.sql")).iloc[0]
    assert kpi.transactions == len(x)
    assert kpi.frauds == x.isFraud.sum()
    assert kpi.fraud_rate == pytest.approx(x.isFraud.mean())
    assert kpi.fraud_amount == pytest.approx(x.fraud_amount.sum())

    specs = {
        "02_daily_trend.sql": (["rel_day"], ["transactions", "frauds", "fraud_rate", "fraud_amount"]),
        "03_dimension_breakdown.sql": (["ProductCD"], ["transactions", "frauds", "fraud_rate", "fraud_amount"]),
        "04_amount_band.sql": (["amount_band"], ["transactions", "frauds", "fraud_rate"]),
        "05_email_device.sql": (["p_email_group", "DeviceType"], ["transactions", "fraud_rate"]),
        "06_loss_pareto.sql": (["ProductCD", "card6", "amount_band"], ["n", "loss", "cumulative_loss_share"]),
        "07_month_mix.sql": (["block_30d", "ProductCD"], ["n", "frauds", "fraud_rate", "mix_rank"]),
    }
    for filename, (keys, measures) in specs.items():
        actual = query(x, Path("sql") / filename)
        expected = x.groupby(keys, dropna=False).agg(
            n=("isFraud", "size"), frauds=("isFraud", "sum"),
            fraud_amount=("fraud_amount", "sum"),
        ).reset_index()
        expected["fraud_rate"] = expected.frauds / expected.n
        if filename == "02_daily_trend.sql" or filename == "03_dimension_breakdown.sql" or filename == "04_amount_band.sql" or filename == "05_email_device.sql":
            expected = expected.rename(columns={"n": "transactions"})
        elif filename == "06_loss_pareto.sql":
            expected = expected.rename(columns={"fraud_amount": "loss"})
            expected = expected.sort_values(["loss", *keys], ascending=[False, True, True, True])
            expected["cumulative_loss_share"] = expected.loss.cumsum() / x.fraud_amount.sum()
        elif filename == "07_month_mix.sql":
            expected["mix_rank"] = expected.groupby("block_30d").n.rank(method="min", ascending=False)
        expected = expected.sort_values(keys).reset_index(drop=True)
        actual = actual.sort_values(keys).reset_index(drop=True)
        assert len(actual) == len(expected), filename
        for col in keys:
            assert actual[col].astype(str).tolist() == expected[col].astype(str).tolist(), filename
        for col in measures:
            assert actual[col].to_numpy() == pytest.approx(expected[col].to_numpy()), f"{filename}: {col}"

