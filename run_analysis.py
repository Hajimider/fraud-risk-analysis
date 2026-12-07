import json

import pandas as pd

from fraud_da.breakdown import dimension_breakdown, mix_rate_decomposition, pareto
from fraud_da.config import COLUMNS, OUTPUTS, ROOT
from fraud_da.db import run_sql_pipeline
from fraud_da.load import load_ieee
from fraud_da.monitoring import daily_monitoring
from fraud_da.rules import backtest, rule_combinations, select_rules
from fraud_da.transform import transform


def save(frame: pd.DataFrame, name: str) -> None:
    if "TransactionID" in frame.columns:
        raise ValueError(f"分析产物不能包含 TransactionID：{name}")
    frame.to_csv(OUTPUTS / name, index=False)


def main() -> None:
    OUTPUTS.mkdir(exist_ok=True)
    raw = load_ieee()
    field_missing_rates = {
        column: float(raw[column].isna().mean()) for column in COLUMNS if column != "TransactionID"
    }
    df = transform(raw)
    del raw
    df["fraud_amount"] = df.TransactionAmt.where(df.isFraud.eq(1), 0)

    sql_results = run_sql_pipeline(df, ROOT / "sql")
    kpi = sql_results["01_kpi_overview"].iloc[0].to_dict()
    daily_sql = sql_results["02_daily_trend"].rename(
        columns={
            "transactions": "n",
            "frauds": "frauds",
            "fraud_rate": "rate",
            "rolling_7d_rate": "rolling7",
        }
    )
    daily_model, anomalies = daily_monitoring(df)
    daily_sql["lower"] = daily_model.lower.to_numpy()
    daily_sql["upper"] = daily_model.upper.to_numpy()
    daily_sql["baseline_rate"] = daily_model.baseline_rate.to_numpy()
    save(daily_sql, "daily_trend.csv")
    save(anomalies, "anomaly_days.csv")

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
    for dimension in dims:
        group = dimension_breakdown(df, dimension).rename(columns={dimension: "segment"})
        group["segment"] = group.segment.astype("string").fillna("缺失")
        group.insert(0, "dimension", dimension)
        parts.append(group)
    breakdown = pd.concat(parts, ignore_index=True)
    save(breakdown, "dimension_breakdown.csv")

    pareto_sql = sql_results["06_loss_pareto"].rename(
        columns={
            "cumulative_loss_share": "cum_loss_share",
            "cumulative_transaction_share": "cum_transaction_share",
        }
    )
    save(pareto_sql, "loss_pareto.csv")
    save(sql_results["03_dimension_breakdown"], "product_summary.csv")
    save(sql_results["04_amount_band"], "amount_band_summary.csv")
    save(sql_results["05_email_device"], "email_device_summary.csv")
    save(sql_results["07_month_mix"], "month_mix.csv")

    candidates = select_rules(df)
    rule_backtest = backtest(df, candidates)
    capacity = rule_combinations(df, candidates)
    save(candidates, "rule_candidates.csv")
    save(rule_backtest, "rule_set_backtest.csv")
    capacity["test_fraud_transactions"] = int(df.loc[df.block_30d.isin([4, 5]), "isFraud"].sum())
    save(capacity, "rule_capacity_comparison.csv")

    mix = mix_rate_decomposition(df)
    pareto_frame = pareto(df)
    pareto_index = int((pareto_frame.cum_loss_share < 0.8).sum())
    pareto_80 = pareto_frame.iloc[: pareto_index + 1]
    summary = {
        "total_transactions": int(kpi["transactions"]),
        "fraud_transactions": int(kpi["frauds"]),
        "fraud_rate": float(kpi["fraud_rate"]),
        "transaction_amount": float(kpi["transaction_amount"]),
        "fraud_amount_approx": float(kpi["fraud_amount"]),
        "fraud_amount_rate": float(kpi["amount_fraud_rate"]),
        "fraud_amount_rate_bp": round(float(kpi["amount_fraud_rate"]) * 10000, 2),
        "field_missing_rates": field_missing_rates,
        "anomaly_days": len(anomalies),
        "relative_time_days": int(df.rel_day.max() - df.rel_day.min() + 1),
        "minimum_dimension_n": 500,
        "top_dimensions": breakdown.sort_values(["lift", "loss_share"], ascending=False)
        .head(8)
        .to_dict("records"),
        "mix": mix,
        "pareto_combinations_80pct": int((pareto_frame.cum_loss_share < 0.8).sum() + 1),
        "pareto_80pct_tx_share": float(pareto_80.n.sum() / len(df)) if len(df) else 0.0,
        "rule_candidates": len(candidates),
        "rule_capacity": capacity.to_dict("records"),
        "rule_precision_decay": rule_backtest.assign(
            precision_delta=rule_backtest.precision_test - rule_backtest.precision_discovery
        )
        .sort_values("precision_delta")
        .head(5)
        .to_dict("records")
        if len(rule_backtest)
        else [],
    }
    (OUTPUTS / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                key: summary[key]
                for key in [
                    "total_transactions",
                    "fraud_transactions",
                    "fraud_rate",
                    "fraud_amount_approx",
                    "rule_candidates",
                ]
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
