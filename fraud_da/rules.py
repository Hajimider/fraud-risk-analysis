import pandas as pd

from fraud_da.stats import wilson

DIMS = [
    "ProductCD",
    "card6",
    "amount_band",
    "p_email_group",
    "email_match",
    "DeviceType",
    "os_group",
    "rel_hour",
]


def _mask(frame, dimensions, values):
    result = pd.Series(True, index=frame.index)
    for dimension, value in zip(dimensions.split("|"), values.split("|")):
        result &= frame[dimension].fillna("缺失").astype(str).eq(value)
    return result


def select_rules(df: pd.DataFrame, discovery=None) -> pd.DataFrame:
    train = df[df.block_30d.isin([0, 1, 2, 3])] if discovery is None else discovery
    overall = train.isFraud.mean() if len(train) else 0
    rows = []
    pairs = [
        ("ProductCD", "card6"),
        ("ProductCD", "amount_band"),
        ("card6", "amount_band"),
        ("DeviceType", "os_group"),
        ("email_match", "DeviceType"),
        ("p_email_group", "ProductCD"),
    ]
    dimensions_list = [(d,) for d in DIMS] + pairs
    for dimensions in dimensions_list:
        keys = list(dimensions)
        aggregates = train.groupby(keys, dropna=False).agg(
            n=("isFraud", "size"), frauds=("isFraud", "sum")
        )
        aggregates["amount"] = (
            train.assign(_fraud_amount=train.TransactionAmt.where(train.isFraud.eq(1), 0))
            .groupby(keys, dropna=False)
            ._fraud_amount.sum()
        )
        aggregates = aggregates[
            (aggregates.n >= 500) & (aggregates.frauds / aggregates.n >= 2 * overall)
        ]
        for key, row in aggregates.iterrows():
            values = key if isinstance(key, tuple) else (key,)
            value = "|".join("缺失" if pd.isna(v) else str(v) for v in values)
            rows.append(
                {
                    "dimension": "|".join(keys),
                    "value": value,
                    "n_discovery": int(row.n),
                    "precision_discovery": row.frauds / row.n,
                    "lift_discovery": row.frauds / row.n / overall,
                    "fraud_amount_discovery": row.amount,
                }
            )
    columns = [
        "dimension",
        "value",
        "n_discovery",
        "precision_discovery",
        "lift_discovery",
        "fraud_amount_discovery",
    ]
    return (
        pd.DataFrame(rows, columns=columns).sort_values("fraud_amount_discovery", ascending=False)
        if rows
        else pd.DataFrame(columns=columns)
    )


def backtest(df: pd.DataFrame, candidates: pd.DataFrame) -> pd.DataFrame:
    test = df[df.block_30d.isin([4, 5])]
    out = []
    for rule in candidates.to_dict("records"):
        hit = test[_mask(test, rule["dimension"], rule["value"])]
        frauds = hit.isFraud.sum()
        out.append(
            {
                **rule,
                "n_test": len(hit),
                "hit_rate": len(hit) / max(len(test), 1),
                "precision_test": frauds / max(len(hit), 1),
                "recall_test": frauds / max(test.isFraud.sum(), 1),
                "amount_coverage": hit.loc[hit.isFraud.eq(1), "TransactionAmt"].sum()
                / max(test.loc[test.isFraud.eq(1), "TransactionAmt"].sum(), 1),
                "normal_interference": (len(hit) - frauds) / max(test.isFraud.eq(0).sum(), 1),
            }
        )
    return pd.DataFrame(out)


def rule_combinations(df: pd.DataFrame, candidates: pd.DataFrame) -> pd.DataFrame:
    discovery = df[df.block_30d.isin([0, 1, 2, 3])]
    test = df[df.block_30d.isin([4, 5])]
    remaining = candidates.to_dict("records")
    discovery_mask = pd.Series(False, index=discovery.index)
    queue = []
    discovery_limit = max(1, int(len(discovery) * 0.05))

    # Rank once on discovery-only marginal fraud amount per newly reviewed case.
    while remaining and int(discovery_mask.sum()) < discovery_limit:
        best, best_mask, best_value = None, None, -1.0
        for rule in remaining:
            matched = _mask(discovery, rule["dimension"], rule["value"]) & ~discovery_mask
            n_new = int(matched.sum())
            if not n_new:
                continue
            amount = float(
                discovery.loc[matched & discovery.isFraud.eq(1), "TransactionAmt"].sum()
            )
            value = amount / n_new
            if value > best_value:
                best, best_mask, best_value = rule, matched, value
        if best is None:
            break
        queue.append(best)
        discovery_mask |= best_mask
        remaining.remove(best)

    test_mask = pd.Series(False, index=test.index)
    priorities = pd.Series(len(queue), index=test.index, dtype="int64")
    for priority, rule in enumerate(queue):
        matched = _mask(test, rule["dimension"], rule["value"]) & ~test_mask
        priorities.loc[matched] = priority
        test_mask |= matched

    ranked_hits = test.loc[test_mask].assign(_priority=priorities.loc[test_mask])
    ranked_hits = ranked_hits.sort_values("_priority", kind="stable")
    fraud_rate = test.isFraud.mean() if len(test) else 0
    rows = []
    for capacity in (0.02, 0.03, 0.05):
        test_limit = max(1, int(len(test) * capacity))
        hits = ranked_hits.head(test_limit).drop(columns="_priority")
        n_reviewed = len(hits)
        fraud_count = int(hits.isFraud.sum())
        ci_low, ci_high = wilson(fraud_count, n_reviewed)
        rows.append(
            {
                "capacity": capacity,
                "rules_selected": len(queue),
                "n_reviewed": n_reviewed,
                "n_hit": n_reviewed,
                "fraud_count": fraud_count,
                "precision": hits.isFraud.mean() if n_reviewed else 0,
                "precision_wilson_low": ci_low,
                "precision_wilson_high": ci_high,
                "recall": fraud_count / max(int(test.isFraud.sum()), 1),
                "amount_coverage": hits.loc[hits.isFraud.eq(1), "TransactionAmt"].sum()
                / max(test.loc[test.isFraud.eq(1), "TransactionAmt"].sum(), 1),
                "random_expected_frauds": n_reviewed * fraud_rate,
                "random_expected_amount_share": n_reviewed / max(len(test), 1),
            }
        )
    return pd.DataFrame(rows)
