import numpy as np
import pandas as pd
import pytest

from fraud_da.db import connect_pg, fetch_dataframe, load_transactions_temp_table
from fraud_da.rules import (
    MIN_RULE_N,
    daily_review,
    evaluate_queue,
    freeze_queue,
    rank_daily_hits,
    review_policy,
    rule_combinations,
    select_rules,
)


def prepared_sample(sample):
    x = sample.copy()
    x["block_30d"] = x.index // 600
    x["amount_band"] = "x"
    x["p_email_group"] = "x"
    x["email_match"] = "x"
    x["os_group"] = "x"
    x["rel_hour"] = x.index % 24
    x["ProductCD"] = x.index.isin(x.index[x.index < 2400][::2]).astype(str)
    discovery = x.block_30d.isin([0, 1, 2, 3])
    x.loc[discovery, "isFraud"] = 0
    x.loc[discovery & x.ProductCD.eq("True"), "isFraud"] = (
        x.loc[discovery & x.ProductCD.eq("True")].index % 5 == 0
    ).astype(int)
    x.loc[discovery & x.ProductCD.eq("False"), "isFraud"] = (
        x.loc[discovery & x.ProductCD.eq("False")].index % 100 == 0
    ).astype(int)
    return x


def test_holdout_labels_do_not_select_rules(sample):
    x = prepared_sample(sample)
    a = select_rules(x)
    assert not a.empty
    x.loc[x.block_30d.isin([4, 5]), "isFraud"] = 1 - x.loc[x.block_30d.isin([4, 5]), "isFraud"]
    b = select_rules(x)
    assert a.equals(b)


def test_capacity_never_exceeds_test_size(sample):
    x = prepared_sample(sample)
    c = select_rules(x)
    out = rule_combinations(x, c)
    assert (out.n_reviewed <= len(x[x.block_30d.isin([4, 5])])).all()


def test_capacity_metrics_are_nested_and_holdout_label_invariant(sample):
    x = prepared_sample(sample)
    candidates = select_rules(x)
    assert not candidates.empty
    before = rule_combinations(x, candidates)
    changed = x.copy()
    mask = changed.block_30d.isin([4, 5])
    changed.loc[mask, "isFraud"] = 1 - changed.loc[mask, "isFraud"]
    after = rule_combinations(changed, candidates)
    assert before["n_reviewed"].equals(after["n_reviewed"])
    for metric in ["n_reviewed", "fraud_count", "recall", "amount_coverage"]:
        assert before[metric].is_monotonic_increasing, metric


def test_freeze_queue_deduplicates_marginally_and_respects_min_support():
    # Discovery has 10_000 rows so DISCOVERY_TARGET=0.10 allows 1_000 covered rows
    n = 10_000
    df = pd.DataFrame(
        {
            "TransactionID": np.arange(n),
            "block_30d": 0,
            "ProductCD": "W",
            "card6": "credit",
            "amount_band": "low",
            "isFraud": 0,
            "TransactionAmt": 0.0,
        }
    )
    # Rule A: rows 0..599 (600 rows, marginal amount/n = 100.0)
    df.loc[:599, "ProductCD"] = "A"
    df.loc[:599, "isFraud"] = 1
    df.loc[:599, "TransactionAmt"] = 100.0
    # Rule B overlaps rows 0..549 with A and adds 300 uncovered rows (600..899) < MIN_RULE_N (500)
    df.loc[:549, "card6"] = "overlap_small"
    df.loc[600:899, "card6"] = "overlap_small"
    df.loc[600:899, "isFraud"] = 1
    df.loc[600:899, "TransactionAmt"] = 90.0
    # Rule C is disjoint: rows 1000..1599 (600 rows, marginal amount/n = 50.0)
    df.loc[1000:1599, "amount_band"] = "disjoint_ok"
    df.loc[1000:1599, "isFraud"] = 1
    df.loc[1000:1599, "TransactionAmt"] = 50.0

    candidates = pd.DataFrame(
        [
            {"dimension": "ProductCD", "value": "A", "n_discovery": 600, "precision_discovery": 1.0,
             "lift_discovery": 5.0, "fraud_amount_discovery": 60000.0},
            {"dimension": "card6", "value": "overlap_small", "n_discovery": 850, "precision_discovery": 1.0,
             "lift_discovery": 5.0, "fraud_amount_discovery": 82000.0},
            {"dimension": "amount_band", "value": "disjoint_ok", "n_discovery": 600, "precision_discovery": 1.0,
             "lift_discovery": 5.0, "fraud_amount_discovery": 30000.0},
        ]
    )
    queue = freeze_queue(df, candidates)
    assert [r["value"] for r in queue] == ["A", "disjoint_ok"]
    assert queue[0]["priority"] == 1
    assert queue[0]["n_incremental_discovery"] == 600
    assert queue[0]["fraud_amount_incremental_discovery"] == pytest.approx(60000.0)
    assert queue[1]["priority"] == 2
    assert queue[1]["n_incremental_discovery"] == 600
    assert queue[1]["n_incremental_discovery"] >= MIN_RULE_N
    assert queue[1]["fraud_amount_incremental_discovery"] == pytest.approx(30000.0)


def test_rank_daily_hits_daily_review_evaluate_queue_and_sql_policy_parity():
    queue = [
        {"priority": 1, "dimension": "ProductCD", "value": "H", "n_discovery": 600,
         "precision_discovery": 0.2, "lift_discovery": 4.0, "fraud_amount_discovery": 1000.0,
         "n_incremental_discovery": 600, "fraud_amount_incremental_discovery": 1000.0},
        {"priority": 2, "dimension": "card6", "value": "缺失", "n_discovery": 600,
         "precision_discovery": 0.15, "lift_discovery": 3.0, "fraud_amount_discovery": 800.0,
         "n_incremental_discovery": 600, "fraud_amount_incremental_discovery": 800.0},
    ]
    rows = []
    # day 120: 100 txs -> ceil(100*0.02)=2 slots; priority 1 tie on amount + NULL amount + overlapping priority 2
    rows.extend([
        {"TransactionID": 105, "rel_day": 120, "block_30d": 4, "isFraud": 1, "TransactionAmt": 500.0, "ProductCD": "H", "card6": None},
        {"TransactionID": 102, "rel_day": 120, "block_30d": 4, "isFraud": 0, "TransactionAmt": 500.0, "ProductCD": "H", "card6": "credit"},
        {"TransactionID": 103, "rel_day": 120, "block_30d": 4, "isFraud": 1, "TransactionAmt": np.nan, "ProductCD": "H", "card6": "debit"},
        {"TransactionID": 104, "rel_day": 120, "block_30d": 4, "isFraud": 1, "TransactionAmt": 999.0, "ProductCD": "W", "card6": None},
    ])
    for tid in range(200, 296):
        rows.append(
            {"TransactionID": tid, "rel_day": 120, "block_30d": 4, "isFraud": 0, "TransactionAmt": 10.0, "ProductCD": "W", "card6": "debit"}
        )
    # day 121 (small volume day: 3 txs -> ceil(3*cap)=1 slot at 2%/3%/5%)
    rows.extend([
        {"TransactionID": 302, "rel_day": 121, "block_30d": 4, "isFraud": 1, "TransactionAmt": 300.0, "ProductCD": "W", "card6": None},
        {"TransactionID": 301, "rel_day": 121, "block_30d": 4, "isFraud": 0, "TransactionAmt": 50.0, "ProductCD": "H", "card6": "credit"},
        {"TransactionID": 303, "rel_day": 121, "block_30d": 4, "isFraud": 0, "TransactionAmt": 10.0, "ProductCD": "W", "card6": "debit"},
    ])
    test_df = pd.DataFrame(rows)

    ranked = rank_daily_hits(test_df, queue)
    assert ranked.loc[ranked.rel_day == 120, "TransactionID"].tolist() == [102, 105, 103, 104]
    assert ranked.loc[ranked.rel_day == 120, "priority"].tolist() == [1, 1, 1, 2]
    assert ranked.loc[ranked.rel_day == 121, "TransactionID"].tolist() == [301, 302]

    daily_n = test_df.groupby("rel_day").size()
    reviewed_2pct = daily_review(ranked, daily_n, 0.02)
    assert reviewed_2pct.TransactionID.tolist() == [102, 105, 301]

    cap_df, by_rule = evaluate_queue(test_df, queue)
    row_2pct = cap_df.loc[cap_df.capacity == 0.02].iloc[0]
    assert row_2pct.n_reviewed == 3
    assert row_2pct.capacity_slots == 3
    assert row_2pct.fraud_count == 1
    assert row_2pct.precision == pytest.approx(1 / 3)
    assert row_2pct.recall == pytest.approx(1 / 4)
    assert row_2pct.captured_fraud_amount == pytest.approx(500.0)
    assert row_2pct.amount_coverage == pytest.approx(500.0 / (500.0 + 0.0 + 999.0 + 300.0))
    assert row_2pct.normal_interference == pytest.approx(2 / (len(test_df) - 4))
    assert row_2pct.random_expected_frauds == pytest.approx(2 * (3 / 100) + 1 * (1 / 3))
    assert by_rule.loc[by_rule.priority == 1, "n_test_2pct"].iloc[0] == 3
    assert by_rule.loc[by_rule.priority == 2, "n_test_2pct"].iloc[0] == 0

    policy = review_policy(queue)
    assert policy["sql_dialect"] == "PostgreSQL"
    assert '"TransactionAmt" DESC NULLS LAST' in policy["sql"]
    with connect_pg() as conn:
        load_transactions_temp_table(conn, test_df)
        for cap in (0.02, 0.03, 0.05):
            sql_out = fetch_dataframe(
                conn, policy["sql"], params={"capacity_percent": int(cap * 100)}
            )
            py_out = daily_review(ranked, daily_n, cap).reset_index(drop=True)
            assert sql_out["TransactionID"].tolist() == py_out["TransactionID"].tolist(), cap
            assert sql_out["rel_day"].tolist() == py_out["rel_day"].tolist(), cap
            assert sql_out["priority"].tolist() == py_out["priority"].tolist(), cap
            assert sql_out["queue_position"].tolist() == (
                py_out.groupby("rel_day").cumcount() + 1
            ).tolist(), cap
