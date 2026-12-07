import pandas as pd
from scipy.stats import chi2_contingency


def dimension_breakdown(df: pd.DataFrame, dimension: str, min_n: int = 500) -> pd.DataFrame:
    grouped = (
        df.groupby(dimension, dropna=False)
        .agg(n=("isFraud", "size"), frauds=("isFraud", "sum"), fraud_amount=("fraud_amount", "sum"))
        .reset_index()
    )
    grouped = grouped[grouped.n >= min_n].copy()
    overall_rate = df.isFraud.mean() if len(df) else 0.0
    grouped["rate"] = grouped.frauds / grouped.n
    grouped["lift"] = grouped.rate / overall_rate if overall_rate else 0.0
    total_loss = df.fraud_amount.sum()
    grouped["loss_share"] = grouped.fraud_amount / total_loss if total_loss else 0.0
    grouped["p_value"] = grouped.apply(
        lambda row: chi2_contingency(
            [[row.frauds, row.n - row.frauds],
             [df.isFraud.sum() - row.frauds, len(df) - row.n - df.isFraud.sum() + row.frauds]],
            correction=False,
        ).pvalue,
        axis=1,
    )
    return grouped


def pareto(df: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        df.groupby(["ProductCD", "card6", "amount_band"], dropna=False)
        .agg(n=("isFraud", "size"), loss=("fraud_amount", "sum"))
        .reset_index()
        .sort_values(["loss", "ProductCD", "card6", "amount_band"], ascending=[False, True, True, True])
    )
    total_loss = df.fraud_amount.sum()
    grouped["cum_loss_share"] = grouped.loss.cumsum() / total_loss if total_loss else 0.0
    grouped["cum_transaction_share"] = grouped.n.cumsum() / len(df) if len(df) else 0.0
    return grouped


def mix_rate_decomposition(df: pd.DataFrame, group="ProductCD"):
    blocks = sorted(df.block_30d.unique())
    start = df[df.block_30d == blocks[0]]
    end = df[df.block_30d == blocks[-1]]
    rows = []
    for key in sorted(set(start[group].fillna("缺失")) | set(end[group].fillna("缺失"))):
        first = start[start[group].fillna("缺失") == key]
        last = end[end[group].fillna("缺失") == key]
        rows.append((key, len(first) / max(len(start), 1), len(last) / max(len(end), 1),
                     first.isFraud.mean() if len(first) else 0.0,
                     last.isFraud.mean() if len(last) else 0.0))
    structure = sum((w1 - w0) * r0 for _, w0, w1, r0, _ in rows)
    rate = sum(w1 * (r1 - r0) for _, w0, w1, r0, r1 in rows)
    return {
        "first_rate": float(start.isFraud.mean()),
        "last_rate": float(end.isFraud.mean()),
        "total_change": float(end.isFraud.mean() - start.isFraud.mean()),
        "structure_effect": float(structure),
        "rate_effect": float(rate),
        "detail": [
            {"product": str(key), "w0": w0, "w1": w1, "r0": r0, "r1": r1}
            for key, w0, w1, r0, r1 in rows
        ],
    }
