from pathlib import Path

import pandas as pd
import pytest

from fraud_da.breakdown import pareto
from fraud_da.db import execute_sql, get_database_url, query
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
        "06_loss_pareto.sql": (
            ["ProductCD", "card6", "amount_band"],
            ["n", "loss", "cumulative_loss_share", "cumulative_transaction_share"],
        ),
        "07_month_mix.sql": (["block_30d", "ProductCD"], ["n", "frauds", "fraud_rate", "mix_rank"]),
    }
    for filename, (keys, measures) in specs.items():
        actual = query(x, Path("sql") / filename)
        expected = x.groupby(keys, dropna=False).agg(
            n=("isFraud", "size"), frauds=("isFraud", "sum"),
            fraud_amount=("fraud_amount", "sum"),
        ).reset_index()
        expected["fraud_rate"] = expected.frauds / expected.n
        if filename in (
            "02_daily_trend.sql",
            "03_dimension_breakdown.sql",
            "04_amount_band.sql",
            "05_email_device.sql",
        ):
            expected = expected.rename(columns={"n": "transactions"})
        elif filename == "06_loss_pareto.sql":
            expected = expected.rename(columns={"fraud_amount": "loss"})
            expected = expected.sort_values(["loss", *keys], ascending=[False, True, True, True])
            expected["cumulative_loss_share"] = expected.loss.cumsum() / x.fraud_amount.sum()
            expected["cumulative_transaction_share"] = expected.n.cumsum() / len(x)
        elif filename == "07_month_mix.sql":
            expected["mix_rank"] = expected.groupby("block_30d").n.rank(method="min", ascending=False)
        if filename != "06_loss_pareto.sql":
            expected = expected.sort_values(keys).reset_index(drop=True)
            actual = actual.sort_values(keys).reset_index(drop=True)
        else:
            expected = expected.reset_index(drop=True)
            actual = actual.reset_index(drop=True)
        assert len(actual) == len(expected), filename
        for col in keys:
            assert actual[col].fillna("<NULL>").astype(str).tolist() == (
                expected[col].fillna("<NULL>").astype(str).tolist()
            ), filename
        for col in measures:
            assert actual[col].to_numpy() == pytest.approx(expected[col].to_numpy()), f"{filename}: {col}"


def test_loss_pareto_null_tie_order_parity():
    df = pd.DataFrame(
        {
            "ProductCD": ["W", "R", "R", "R", "S", "S", "W", "W", "W"],
            "card6": ["credit", None, "charge card", None, None, "credit", None, "debit or credit", None],
            "amount_band": ["100-200", "100-200", "100-200", "50-100", "25-50", "500-1000", "<25", "100-200", ">=1000"],
            "isFraud": [1, 0, 0, 0, 0, 0, 0, 0, 0],
            "fraud_amount": [100.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        }
    )
    actual = query(df, Path("sql/06_loss_pareto.sql")).reset_index(drop=True)
    expected = pareto(df).reset_index(drop=True)

    assert len(actual) == len(expected) == 9
    for col in ["ProductCD", "card6", "amount_band"]:
        assert actual[col].fillna("<NULL>").tolist() == expected[col].fillna("<NULL>").tolist(), col
    r_rows = actual.loc[actual.ProductCD.eq("R"), "card6"].fillna("<NULL>").tolist()
    assert r_rows == ["charge card", "<NULL>", "<NULL>"]
    w_zero_rows = (
        actual.loc[actual.ProductCD.eq("W") & actual.loss.eq(0.0), "card6"]
        .fillna("<NULL>")
        .tolist()
    )
    assert w_zero_rows == ["debit or credit", "<NULL>", "<NULL>"]
    assert actual["cumulative_loss_share"].to_numpy() == pytest.approx(expected["cum_loss_share"].to_numpy())
    assert actual["cumulative_transaction_share"].to_numpy() == pytest.approx(
        expected["cum_transaction_share"].to_numpy()
    )


def test_get_database_url_requires_configuration(monkeypatch, tmp_path):
    import fraud_da.db as db_mod

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db_mod, "ROOT", tmp_path)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        get_database_url()


def test_postgres_copy_preserves_nulls_quotes_and_numeric_types():
    df = pd.DataFrame(
        {
            "TransactionID": pd.Series([1, 2, 3], dtype="int64"),
            "rel_day": pd.Series([0, pd.NA, 2], dtype="Int64"),
            "TransactionAmt": [12.5, float("nan"), 0.0],
            "ProductCD": ["W", None, 'C,"quoted"'],
            "card6": ["", None, "debit"],
        }
    )
    out = execute_sql(
        df,
        'SELECT "TransactionID", rel_day, "TransactionAmt", "ProductCD", card6 '
        'FROM transactions ORDER BY "TransactionID" ASC',
    )
    assert out["TransactionID"].tolist() == [1, 2, 3]
    assert pd.isna(out.loc[1, "rel_day"])
    assert pd.isna(out.loc[1, "TransactionAmt"])
    assert out.loc[0, "TransactionAmt"] == pytest.approx(12.5)
    assert pd.isna(out.loc[1, "ProductCD"])
    assert out.loc[2, "ProductCD"] == 'C,"quoted"'
    assert out.loc[0, "card6"] == ""
    assert pd.isna(out.loc[1, "card6"])
