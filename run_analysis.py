import json

import pandas as pd

from fraud_da.breakdown import dimension_breakdown, mix_rate_decomposition, pareto
from fraud_da.config import COLUMNS, DOCS, OUTPUTS, ROOT, ULB_DATA_PATH
from fraud_da.load import load_ieee
from fraud_da.monitoring import daily_monitoring
from fraud_da.report import render
from fraud_da.rules import backtest, rule_combinations, select_rules
from fraud_da.stats import wilson
from fraud_da.transform import transform
from fraud_da.ulb_appendix import ulb_summary


def save(df, name):
    if "TransactionID" in df.columns:
        raise ValueError("输出禁止含 TransactionID")
    df.to_csv(OUTPUTS / name, index=False)


def main():
    OUTPUTS.mkdir(exist_ok=True)
    DOCS.mkdir(exist_ok=True)
    raw = load_ieee()
    field_missing_rates = {c: float(raw[c].isna().mean()) for c in COLUMNS if c != "TransactionID"}
    df = transform(raw)
    del raw
    df["fraud_amount"] = df.TransactionAmt.where(df.isFraud.eq(1), 0)
    daily, anomaly = daily_monitoring(df)
    save(daily[daily.n >= 30], "daily_trend.csv")
    save(anomaly[anomaly.n >= 30], "anomaly_days.csv")
    dims = [
        "ProductCD",
        "card4",
        "card6",
        "amount_band",
        "p_email_group",
        "email_match",
        "DeviceType",
        "os_group",
        "rel_hour",
        "dist_missing",
        "addr_missing",
    ]
    parts = []
    for d in dims:
        g = dimension_breakdown(df, d).rename(columns={d: "segment"})
        g["segment"] = g["segment"].astype("string").fillna("缺失")
        g.insert(0, "dimension", d)
        parts.append(g)
    breakdown = pd.concat(parts, ignore_index=True)
    save(breakdown, "dimension_breakdown.csv")
    p = pareto(df)
    save(p, "loss_pareto.csv")
    c = select_rules(df)
    b = backtest(df, c)
    save(c, "rule_candidates.csv")
    save(b[b.n_test >= 30], "rule_set_backtest.csv")
    combos = rule_combinations(df, c)
    combos["test_fraud_transactions"] = int(df.loc[df.block_30d.isin([4, 5]), "isFraud"].sum())
    save(combos, "rule_capacity_comparison.csv")
    ug, us = ulb_summary(ULB_DATA_PATH)
    save(ug, "ulb_amount_hour.csv")
    fraud_amount = float(df.fraud_amount.sum())
    total = float(df.TransactionAmt.sum())
    mix = mix_rate_decomposition(df)
    overall_low, overall_high = wilson(int(df.isFraud.sum()), len(df))
    cumulative = p.cum_loss_share.to_numpy()
    pareto_index = int((cumulative < 0.8).sum())
    pareto_80 = p.iloc[: pareto_index + 1]
    top_dimensions = []
    for dimension in dims:
        group = breakdown.loc[breakdown.dimension.eq(dimension)].copy()
        if group.empty:
            continue
        group["value"] = group["segment"]
        top_dimensions.extend(group.to_dict("records"))
    top_dimensions = sorted(
        top_dimensions, key=lambda row: (row["lift"], row["loss_share"]), reverse=True
    )[:5]
    precision_drops = []
    if not b.empty:
        b["precision_delta"] = b.precision_test - b.precision_discovery
        precision_drops = (
            b.sort_values("precision_delta")
            .query("n_test >= 30")
            .head(5)[
                ["dimension", "value", "precision_discovery", "precision_test", "precision_delta"]
            ]
            .to_dict("records")
        )
    anomaly_rates = anomaly.rate.tolist() if not anomaly.empty else []
    anomaly_highlights = []
    for row in anomaly.nlargest(3, "rate").to_dict("records"):
        low, high = wilson(int(row["frauds"]), int(row["n"]))
        anomaly_highlights.append(
            {
                "rel_day": int(row["rel_day"]),
                "n": int(row["n"]),
                "frauds": int(row["frauds"]),
                "rate": float(row["rate"]),
                "wilson_low": low,
                "wilson_high": high,
            }
        )
    capacity_summary = []
    for item in combos.to_dict("records"):
        capacity_summary.append(
            {
                **item,
                "test_fraud_transactions": int(df.loc[df.block_30d.isin([4, 5]), "isFraud"].sum()),
                "random_expected_precision": item["random_expected_frauds"]
                / max(item["n_reviewed"], 1),
            }
        )
    s = {
        "total_transactions": len(df),
        "fraud_transactions": int(df.isFraud.sum()),
        "fraud_rate": float(df.isFraud.mean()),
        "transaction_amount": total,
        "fraud_amount_approx": fraud_amount,
        "fraud_amount_rate": fraud_amount / total if total else 0,
        "fraud_amount_rate_bp": fraud_amount / total * 10000 if total else 0,
        "fraud_rate_wilson_low": overall_low,
        "fraud_rate_wilson_high": overall_high,
        "wilson_confidence_percent": 95,
        "minimum_dimension_n": 500,
        "pareto_loss_share_target": 0.8,
        "field_missing_rates": field_missing_rates,
        "anomaly_days": len(anomaly),
        "standard_3sigma_exceedance_days": int(((daily.rate < daily.lower) | (daily.rate > daily.upper)).sum()),
        "laney_p_exceedance_days": int(((daily.rate < daily.lower_laney) | (daily.rate > daily.upper_laney)).sum()),
        "laney_sigma_z": float(daily.sigma_z.iloc[0]) if len(daily) else 1.0,
        "block_0_fraud_rate": mix["first_rate"],
        "block_5_fraud_rate": mix["last_rate"],
        "anomaly_rate_min": min(anomaly_rates) if anomaly_rates else 0,
        "anomaly_rate_max": max(anomaly_rates) if anomaly_rates else 0,
        "anomaly_highlights": anomaly_highlights,
        "pareto_combinations_80pct": len(pareto_80),
        "pareto_80pct_tx_share": float(pareto_80.n.sum() / df.shape[0]) if len(df) else 0,
        "top_dimensions": [
            {
                key: row[key]
                for key in [
                    "dimension",
                    "value",
                    "n",
                    "rate",
                    "wilson_low",
                    "wilson_high",
                    "lift",
                    "loss_share",
                    "p_holm",
                ]
            }
            for row in top_dimensions
        ],
        "mix": mix,
        "rule_candidates": len(c),
        "rule_precision_decay": precision_drops,
        "max_rule_precision_decay": abs(precision_drops[0]["precision_delta"])
        if precision_drops
        else 0,
        "rule_capacity": capacity_summary,
        "ulb": us,
        "relative_time_days": int(df.rel_day.max() - df.rel_day.min() + 1),
        "time_zone": "未知",
    }
    (OUTPUTS / "summary.json").write_text(
        json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    render(OUTPUTS / "summary.json", ROOT / "fraud_da" / "templates", DOCS / "业务分析报告.md")
    render(OUTPUTS / "summary.json", ROOT, ROOT / "README.md", "README.md.j2")
    render(OUTPUTS / "summary.json", DOCS, DOCS / "面试讲稿.md", "面试讲稿.md.j2")
    sample_columns = {
        "daily_trend.csv": "n",
        "anomaly_days.csv": "n",
        "dimension_breakdown.csv": "n",
        "loss_pareto.csv": "n",
        "rule_candidates.csv": "n_discovery",
        "rule_set_backtest.csv": "n_test",
        "rule_capacity_comparison.csv": "n_reviewed",
        "ulb_amount_hour.csv": "n",
    }
    for f in OUTPUTS.glob("*.csv"):
        result = pd.read_csv(f)
        if "TransactionID" in result.columns:
            raise ValueError(f"违规列：{f}")
        sample_col = sample_columns[f.name]
        if not result.empty and (result[sample_col] < 30).any():
            raise ValueError(f"输出含少于 30 笔的聚合行：{f}")
    print(
        json.dumps(
            {
                k: s[k]
                for k in [
                    "total_transactions",
                    "fraud_transactions",
                    "fraud_rate",
                    "fraud_amount_approx",
                    "fraud_amount_rate",
                    "rule_candidates",
                ]
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
