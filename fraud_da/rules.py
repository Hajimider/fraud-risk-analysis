import numpy as np
import pandas as pd

from .transform import DISCOVERY_BLOCKS

DIMS = [
    "ProductCD", "card6", "amount_band", "p_email_group", "email_match",
    "DeviceType", "os_group", "rel_hour", "addr_missing", "dist_missing",
]
PAIRS = [
    ("ProductCD", "card6"), ("ProductCD", "amount_band"), ("card6", "amount_band"),
    ("DeviceType", "os_group"), ("email_match", "DeviceType"), ("p_email_group", "ProductCD"),
]
CAPACITIES = (0.02, 0.03, 0.05)
DISCOVERY_TARGET = 0.10
MIN_RULE_N = 500
MIN_LIFT = 2.0
MISSING = "缺失"
CANDIDATE_COLUMNS = [
    "dimension", "value", "n_discovery", "precision_discovery",
    "lift_discovery", "fraud_amount_discovery",
]
SINGLE_METRICS = [
    "n_test", "hit_rate", "precision_test", "recall_test", "amount_coverage", "normal_interference",
]


def _rate(numerator, denominator):
    return float(numerator / denominator) if denominator else 0.0


def _amount(frame):
    return frame.TransactionAmt.fillna(0).to_numpy() * frame.isFraud.to_numpy()


def _conditions(rule):
    return list(zip(rule["dimension"].split("|"), rule["value"].split("|"), strict=True))


def _rule_masks(frame, rules):
    masks = {}
    for dimension in dict.fromkeys(d for rule in rules for d, _ in _conditions(rule)):
        normalized = frame[dimension].astype("string").fillna(MISSING).astype("category")
        masks[dimension] = (normalized.cat.codes.to_numpy(), {
            value: i for i, value in enumerate(normalized.cat.categories)
        })
    result = []
    for rule in rules:
        matched = np.ones(len(frame), dtype=bool)
        for dimension, value in _conditions(rule):
            codes, lookup = masks[dimension]
            matched &= codes == lookup.get(value, -1)
        result.append(matched)
    return result


def select_rules(df: pd.DataFrame) -> pd.DataFrame:
    train = df.loc[df.block_30d.lt(DISCOVERY_BLOCKS)]
    available = [dimension for dimension in DIMS if dimension in train.columns]
    available_pairs = [pair for pair in PAIRS if all(dimension in train.columns for dimension in pair)]
    overall = train.isFraud.mean()
    train = train.assign(_fraud_amount=_amount(train))
    rows = []
    for dimensions in [(d,) for d in available] + available_pairs:
        aggregates = train.groupby(list(dimensions), observed=True, dropna=False).agg(
            n=("isFraud", "size"), frauds=("isFraud", "sum"), amount=("_fraud_amount", "sum")
        )
        precision = aggregates.frauds / aggregates.n
        aggregates = aggregates[(aggregates.n >= MIN_RULE_N) & (precision >= MIN_LIFT * overall) & (precision > 0)]
        for row in aggregates.itertuples():
            values = row.Index if isinstance(row.Index, tuple) else (row.Index,)
            value = "|".join(MISSING if pd.isna(v) else str(v) for v in values)
            rows.append(("|".join(dimensions), value, row.n, row.frauds / row.n,
                         row.frauds / row.n / overall, row.amount))
    return pd.DataFrame(rows, columns=CANDIDATE_COLUMNS).sort_values(
        ["fraud_amount_discovery", "dimension", "value"], ascending=[False, True, True]
    )


def backtest(df: pd.DataFrame, candidates: pd.DataFrame) -> pd.DataFrame:
    test = df.loc[df.block_30d.ge(DISCOVERY_BLOCKS)]
    rules = candidates.to_dict("records")
    fraud = test.isFraud.to_numpy()
    amount = _amount(test)
    total_frauds, total_amount = fraud.sum(), amount.sum()
    rows = []
    for rule, matched in zip(rules, _rule_masks(test, rules)):
        n, frauds = matched.sum(), fraud[matched].sum()
        rows.append({
            **rule, "n_test": int(n), "hit_rate": _rate(n, len(test)),
            "precision_test": _rate(frauds, n), "recall_test": _rate(frauds, total_frauds),
            "amount_coverage": _rate(amount[matched].sum(), total_amount),
            "normal_interference": _rate(n - frauds, len(test) - total_frauds),
        })
    return pd.DataFrame(rows, columns=[*CANDIDATE_COLUMNS, *SINGLE_METRICS])


def freeze_queue(df: pd.DataFrame, candidates: pd.DataFrame) -> list[dict]:
    discovery = df.loc[df.block_30d.lt(DISCOVERY_BLOCKS)]
    remaining = candidates.to_dict("records")
    masks = _rule_masks(discovery, remaining)
    amount = _amount(discovery)
    discovery_base_rate = float(discovery.isFraud.mean()) if len(discovery) else 0.0
    uncovered = np.ones(len(discovery), dtype=bool)
    queue = []
    for _ in range(len(remaining)):
        if uncovered.sum() <= len(discovery) * (1 - DISCOVERY_TARGET):
            break
        best = None
        best_score = 0.0
        for index, mask in enumerate(masks):
            if mask is None:
                continue
            matched = mask & uncovered
            n = int(matched.sum())
            # Enforce support and incremental purity after higher-priority rules are removed.
            if n < MIN_RULE_N:
                continue
            marginal_frauds = int(discovery.isFraud.to_numpy()[matched].sum())
            marginal_precision = _rate(marginal_frauds, n)
            marginal_lift = (
                marginal_precision / discovery_base_rate if discovery_base_rate else 0.0
            )
            if marginal_lift < MIN_LIFT:
                continue
            marginal_amount = float(amount[matched].sum())
            if marginal_amount / n > best_score:
                best = index, matched, n, marginal_frauds, marginal_precision, marginal_lift, marginal_amount
                best_score = marginal_amount / n
        if best is None:
            break
        (
            index, matched, n, marginal_frauds, marginal_precision, marginal_lift, marginal_amount
        ) = best
        queue.append({
            "priority": len(queue) + 1, **remaining[index],
            "n_incremental_discovery": n,
            "frauds_incremental_discovery": marginal_frauds,
            "precision_incremental_discovery": marginal_precision,
            "lift_incremental_discovery": marginal_lift,
            "fraud_amount_incremental_discovery": marginal_amount,
        })
        uncovered &= ~matched
        masks[index] = None
    return queue


def rank_daily_hits(test: pd.DataFrame, queue: list[dict]) -> pd.DataFrame:
    priorities = np.zeros(len(test), dtype=int)
    for rule, matched in zip(queue, _rule_masks(test, queue)):
        priorities[matched & (priorities == 0)] = rule["priority"]
    columns = ["TransactionID", "rel_day", "block_30d", "isFraud", "TransactionAmt"]
    return test.loc[priorities > 0, columns].assign(priority=priorities[priorities > 0]).sort_values(
        ["rel_day", "priority", "TransactionAmt", "TransactionID"],
        ascending=[True, True, False, True], na_position="last"
    )


def daily_review(ranked_hits: pd.DataFrame, daily_n: pd.Series, capacity: float) -> pd.DataFrame:
    # The ceil convention gives small-volume days one slot and can exceed the nominal rate.
    daily_limit = np.ceil(daily_n * capacity).astype(int)
    pos = ranked_hits.groupby("rel_day").cumcount()
    return ranked_hits.loc[pos.lt(ranked_hits.rel_day.map(daily_limit))]


def evaluate_queue(df: pd.DataFrame, queue: list[dict]):
    test = df.loc[df.block_30d.ge(DISCOVERY_BLOCKS)]
    if "rel_day" not in test.columns:
        test = test.assign(rel_day=(pd.to_numeric(test.TransactionDT, errors="coerce") // 86400).astype(int))
    fraud_amount = _amount(test)
    test_fraud, test_amount = int(test.isFraud.sum()), float(fraud_amount.sum())
    days = test.assign(_fraud_amount=fraud_amount).groupby("rel_day").agg(
        n=("isFraud", "size"), rate=("isFraud", "mean"), loss=("_fraud_amount", "sum")
    )
    hits = rank_daily_hits(test, queue)
    by_rule = pd.DataFrame(queue, columns=[
        "priority", *CANDIDATE_COLUMNS, "n_incremental_discovery",
        "frauds_incremental_discovery", "precision_incremental_discovery",
        "lift_incremental_discovery", "fraud_amount_incremental_discovery",
    ])
    for name, review in [
        ("uncapped", hits),
        *((f"{int(cap * 100)}pct", daily_review(hits, days.n, cap)) for cap in CAPACITIES),
    ]:
        keyed = review.assign(_fraud_amount=_amount(review)).groupby("priority").agg(
            n=("isFraud", "size"), frauds=("isFraud", "sum"), loss=("_fraud_amount", "sum")
        )
        by_rule[f"n_test_{name}"] = by_rule.priority.map(keyed.n).fillna(0).astype(int)
        by_rule[f"precision_test_{name}"] = by_rule.priority.map(keyed.frauds / keyed.n).fillna(0.0)
        by_rule[f"recall_contribution_{name}"] = by_rule.priority.map(
            keyed.frauds / (test_fraud or 1)
        ).fillna(0.0)
        by_rule[f"amount_coverage_{name}"] = by_rule.priority.map(
            keyed.loss / (test_amount or 1)
        ).fillna(0.0)
    rows = []
    for cap in CAPACITIES:
        reviewed = daily_review(hits, days.n, cap)
        n, frauds = len(reviewed), int(reviewed.isFraud.sum())
        amount = float(_amount(reviewed).sum())
        daily_reviews = reviewed.groupby("rel_day").size().reindex(days.index, fill_value=0)
        rows.append({
            "capacity": cap, "rules_selected": len(queue), "n_reviewed": n, "n_hit": len(hits),
            "capacity_slots": int(np.ceil(days.n * cap).sum()), "review_days": int(daily_reviews.gt(0).sum()),
            "fraud_count": frauds, "precision": _rate(frauds, n), "recall": _rate(frauds, test_fraud),
            "captured_fraud_amount": amount, "amount_coverage": _rate(amount, test_amount),
            "normal_interference": _rate(n - frauds, len(test) - test_fraud),
            "random_expected_frauds": float((daily_reviews * days.rate).sum()),
            "random_expected_amount_share": _rate((daily_reviews / days.n * days.loss).sum(), test_amount),
            "test_fraud_transactions": test_fraud,
        })
    return pd.DataFrame(rows), by_rule


def rule_combinations(df: pd.DataFrame, candidates: pd.DataFrame) -> pd.DataFrame:
    return evaluate_queue(df, freeze_queue(df, candidates))[0]


def _sql_text(value):
    return "'" + value.replace("'", "''") + "'"


def review_policy(queue: list[dict]) -> dict:
    rules = []
    for rule in queue:
        conditions = _conditions(rule)
        where = " AND ".join(
            f'COALESCE(CAST("{column}" AS TEXT), {_sql_text(MISSING)}) = {_sql_text(value)}'
            for column, value in conditions
        )
        rules.append({
            "priority": rule["priority"],
            "conditions": [{"dimension": column, "value": value} for column, value in conditions],
            "where_sql": where,
        })
    priority_case = (
        "CASE " + " ".join(f'WHEN {rule["where_sql"]} THEN {rule["priority"]}' for rule in rules)
        + " END" if rules else "CAST(NULL AS INTEGER)"
    )
    sql = f"""WITH batch AS (
  SELECT *, COUNT(*) OVER (PARTITION BY rel_day) AS daily_n,
         {priority_case} AS priority
  FROM transactions WHERE block_30d >= {DISCOVERY_BLOCKS}
), ranked AS (
  SELECT *, ROW_NUMBER() OVER (
    PARTITION BY rel_day
    ORDER BY priority ASC, "TransactionAmt" DESC NULLS LAST, "TransactionID" ASC
  ) AS queue_position
  FROM batch WHERE priority IS NOT NULL
)
SELECT "TransactionID", rel_day, priority, queue_position
FROM ranked WHERE queue_position <= (daily_n * %(capacity_percent)s + 99) / 100
ORDER BY rel_day ASC, queue_position ASC;"""
    return {
        "version": 1, "discovery_blocks": list(range(DISCOVERY_BLOCKS)),
        "test_block_minimum": DISCOVERY_BLOCKS, "capacity_rates": list(CAPACITIES),
        "capacity_limit": "ceil(daily_transaction_count * capacity_rate)",
        "ranking": ["priority ASC", "TransactionAmt DESC NULLS LAST", "TransactionID ASC"],
        "rules": rules, "sql_dialect": "PostgreSQL",
        "sql_parameters": {"capacity_percent": [int(cap * 100) for cap in CAPACITIES]},
        "sql_parameter_style": "psycopg2 pyformat (%(capacity_percent)s)",
        "sql_input": "transactions（由 fraud_da.transform.transform 派生后的同口径交易表）",
        "sql": sql,
    }
