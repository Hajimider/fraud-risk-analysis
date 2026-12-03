import json

import pandas as pd

from fraud_da.breakdown import dimension_breakdown, mix_rate_decomposition, pareto
from fraud_da.config import DOCS, OUTPUTS, ROOT, ULB_DATA_PATH
from fraud_da.load import load_ieee
from fraud_da.monitoring import daily_monitoring
from fraud_da.report import render
from fraud_da.rules import backtest, rule_combinations, select_rules
from fraud_da.transform import transform
from fraud_da.ulb_appendix import ulb_summary


def save(df, name):
    if "TransactionID" in df.columns:
        raise ValueError("输出禁止含 TransactionID")
    df.to_csv(OUTPUTS / name, index=False)


def main():
    OUTPUTS.mkdir(exist_ok=True)
    DOCS.mkdir(exist_ok=True)
    df = transform(load_ieee())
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
        g = dimension_breakdown(df, d)
        g.insert(0, "dimension", d)
        parts.append(g)
    save(pd.concat(parts, ignore_index=True), "dimension_breakdown.csv")
    p = pareto(df)
    save(p, "loss_pareto.csv")
    c = select_rules(df)
    b = backtest(df, c)
    save(c, "rule_candidates.csv")
    save(b[b.n_test >= 30], "rule_set_backtest.csv")
    combos = rule_combinations(df, c)
    save(combos, "rule_capacity_comparison.csv")
    ug, us = ulb_summary(ULB_DATA_PATH)
    save(ug, "ulb_amount_hour.csv")
    fraud_amount = float(df.fraud_amount.sum())
    total = float(df.TransactionAmt.sum())
    mix = mix_rate_decomposition(df)
    s = {
        "total_transactions": len(df),
        "fraud_transactions": int(df.isFraud.sum()),
        "fraud_rate": float(df.isFraud.mean()),
        "transaction_amount": total,
        "fraud_amount_approx": fraud_amount,
        "fraud_amount_rate": fraud_amount / total if total else 0,
        "field_missing_rates": {d: float(df[d].isna().mean()) for d in dims if d in df},
        "anomaly_days": len(anomaly),
        "pareto_combinations_80pct": int((p.cum_loss_share < 0.8).sum() + 1),
        "mix": mix,
        "rule_candidates": len(c),
        "rule_capacity": combos.to_dict("records"),
        "ulb": us,
        "relative_time_days": int(df.rel_day.max() - df.rel_day.min() + 1),
        "time_zone": "未知",
    }
    (OUTPUTS / "summary.json").write_text(
        json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    render(OUTPUTS / "summary.json", ROOT / "fraud_da" / "templates", DOCS / "业务分析报告.md")
    for f in OUTPUTS.glob("*.csv"):
        if "TransactionID" in pd.read_csv(f, nrows=0).columns:
            raise ValueError(f"违规列：{f}")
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
