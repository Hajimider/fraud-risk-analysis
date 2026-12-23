from itertools import pairwise

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency

from .load import IDENTITY_COLUMNS
from .stats import bh_fdr, wilson_interval
from .transform import BLOCK_DAYS

DIMENSIONS = [
    "ProductCD", "card4", "card6", "amount_band", "p_email_group", "email_match",
    "DeviceType", "os_group", "rel_hour", "dist_missing", "addr_missing",
]


def _association(table):
    table = np.asarray(table)
    table = table[table.sum(axis=1) > 0]
    if len(table) < 2 or not table.sum(axis=0).all():
        return np.nan, np.nan, False
    result = chi2_contingency(table, correction=False)
    # The outcome has two levels, so the Cramér denominator factor min(r-1, c-1) is 1.
    return result.pvalue, np.sqrt(result.statistic / table.sum()), bool(
        (result.expected_freq < 1).any() or (result.expected_freq < 5).mean() > 0.2
    )


def dimension_breakdown(df: pd.DataFrame, dimension: str, min_n: int = 500) -> pd.DataFrame:
    grouped = (
        df.groupby(dimension, observed=True, dropna=False)
        .agg(n=("isFraud", "size"), frauds=("isFraud", "sum"), fraud_amount=("fraud_amount", "sum"))
        .reset_index()
    )
    grouped = grouped[grouped.n >= min_n].copy()
    total_n, total_fraud = len(df), int(df.isFraud.sum())
    overall_rate = total_fraud / total_n
    grouped["rate"] = grouped.frauds / grouped.n
    grouped["ci95_lower"], grouped["ci95_upper"] = wilson_interval(grouped.frauds, grouped.n)
    grouped["lift"] = grouped.rate / overall_rate if overall_rate else 0.0
    total_loss = df.fraud_amount.sum()
    grouped["loss_share"] = grouped.fraud_amount / total_loss if total_loss else 0.0
    tests = [
        _association([[f, n - f], [total_fraud - f, total_n - n - total_fraud + f]])
        for n, f in zip(grouped.n, grouped.frauds)
    ]
    grouped[["p_value", "phi", "sparse_expected"]] = pd.DataFrame(
        tests, index=grouped.index, columns=range(3)
    )
    return grouped


def dimension_associations(df: pd.DataFrame) -> pd.DataFrame:
    """Omnibus tests across all groups, including missing and low-frequency groups."""
    rows = []
    for dimension in DIMENSIONS:
        counts = df.groupby(dimension, observed=True, dropna=False).isFraud.agg(["size", "sum"])
        p, effect, sparse = _association(np.column_stack([counts["sum"], counts["size"] - counts["sum"]]))
        rows.append((dimension, len(counts), p, effect, sparse))
    result = pd.DataFrame(
        rows, columns=["dimension", "groups", "p_value", "cramers_v", "sparse_expected"]
    )
    result["p_adj_fdr"] = bh_fdr(result.p_value)
    return result.sort_values("cramers_v", ascending=False, na_position="last")


def product_stratified_check(df: pd.DataFrame) -> pd.DataFrame:
    indicators = df.assign(
        identity_fields_missing=df[IDENTITY_COLUMNS[1:]].isna().all(axis=1).astype(int)
    )
    product_masks = {
        "总体": np.ones(len(df), dtype=bool),
        "W": df.ProductCD.eq("W").fillna(False),
        "非 W": ~df.ProductCD.eq("W").fillna(False),
    }
    parts = []
    for label, mask in product_masks.items():
        subset = indicators.loc[mask]
        for dimension in ("addr_missing", "dist_missing", "email_match", "identity_fields_missing"):
            result = dimension_breakdown(subset, dimension, min_n=1) if len(subset) else None
            if result is None:
                continue
            result = result.rename(columns={dimension: "segment"})
            result["segment"] = result.segment.astype("string")
            result["n_stratum"] = len(subset)
            result["segment_share"] = result.n / len(subset)
            result["stratum_rate"] = subset.isFraud.mean()
            result.insert(0, "dimension", dimension)
            result.insert(0, "product_stratum", label)
            parts.append(result)
    return pd.concat(parts, ignore_index=True)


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
    block_stats = df.groupby("block_30d").agg(
        n=("isFraud", "size"), days=("rel_day", "nunique"), fraud_rate=("isFraud", "mean")
    )
    block_stats["is_complete"] = block_stats.days.eq(BLOCK_DAYS)
    complete_blocks = block_stats.loc[block_stats.is_complete].index.tolist()
    fallback_to_incomplete = len(complete_blocks) < 2
    used_blocks = block_stats.index.tolist() if fallback_to_incomplete else complete_blocks
    by_product = (
        df.assign(_product=df[group].astype("string").fillna("缺失"))
        .groupby(["block_30d", "_product"]).isFraud.agg(["size", "mean"])
    )

    def compare(first, last):
        a, b = by_product.loc[first].align(by_product.loc[last], join="outer")
        w0, w1 = a["size"].fillna(0) / a["size"].sum(), b["size"].fillna(0) / b["size"].sum()
        # For an entering or exiting segment, keep its observed rate so only its share moves.
        r0, r1 = a["mean"].fillna(b["mean"]), b["mean"].fillna(a["mean"])
        structure = (w1 - w0) * (r0 + r1) / 2
        rate = (r1 - r0) * (w0 + w1) / 2
        first_rate, last_rate = block_stats.loc[[first, last], "fraud_rate"]
        delta = float(last_rate - first_rate)
        if abs(float(structure.sum() + rate.sum()) - delta) >= 1e-12:
            raise ValueError("Kitagawa 拆解加和校验失败")
        return {
            "first_block": int(first), "last_block": int(last),
            "first_rate": float(first_rate), "last_rate": float(last_rate),
            "total_change": delta,
            "structure_effect": float(structure.sum()), "rate_effect": float(rate.sum()),
            "detail": pd.DataFrame({
                "product": w0.index, "w0": w0, "w1": w1, "r0": r0, "r1": r1,
            }).to_dict("records"),
        }

    # The six full blocks define the reference comparison for IEEE-CIS.
    return {
        **(compare(used_blocks[0], used_blocks[-1]) if used_blocks else {}),
        "method": "symmetric_kitagawa",
        "full_block_days": BLOCK_DAYS,
        "complete_blocks": [int(block) for block in complete_blocks],
        "used_blocks": [int(block) for block in used_blocks],
        "fallback_to_incomplete": bool(fallback_to_incomplete),
        "blocks": block_stats.reset_index().to_dict("records"),
        "trajectory": [compare(first, last) for first, last in pairwise(used_blocks)],
    }
