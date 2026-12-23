"""Cached dashboard helpers for interactive filtering."""

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st


def overview_point_layers(base, *, highlight: bool, colors, legend, tooltip):
    """Build overview point layers so only true anomaly days are marked as 超限异常点."""
    layers = []
    if not highlight:
        layers.append(
            base.transform_filter("datum.异常 !== true")
            .transform_calculate(图层='"常规交易日"')
            .mark_point(filled=True, size=26, opacity=0.65, stroke="#FFFFFF", strokeWidth=0.6)
            .encode(
                y="rate:Q",
                color=alt.Color("图层:N", scale=colors, legend=legend),
                tooltip=tooltip,
            )
        )
    layers.append(
        base.transform_filter("datum.异常 === true")
        .transform_calculate(图层='"超限异常点"')
        .mark_point(filled=True, size=60, stroke="#FFFFFF", strokeWidth=1.2)
        .encode(
            y="rate:Q",
            color=alt.Color("图层:N", scale=colors, legend=legend),
            tooltip=tooltip,
        )
    )
    return layers


def build_ai_report(summary, pareto, capacities, backtests, anomalies):
    """Build compact, strictly de-identified aggregate JSON for the AI assistant."""
    cap_2pct = capacities.loc[(capacities.capacity - 0.02).abs().idxmin()]
    monitoring = summary.get("monitoring", {})
    mix = summary.get("mix", {})

    pareto_target = int(summary.get("pareto_combinations_80pct", 15) or 15)
    pareto_rows = pareto.head(min(max(pareto_target, 1), 16))
    pareto_top = [
        {
            "product": "缺失" if pd.isna(row.ProductCD) else str(row.ProductCD),
            "card6": "缺失" if pd.isna(row.card6) else str(row.card6),
            "amount_band": "缺失" if pd.isna(row.amount_band) else str(row.amount_band),
            "n": int(row.n),
            "loss_approx": round(float(row.loss), 2),
            "cum_loss_share_pct": round(float(row.cum_loss_share) * 100, 2),
            "cum_tx_share_pct": round(float(row.cum_transaction_share) * 100, 2),
        }
        for row in pareto_rows.itertuples()
    ]

    rule_capacity_summary = [
        {
            "capacity_pct": round(float(row.capacity) * 100, 2),
            "rules_selected": int(row.rules_selected),
            "n_reviewed": int(row.n_reviewed),
            "fraud_count": int(row.fraud_count),
            "precision_pct": round(float(row.precision) * 100, 2),
            "recall_pct": round(float(row.recall) * 100, 2),
            "captured_fraud_amount": round(float(row.captured_fraud_amount), 2),
            "amount_coverage_pct": round(float(row.amount_coverage) * 100, 2),
            "normal_interference_pct": round(float(row.normal_interference) * 100, 2),
            "random_expected_frauds": round(float(row.random_expected_frauds), 2),
            "random_expected_amount_share_pct": round(float(row.random_expected_amount_share) * 100, 2),
        }
        for row in capacities.itertuples()
    ]

    decay_source = summary.get("rule_precision_decay")
    if decay_source is None:
        decay_df = (
            backtests.assign(precision_delta=backtests.precision_test - backtests.precision_discovery)
            .sort_values("precision_delta")
            .head(5)
        )
        decay_source = decay_df.to_dict("records")
    rule_precision_decay = [
        {
            "rule": f"{item['dimension']}={item['value']}",
            "n_discovery": int(item["n_discovery"]),
            "n_test": int(item["n_test"]),
            "precision_discovery_pct": round(float(item["precision_discovery"]) * 100, 2),
            "precision_test_pct": round(float(item["precision_test"]) * 100, 2),
            "precision_delta_pp": round(float(item["precision_delta"]) * 100, 2),
            "recall_test_pct": round(float(item["recall_test"]) * 100, 2),
            "amount_coverage_pct": round(float(item["amount_coverage"]) * 100, 2),
        }
        for item in decay_source
    ]

    mix_decomposition = {
        "method": mix.get("method"),
        "full_block_days": mix.get("full_block_days"),
        "complete_blocks": mix.get("complete_blocks", []),
        "first_block": mix.get("first_block"),
        "last_block": mix.get("last_block"),
        "first_rate_pct": round(float(mix["first_rate"]) * 100, 2) if "first_rate" in mix else None,
        "last_rate_pct": round(float(mix["last_rate"]) * 100, 2) if "last_rate" in mix else None,
        "total_change_pp": round(float(mix["total_change"]) * 100, 2) if "total_change" in mix else None,
        "structure_effect_pp": round(float(mix["structure_effect"]) * 100, 2)
        if "structure_effect" in mix
        else None,
        "rate_effect_pp": round(float(mix["rate_effect"]) * 100, 2) if "rate_effect" in mix else None,
        "blocks": [
            {
                "block_30d": int(b["block_30d"]),
                "days": int(b["days"]),
                "n": int(b["n"]),
                "fraud_rate_pct": round(float(b["fraud_rate"]) * 100, 2),
                "is_complete": bool(b["is_complete"]),
            }
            for b in mix.get("blocks", [])
        ],
        "transitions": [
            {
                "from_block": int(t["first_block"]),
                "to_block": int(t["last_block"]),
                "total_change_pp": round(float(t["total_change"]) * 100, 2),
                "structure_effect_pp": round(float(t["structure_effect"]) * 100, 2),
                "rate_effect_pp": round(float(t["rate_effect"]) * 100, 2),
            }
            for t in mix.get("trajectory", [])
        ],
        "by_product_first_vs_last": [
            {
                "product": str(d["product"]),
                "w0_pct": round(float(d["w0"]) * 100, 2),
                "w1_pct": round(float(d["w1"]) * 100, 2),
                "r0_pct": round(float(d["r0"]) * 100, 2),
                "r1_pct": round(float(d["r1"]) * 100, 2),
            }
            for d in mix.get("detail", [])
        ],
    }

    dimension_associations = [
        {
            "dimension": str(item["dimension"]),
            "groups": int(item["groups"]),
            "cramers_v": round(float(item["cramers_v"]), 4),
            "sparse_expected": bool(item["sparse_expected"]),
        }
        for item in summary.get("dimension_associations", [])[:6]
    ]
    top_dimensions = [
        {
            "dimension": str(item["dimension"]),
            "segment": str(item["segment"]),
            "n": int(item["n"]),
            "rate_pct": round(float(item["rate"]) * 100, 2),
            "lift": round(float(item["lift"]), 2),
            "loss_share_pct": round(float(item["loss_share"]) * 100, 2),
        }
        for item in summary.get("top_dimensions", [])[:8]
    ]

    top_anomaly_days = [
        {
            "rel_day": int(row.rel_day),
            "n": int(row.n),
            "frauds": int(row.frauds),
            "rate_pct": round(float(row.rate) * 100, 2),
            "upper_pct": round(float(row.upper) * 100, 2),
            "fraud_amount_approx": round(float(row.fraud_amount), 2),
            "rolling_anomaly": bool(row.rolling_anomaly),
        }
        for row in anomalies.sort_values("rate", ascending=False).head(8).itertuples()
    ]

    return {
        "summary": {
            "total_transactions": summary["total_transactions"],
            "fraud_rate_pct": round(summary["fraud_rate"] * 100, 2),
            "anomaly_days": summary["anomaly_days"],
            "baseline_rate_pct": round(monitoring["baseline_rate"] * 100, 2),
            "baseline_alerts": monitoring.get("adjusted", {}).get("baseline_alerts"),
            "after_baseline_alerts": monitoring.get("adjusted", {}).get("after_baseline_alerts"),
            "classic_anomaly_days": monitoring["classic"]["days"],
            "rolling_anomaly_days": monitoring.get("rolling", {}).get("days"),
            "dispersion_sigma_z": round(monitoring["sigma_z"], 2),
            "pareto_combinations_80pct": summary["pareto_combinations_80pct"],
            "pareto_80pct_tx_share_pct": round(summary["pareto_80pct_tx_share"] * 100, 2),
            "capacity_2pct_precision_pct": round(float(cap_2pct["precision"]) * 100, 2),
            "largest_rule_drop_pp": round(
                max(0.0, float((backtests.precision_discovery - backtests.precision_test).max()))
                * 100,
                2,
            ),
            "field_missing_rates": {
                key: round(float(value) * 100, 2)
                for key, value in summary["field_missing_rates"].items()
            },
            "time_basis": "TransactionDT 为相对秒数，时区与自然日期未知",
            "amount_basis": "欺诈交易 TransactionAmt 加总，仅为损失近似",
        },
        "pareto_80pct_top_combinations": pareto_top,
        "rule_capacity_summary": rule_capacity_summary,
        "rule_precision_decay": rule_precision_decay,
        "mix_decomposition": mix_decomposition,
        "dimension_associations": dimension_associations,
        "top_dimensions": top_dimensions,
        "top_anomaly_days": top_anomaly_days,
    }


@st.cache_data(show_spinner=False)
def threshold_options(values):
    counts = sorted({int(value) for value in values})
    if len(counts) <= 1:
        return counts, [500]
    candidates = counts[:-1]
    if len(candidates) > 8:
        indexes = np.linspace(0, len(candidates) - 1, 8, dtype=int)
        candidates = [candidates[index] for index in indexes]
    options = [500]
    for count in candidates:
        rounded = max(500, count + 1)
        if rounded < counts[-1]:
            options.append(rounded)
    return counts, sorted(set(options))


@st.cache_data(show_spinner=False)
def pareto_view(frame):
    result = frame.copy()
    card_labels = {
        "credit": "信用卡",
        "debit": "借记卡",
        "charge card": "签账卡",
        "debit or credit": "借贷合一卡",
    }
    result["组合"] = (
        result.ProductCD.fillna("缺失").astype(str)
        + " × "
        + result.card6.fillna("缺失").astype(str).map(lambda value: card_labels.get(value, value))
        + " × "
        + result.amount_band.fillna("缺失").astype(str)
    )
    result["rank"] = np.arange(1, len(result) + 1)
    result["累计近似损失"] = result.cum_loss_share
    return result


@st.cache_data(show_spinner=False)
def rule_dimensions(frame, dimension_labels):
    labels = dict(dimension_labels)
    return sorted(frame.dimension.unique(), key=lambda item: labels.get(item, item))
