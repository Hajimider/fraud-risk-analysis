import pandas as pd
from scipy.stats import binomtest

from .stats import holm, wilson


def dimension_breakdown(df: pd.DataFrame, dimension: str, min_n: int = 500) -> pd.DataFrame:
    g = (
        df.groupby(dimension, dropna=False)
        .agg(n=("isFraud", "size"), frauds=("isFraud", "sum"), fraud_amount=("fraud_amount", "sum"))
        .reset_index()
    )
    g = g[g.n >= min_n].copy()
    rate = df.isFraud.mean() if len(df) else 0
    g["rate"] = g.frauds / g.n
    intervals = [wilson(int(a), int(b)) for a, b in zip(g.frauds, g.n)]
    g["wilson_low"] = [v[0] for v in intervals]
    g["wilson_high"] = [v[1] for v in intervals]
    g["lift"] = g.rate / rate if rate else 0
    total_loss = df.fraud_amount.sum()
    g["loss_share"] = g.fraud_amount / total_loss if total_loss else 0
    g["p_value"] = (
        [binomtest(int(a), int(b), rate).pvalue for a, b in zip(g.frauds, g.n)] if rate else 1.0
    )
    g["p_holm"] = holm(g.p_value) if len(g) else []
    return g


def pareto(df: pd.DataFrame) -> pd.DataFrame:
    g = (
        df.groupby(["ProductCD", "card6", "amount_band"], dropna=False)
        .agg(n=("isFraud", "size"), loss=("fraud_amount", "sum"))
        .reset_index()
        .query("n >= 30")
        .sort_values(
            ["loss", "ProductCD", "card6", "amount_band"], ascending=[False, True, True, True]
        )
    )
    total_loss = df.fraud_amount.sum()
    g["cum_loss_share"] = g.loss.cumsum() / total_loss if total_loss else 0
    g["cum_transaction_share"] = g.n.cumsum() / len(df) if len(df) else 0
    return g


def mix_rate_decomposition(df: pd.DataFrame, group="ProductCD"):
    blocks = sorted(df.block_30d.unique())
    a = df[df.block_30d == blocks[0]]
    b = df[df.block_30d == blocks[-1]]
    rows = []
    for k in sorted(set(a[group].fillna("缺失")) | set(b[group].fillna("缺失"))):
        x = a[a[group].fillna("缺失") == k]
        y = b[b[group].fillna("缺失") == k]
        rows.append(
            (
                k,
                len(x) / max(len(a), 1),
                len(y) / max(len(b), 1),
                x.isFraud.mean() if len(x) else 0,
                y.isFraud.mean() if len(y) else 0,
            )
        )
    s = sum((w1 - w0) * r0 for _, w0, w1, r0, r1 in rows)
    f = sum(w1 * (r1 - r0) for _, w0, w1, r0, r1 in rows)
    return {
        "first_rate": float(a.isFraud.mean()),
        "last_rate": float(b.isFraud.mean()),
        "total_change": float(b.isFraud.mean() - a.isFraud.mean()),
        "structure_effect": float(s),
        "rate_effect": float(f),
        "detail": [
            {"product": str(k), "w0": w0, "w1": w1, "r0": r0, "r1": r1}
            for k, w0, w1, r0, r1 in rows
        ],
    }
