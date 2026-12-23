import numpy as np
import pandas as pd
import pytest

from fraud_da.breakdown import DIMENSIONS, dimension_associations, product_stratified_check
from fraud_da.config import COLUMNS
from fraud_da.demo import demo_transactions
from fraud_da.load import validate_transactions
from fraud_da.stats import bh_fdr, p_prime_sigma, wilson_interval
from fraud_da.transform import transform


def test_p_prime_sigma_exact_mr_bar():
    # Consecutive days 0, 1, 2 plus a gap jumping to day 4 (diff day 4-2=2 must be skipped)
    rate = 0.2
    daily_n = np.array([100, 100, 100, 100])
    daily_rate = np.array([0.1, 0.3, 0.1, 0.5])
    day = np.array([0, 1, 2, 4])

    sigma_day = np.sqrt(rate * (1 - rate) / 100)
    z = (daily_rate - rate) / sigma_day
    # Only consecutive pairs (0->1) and (1->2) count
    mr_bar = np.mean([abs(z[1] - z[0]), abs(z[2] - z[1])])
    expected = max(1.0, mr_bar / 1.128)
    assert p_prime_sigma(rate, daily_rate, daily_n, day) == pytest.approx(expected)

    # Low dispersion floors at 1.0
    assert p_prime_sigma(0.2, [0.2, 0.2, 0.2], [100, 100, 100], [0, 1, 2]) == 1.0
    # Degenerate baseline rates return 1.0
    assert p_prime_sigma(0.0, [0.0, 0.0], [100, 100], [0, 1]) == 1.0
    assert p_prime_sigma(1.0, [1.0, 1.0], [100, 100], [0, 1]) == 1.0
    # No consecutive days returns 1.0
    assert p_prime_sigma(0.2, [0.1, 0.9], [100, 100], [0, 2]) == 1.0


def test_wilson_interval_exact_and_boundaries():
    z = 1.959963984540054
    lo, hi = wilson_interval([0, 10, 5, 0], [10, 10, 20, 0])

    # 0 / n boundary
    assert lo[0] == pytest.approx(0.0)
    assert hi[0] == pytest.approx(z**2 / (10 + z**2))
    # n / n boundary
    assert hi[1] == pytest.approx(1.0)
    assert lo[1] == pytest.approx(10 / (10 + z**2))
    # Interior 5 / 20
    n, p = 20.0, 0.25
    denom = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / denom
    margin = z * np.sqrt((p * (1 - p) + z**2 / (4 * n)) / n) / denom
    assert lo[2] == pytest.approx(center - margin)
    assert hi[2] == pytest.approx(center + margin)
    # n == 0 produces NaN
    assert np.isnan(lo[3]) and np.isnan(hi[3])


def test_bh_fdr_exact_empty_and_nan():
    raw = np.array([0.01, 0.04, 0.03, 0.20])
    # Sorted: 0.01 (r=1)->0.04, 0.03 (r=2)->0.06, 0.04 (r=3)->0.05333..., 0.20 (r=4)->0.20
    # Reverse cummin enforces monotonicity: 0.04, 0.05333..., 0.05333..., 0.20
    expected = np.array([0.04, 0.04 * 4 / 3, 0.04 * 4 / 3, 0.20])
    np.testing.assert_allclose(bh_fdr(raw), expected)

    # Empty array
    assert bh_fdr([]).size == 0

    # NaN and inf are excluded from denominator m and preserved as NaN
    with_nan = bh_fdr([np.nan, 0.02, np.inf, 0.50])
    assert np.isnan(with_nan[0]) and np.isnan(with_nan[2])
    assert with_nan[1] == pytest.approx(0.04)  # m=2, rank=1
    assert with_nan[3] == pytest.approx(0.50)  # m=2, rank=2

    # Reverse cummin across [0.9, 0.95] yields [0.95, 0.95]; values > 1.0 are capped at 1.0
    np.testing.assert_allclose(bh_fdr([0.9, 0.95]), [0.95, 0.95])
    assert bh_fdr([0.9, 1.2]).tolist() == [1.0, 1.0]


def test_dimension_associations_and_product_stratified_check(sample):
    x = transform(sample)
    x["fraud_amount"] = x.TransactionAmt.where(x.isFraud.eq(1), 0)
    assoc = dimension_associations(x)

    assert set(assoc["dimension"]) == set(DIMENSIONS)
    assert assoc["cramers_v"].dropna().is_monotonic_decreasing
    # Independent check of BH FDR column
    np.testing.assert_allclose(assoc["p_adj_fdr"], bh_fdr(assoc["p_value"]), equal_nan=True)

    # Exact Cramér's V check on ProductCD (binary target -> sqrt(chi2 / n))
    from scipy.stats import chi2_contingency

    ct = pd.crosstab(x["ProductCD"], x["isFraud"])
    chi2, pval, _, _ = chi2_contingency(ct, correction=False)
    prod_row = assoc.loc[assoc["dimension"] == "ProductCD"].iloc[0]
    assert prod_row["cramers_v"] == pytest.approx(np.sqrt(chi2 / len(x)))
    assert prod_row["p_value"] == pytest.approx(pval)

    # Product stratified check
    strat = product_stratified_check(x)
    assert set(strat["product_stratum"]) == {"总体", "W", "非 W"}
    n_total = strat.loc[(strat.product_stratum == "总体") & (strat.dimension == "addr_missing"), "n"].sum()
    n_w = strat.loc[(strat.product_stratum == "W") & (strat.dimension == "addr_missing"), "n"].sum()
    n_non_w = strat.loc[(strat.product_stratum == "非 W") & (strat.dimension == "addr_missing"), "n"].sum()
    assert n_total == len(x)
    assert n_w + n_non_w == len(x)
    assert strat.loc[strat.product_stratum == "W", "stratum_rate"].iloc[0] == pytest.approx(
        x.loc[x.ProductCD.eq("W"), "isFraud"].mean()
    )
    assert (strat["n"] / strat["n_stratum"]).to_numpy() == pytest.approx(
        strat["segment_share"].to_numpy()
    )


def test_validate_transactions_and_demo_transactions():
    demo_a = demo_transactions()
    demo_b = demo_transactions()
    assert demo_a.equals(demo_b)
    assert list(demo_a.columns) == COLUMNS
    assert set(demo_a["ProductCD"].unique()) == {"W", "C", "R", "H", "S"}
    assert (demo_a["TransactionDT"] // 86400).nunique() == 182

    report = validate_transactions(demo_a)
    assert report["schema_valid"] is True
    assert report["rows"] == len(demo_a)
    assert report["unique_transaction_ids"] is True

    # Missing required column
    with pytest.raises(ValueError, match="缺少必填列"):
        validate_transactions(demo_a.drop(columns=["ProductCD"]))
    # Empty frame
    with pytest.raises(ValueError, match="为空"):
        validate_transactions(demo_a.iloc[:0])
    # Duplicate TransactionID
    dup = demo_a.iloc[:5].copy()
    dup.loc[dup.index[1], "TransactionID"] = dup.loc[dup.index[0], "TransactionID"]
    with pytest.raises(ValueError, match="TransactionID"):
        validate_transactions(dup)
    # Invalid isFraud
    bad_flag = demo_a.iloc[:5].copy()
    bad_flag.loc[bad_flag.index[0], "isFraud"] = 2
    with pytest.raises(ValueError, match="isFraud"):
        validate_transactions(bad_flag)
    # Negative TransactionDT
    bad_dt = demo_a.iloc[:5].copy()
    bad_dt.loc[bad_dt.index[0], "TransactionDT"] = -1
    with pytest.raises(ValueError, match="TransactionDT"):
        validate_transactions(bad_dt)
    # Negative TransactionAmt
    bad_amt = demo_a.iloc[:5].copy()
    bad_amt.loc[bad_amt.index[0], "TransactionAmt"] = -0.5
    with pytest.raises(ValueError, match="TransactionAmt"):
        validate_transactions(bad_amt)
    # Nullable TransactionAmt is accepted and counted
    null_amt = demo_a.iloc[:5].copy()
    null_amt.loc[null_amt.index[0], "TransactionAmt"] = np.nan
    assert validate_transactions(null_amt)["missing_amount_rows"] == 1
