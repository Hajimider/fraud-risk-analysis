import argparse
import hashlib
import json
import logging
import math
from pathlib import Path
from time import perf_counter

import pandas as pd

from fraud_da.breakdown import (
    DIMENSIONS,
    dimension_associations,
    dimension_breakdown,
    mix_rate_decomposition,
    product_stratified_check,
)
from fraud_da.config import COLUMNS, IEEE_DATA_DIR, OUTPUTS, ROOT
from fraud_da.db import run_sql_pipeline
from fraud_da.demo import DEMO_SEED, demo_transactions
from fraud_da.load import load_ieee
from fraud_da.monitoring import BASELINE_DAYS, daily_monitoring
from fraud_da.rules import (
    CAPACITIES,
    backtest,
    evaluate_queue,
    freeze_queue,
    review_policy,
    select_rules,
)
from fraud_da.stats import bh_fdr
from fraud_da.transform import BLOCK_DAYS, DISCOVERY_BLOCKS, transform

LOGGER = logging.getLogger(__name__)
MIN_DIMENSION_N = 500


def save(frame: pd.DataFrame, name: str, output: Path) -> None:
    if "TransactionID" in frame.columns:
        raise ValueError(f"分析产物不能包含 TransactionID：{name}")
    frame.to_csv(output / name, index=False)


def _json_ready(obj):
    if isinstance(obj, dict):
        return {key: _json_ready(value) for key, value in obj.items()}
    if isinstance(obj, list):
        return [_json_ready(value) for value in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def save_json(obj, name: str, output: Path):
    (output / name).write_text(
        json.dumps(_json_ready(obj), allow_nan=False, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def portable_path(path: Path) -> str:
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.name


def align_daily(sql, model):
    sql = sql.rename(columns={"transactions": "n", "fraud_rate": "rate", "rolling_7d_rate": "rolling7"})
    model = model.rename(columns={"n": "n_check", "frauds": "frauds_check"})
    extra = model.drop(columns=["rate", "rolling7", "fraud_amount"])
    daily = sql.merge(extra, on="rel_day", how="outer", validate="one_to_one", indicator=True)
    if (
        not daily._merge.eq("both").all()
        or not daily.n.eq(daily.n_check).all()
        or not daily.frauds.eq(daily.frauds_check).all()
    ):
        raise ValueError("PostgreSQL 与 Python 的相对日、交易笔数或欺诈笔数不一致")
    columns = [
        "rel_day", "n", "frauds", "rate", "fraud_amount", "rolling7",
        "in_baseline", "baseline_rate", "sigma_z", "rolling_sigma_z",
        "lower", "upper", "classic_lower", "classic_upper",
        "rolling_baseline_rate", "rolling_lower", "rolling_upper",
        "anomaly", "classic_anomaly", "rolling_anomaly",
    ]
    cleaned = daily.drop(columns=["_merge", "n_check", "frauds_check"])
    ordered = [column for column in columns if column in cleaned.columns]
    ordered.extend(column for column in cleaned.columns if column not in ordered)
    return cleaned.loc[:, ordered].sort_values("rel_day")


def monitoring_summary(daily):
    result = {
        "baseline_days": BASELINE_DAYS, "baseline_last_day": int(daily.loc[daily.in_baseline, "rel_day"].max()),
        "baseline_rate": float(daily.baseline_rate.iloc[0]), "sigma_z": float(daily.sigma_z.iloc[0]),
        "rolling_eligible_days": int(daily.rolling_baseline_rate.notna().sum()),
        "rolling_sigma_z_min": float(daily.rolling_sigma_z.min()),
        "rolling_sigma_z_max": float(daily.rolling_sigma_z.max()),
    }
    for method, flag, upper in (
        ("adjusted", "anomaly", "upper"), ("classic", "classic_anomaly", "classic_upper"),
        ("rolling", "rolling_anomaly", "rolling_upper"),
    ):
        result[method] = {
            "days": int(daily[flag].sum()),
            "high_days": int(daily.rate.gt(daily[upper]).sum()),
            "baseline_alerts": int((daily[flag] & daily.in_baseline).sum()),
            "after_baseline_alerts": int((daily[flag] & ~daily.in_baseline).sum()),
        }
    return result


def save_mix(sql_mix, mix, output):
    blocks = pd.DataFrame(mix["blocks"]).rename(
        columns={"n": "block_transactions", "fraud_rate": "block_fraud_rate"}
    )
    rows = []
    for step in mix["trajectory"]:
        for detail in step["detail"]:
            w0, w1, r0, r1 = (detail[k] for k in ("w0", "w1", "r0", "r1"))
            rows.append({
                "block_30d": step["last_block"], "ProductCD": detail["product"],
                "previous_complete_block": step["first_block"],
                "transition_total_change": step["total_change"],
                "transition_structure_effect": step["structure_effect"],
                "transition_rate_effect": step["rate_effect"],
                "product_structure_effect": (w1 - w0) * (r0 + r1) / 2,
                "product_rate_effect": (r1 - r0) * (w0 + w1) / 2,
            })
    monthly = sql_mix.merge(blocks, on="block_30d", validate="many_to_one")
    if rows:
        monthly = monthly.merge(pd.DataFrame(rows), on=["block_30d", "ProductCD"], how="outer",
                                validate="one_to_one")
    save(monthly, "month_mix.csv", output)


def run_analysis(data_dir: Path, output: Path, *, demo: bool = False) -> None:
    started = perf_counter()
    output.mkdir(parents=True, exist_ok=True)
    source, dq = {}, {}
    if demo:
        raw = demo_transactions()
        source.update(
            source="合成交易流", seed=DEMO_SEED, format="generated",
            sha256=hashlib.sha256(raw.to_csv(index=False).encode("utf-8")).hexdigest(),
            identity_join={"status": "not_applicable_synthetic", "match_rate": None},
        )
    else:
        raw = load_ieee(data_dir, metadata=source)
    field_missing = {key: float(raw[key].isna().mean()) for key in COLUMNS if key != "TransactionID"}
    df = transform(raw, dq=dq)
    del raw
    df["fraud_amount"] = df.TransactionAmt.fillna(0).where(df.isFraud.eq(1), 0)
    dq["identity_join"] = source["identity_join"]
    load_elapsed = perf_counter() - started

    sql_columns = ["rel_day", "block_30d", "isFraud", "TransactionAmt", "fraud_amount",
                   "ProductCD", "card6", "amount_band", "p_email_group", "DeviceType"]
    sql = run_sql_pipeline(df[sql_columns], ROOT / "sql")
    kpi = sql["01_kpi_overview"].iloc[0].to_dict()
    daily_model, anomalies = daily_monitoring(df)
    daily = align_daily(sql["02_daily_trend"], daily_model)
    save(daily, "daily_trend.csv", output)
    save(daily.loc[daily.anomaly].copy(), "anomaly_days.csv", output)
    monitoring = monitoring_summary(daily)

    parts = []
    for dimension in DIMENSIONS:
        part = dimension_breakdown(df, dimension, MIN_DIMENSION_N).rename(columns={dimension: "segment"})
        part["segment"] = part.segment.astype("string").fillna("缺失")
        part.insert(0, "dimension", dimension)
        parts.append(part)
    breakdown = pd.concat(parts, ignore_index=True)
    breakdown["p_adj_fdr"] = bh_fdr(breakdown.p_value)
    association = dimension_associations(df)
    stratified = product_stratified_check(df)
    addr = df.addr_missing.eq(1)
    is_c = df.ProductCD.eq("C").fillna(False)
    structure_check = {
        "c_share_of_addr_missing": float(is_c[addr].mean()) if addr.any() else None,
        "addr_missing_share_of_c": float(addr[is_c].mean()) if is_c.any() else None,
        "addr_missing_and_c": int((addr & is_c).sum()),
    }
    save(breakdown, "dimension_breakdown.csv", output)
    save(association, "dimension_associations.csv", output)
    save(stratified, "product_stratified_check.csv", output)

    pareto_frame = sql["06_loss_pareto"].rename(columns={
        "cumulative_loss_share": "cum_loss_share",
        "cumulative_transaction_share": "cum_transaction_share",
    })
    save(pareto_frame, "loss_pareto.csv", output)
    for key in ("03_dimension_breakdown", "04_amount_band", "05_email_device"):
        name = "product_summary" if key.startswith("03") else key[3:] + "_summary"
        save(sql[key], name + ".csv", output)
    mix = mix_rate_decomposition(df)
    save_mix(sql["07_month_mix"], mix, output)

    analysis_elapsed = perf_counter() - started - load_elapsed
    tick = perf_counter()
    candidates = select_rules(df)
    candidate_seconds = perf_counter() - tick
    tick = perf_counter()
    frozen = freeze_queue(df, candidates)
    freeze_seconds = perf_counter() - tick
    tick = perf_counter()
    rule_backtest = backtest(df, candidates)
    capacity, selected = evaluate_queue(df, frozen)
    evaluate_seconds = perf_counter() - tick
    save(candidates, "rule_candidates.csv", output)
    save(rule_backtest, "rule_set_backtest.csv", output)
    save(capacity, "rule_capacity_comparison.csv", output)
    save(selected, "rule_queue_selected.csv", output)
    save_json(review_policy(frozen), "review_rule_policy.json", output)

    reached = pareto_frame.loc[pareto_frame.cum_loss_share.ge(0.8)]
    cutoff = reached.iloc[0] if not reached.empty else None
    discovery = df.block_30d.lt(DISCOVERY_BLOCKS)
    periods = {}
    for label, part in (("discovery", df[discovery]), ("holdout", df[~discovery])):
        periods[label] = {
            "blocks": sorted(int(block) for block in part.block_30d.unique()),
            "days": int(part.rel_day.nunique()), "transactions": len(part),
            "fraud_rate": float(part.isFraud.mean()) if len(part) else None,
            "fraud_amount": float(part.fraud_amount.sum()),
        }
    amount_rate = float(kpi["amount_fraud_rate"] or 0.0)
    summary = {
        "source": source["source"], "is_demo": demo,
        "total_transactions": int(kpi["transactions"]), "fraud_transactions": int(kpi["frauds"]),
        "fraud_rate": float(kpi["fraud_rate"]), "transaction_amount": float(kpi["transaction_amount"] or 0),
        "fraud_amount_approx": float(kpi["fraud_amount"] or 0),
        "fraud_amount_rate": amount_rate, "fraud_amount_rate_bp": round(amount_rate * 10000, 2),
        "field_missing_rates": field_missing, "monitoring": monitoring, "anomaly_days": len(anomalies),
        "relative_time_days": int(df.rel_day.max() - df.rel_day.min() + 1),
        "minimum_dimension_n": MIN_DIMENSION_N,
        "dimension_associations": association.to_dict("records"), "structure_check": structure_check,
        "top_dimensions": breakdown.sort_values(["lift", "loss_share"], ascending=False).head(8).to_dict("records"),
        "mix": mix,
        "pareto_combinations_80pct": int(cutoff.name + 1) if cutoff is not None else 0,
        "pareto_80pct_tx_share": float(cutoff.cum_transaction_share) if cutoff is not None else 0.0,
        "periods": periods, "rule_candidates": len(candidates), "rule_queue_size": len(frozen),
        "rule_capacity": capacity.to_dict("records"),
        "rule_precision_decay": rule_backtest.assign(
            precision_delta=rule_backtest.precision_test - rule_backtest.precision_discovery
        ).sort_values("precision_delta").head(5).to_dict("records"),
    }
    save_json(summary, "summary.json", output)
    save_json({
        "data": source,
        "parameters": {
            "demo": demo, "data_dir": None if demo else portable_path(data_dir),
            "output_dir": portable_path(output), "block_days": BLOCK_DAYS,
            "discovery_blocks": DISCOVERY_BLOCKS, "baseline_days": BASELINE_DAYS,
            "capacity_rates": list(CAPACITIES),
        },
        "dq": dq,
        "timing_seconds": {
            "load_transform": round(load_elapsed, 4), "sql_and_statistics": round(analysis_elapsed, 4),
            "rule_candidates": round(candidate_seconds, 4), "freeze_queue": round(freeze_seconds, 4),
            "rule_evaluation": round(evaluate_seconds, 4), "total": round(perf_counter() - started, 4),
        },
    }, "run_metadata.json", output)
    LOGGER.info("完成：%s 笔，欺诈率 %.2f%%，%s 条冻结规则；目录 %s",
                len(df), summary["fraud_rate"] * 100, len(frozen), portable_path(output))


def main() -> None:
    parser = argparse.ArgumentParser(description="交易风控监控、归因与规则回测")
    parser.add_argument("--demo", action="store_true", help="使用可复现合成数据")
    parser.add_argument("--data-dir", type=Path, help="IEEE-CIS 输入目录")
    parser.add_argument("--output-dir", type=Path, help="聚合结果输出目录")
    args = parser.parse_args()
    output = (args.output_dir or (ROOT / "outputs_demo" if args.demo else OUTPUTS)).resolve()
    if args.demo and args.data_dir is not None:
        parser.error("--demo 和 --data-dir 不可同时使用")
    if args.demo and output == OUTPUTS.resolve():
        parser.error("--demo 的输出目录必须与真实结果目录不同")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    run_analysis((args.data_dir or IEEE_DATA_DIR).resolve(), output, demo=args.demo)


if __name__ == "__main__":
    main()
