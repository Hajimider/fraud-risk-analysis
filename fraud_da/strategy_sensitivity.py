"""Multi-capacity rule strategy sensitivity, stability, and cost-benefit analytics."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .rules import _amount, _rule_masks, daily_review, rank_daily_hits
from .stats import wilson_interval
from .transform import DISCOVERY_BLOCKS

SENSITIVITY_CAPACITIES: tuple[float, ...] = (0.005, 0.01, 0.02, 0.05)

STRATEGY_LABELS: dict[str, str] = {
    "baseline_top_amount": "Baseline A: Top-Amount Simple Rule",
    "raw_rule_triggers": "Strategy B: Raw Un-Deduplicated Rule Triggers",
    "marginal_dedup_stack": "Strategy C: Marginal-Deduplicated Rule Stack",
}

QUEUE_FEEDBACK_COLUMNS: tuple[str, ...] = (
    "analyst_verdict",
    "confirmed_fraud_flag",
    "customer_complaint_flag",
    "disposition_notes",
)

QUEUE_SAMPLE_COLUMNS: tuple[str, ...] = (
    "TransactionID",
    "rel_day",
    "queue_position",
    "transaction_amt_proxy",
    "primary_rule_priority",
    "triggered_rules",
    "priority_tier",
    "recommended_action",
    *QUEUE_FEEDBACK_COLUMNS,
)


@dataclass(frozen=True)
class CostScenario:
    scenario_id: str
    scenario_label: str
    manual_review_unit_cost: float
    false_positive_friction_cost: float
    loss_recovery_factor: float


DEFAULT_COST_SCENARIOS: tuple[CostScenario, ...] = (
    CostScenario(
        scenario_id="optimistic_low_friction",
        scenario_label="Optimistic / Low Friction",
        manual_review_unit_cost=4.0,
        false_positive_friction_cost=5.0,
        loss_recovery_factor=0.70,
    ),
    CostScenario(
        scenario_id="moderate_case",
        scenario_label="Moderate / Selective Review",
        manual_review_unit_cost=6.0,
        false_positive_friction_cost=10.0,
        loss_recovery_factor=0.55,
    ),
    CostScenario(
        scenario_id="base_case",
        scenario_label="Base Case (Standard Ops + Friction)",
        manual_review_unit_cost=8.0,
        false_positive_friction_cost=12.0,
        loss_recovery_factor=0.50,
    ),
    CostScenario(
        scenario_id="high_friction_conservative",
        scenario_label="Conservative / High Friction",
        manual_review_unit_cost=12.0,
        false_positive_friction_cost=25.0,
        loss_recovery_factor=0.40,
    ),
    CostScenario(
        scenario_id="stress_low_recovery",
        scenario_label="Stress / High FP Friction & Low Recovery",
        manual_review_unit_cost=15.0,
        false_positive_friction_cost=40.0,
        loss_recovery_factor=0.30,
    ),
)


def _rate(numerator: float, denominator: float) -> float:
    return float(numerator / denominator) if denominator else 0.0


def _wilson_scalar(frauds: int, n: int) -> tuple[float, float]:
    if n <= 0:
        return 0.0, 0.0
    lo, hi = wilson_interval(np.array([frauds], dtype=float), np.array([n], dtype=float))
    return float(lo[0]), float(hi[0])


def prepare_holdout(df: pd.DataFrame) -> pd.DataFrame:
    """Return the holdout slice (block_30d >= DISCOVERY_BLOCKS) with rel_day guaranteed."""
    test = df.loc[df.block_30d.ge(DISCOVERY_BLOCKS)].copy()
    if "rel_day" not in test.columns:
        test["rel_day"] = (pd.to_numeric(test.TransactionDT, errors="coerce") // 86400).astype(int)
    return test


def rank_top_amount_baseline(test: pd.DataFrame) -> pd.DataFrame:
    """Baseline A: rank all holdout transactions daily by TransactionAmt DESC, TransactionID ASC."""
    columns = ["TransactionID", "rel_day", "block_30d", "isFraud", "TransactionAmt"]
    return (
        test.loc[:, columns]
        .assign(priority=1)
        .sort_values(
            ["rel_day", "priority", "TransactionAmt", "TransactionID"],
            ascending=[True, True, False, True],
            na_position="last",
        )
    )


def build_raw_rule_queue(candidates: pd.DataFrame) -> list[dict]:
    """Strategy B: raw discovery candidates in discovery exposure order without deduplication."""
    ordered = candidates.sort_values(
        ["fraud_amount_discovery", "dimension", "value"],
        ascending=[False, True, True],
    )
    return [
        {"priority": idx + 1, **record}
        for idx, record in enumerate(ordered.to_dict("records"))
    ]


def evaluate_strategy_capacities(
    df: pd.DataFrame,
    candidates: pd.DataFrame,
    frozen_queue: list[dict],
    capacities: tuple[float, ...] = SENSITIVITY_CAPACITIES,
) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    """Compare Baseline A, Strategy B, and Strategy C across multiple daily review capacities."""
    test = prepare_holdout(df)
    fraud_amount = _amount(test)
    total_tx = len(test)
    total_frauds = int(test.isFraud.sum())
    total_amount = float(fraud_amount.sum())
    base_fraud_rate = _rate(total_frauds, total_tx)
    daily_n = test.groupby("rel_day").size()

    raw_queue = build_raw_rule_queue(candidates)
    ranked_by_strategy: dict[str, pd.DataFrame] = {
        "baseline_top_amount": rank_top_amount_baseline(test),
        "raw_rule_triggers": rank_daily_hits(test, raw_queue),
        "marginal_dedup_stack": rank_daily_hits(test, frozen_queue),
    }
    rules_count = {
        "baseline_top_amount": 1,
        "raw_rule_triggers": len(raw_queue),
        "marginal_dedup_stack": len(frozen_queue),
    }

    rows: list[dict] = []
    for strategy_id in ("baseline_top_amount", "raw_rule_triggers", "marginal_dedup_stack"):
        hits = ranked_by_strategy[strategy_id]
        for cap in capacities:
            reviewed = daily_review(hits, daily_n, cap)
            n_reviewed = len(reviewed)
            frauds = int(reviewed.isFraud.sum())
            false_positives = n_reviewed - frauds
            captured_amount = float(_amount(reviewed).sum())
            precision = _rate(frauds, n_reviewed)
            ci_low, ci_high = _wilson_scalar(frauds, n_reviewed)
            rows.append(
                {
                    "strategy_id": strategy_id,
                    "strategy_name": STRATEGY_LABELS[strategy_id],
                    "capacity": float(cap),
                    "rules_selected": int(rules_count[strategy_id]),
                    "n_test_transactions": total_tx,
                    "n_test_frauds": total_frauds,
                    "test_fraud_amount_proxy": total_amount,
                    "n_hit": len(hits),
                    "capacity_slots": int(np.ceil(daily_n * cap).sum()),
                    "n_reviewed": n_reviewed,
                    "review_rate": _rate(n_reviewed, total_tx),
                    "fraud_count": frauds,
                    "false_positives": false_positives,
                    "precision": precision,
                    "precision_ci_low": ci_low,
                    "precision_ci_high": ci_high,
                    "false_positive_rate_in_queue": _rate(false_positives, n_reviewed),
                    "recall": _rate(frauds, total_frauds),
                    "captured_fraud_amount_proxy": captured_amount,
                    "amount_coverage": _rate(captured_amount, total_amount),
                    "normal_interference": _rate(false_positives, total_tx - total_frauds),
                    "lift_vs_holdout_base": _rate(precision, base_fraud_rate),
                    "avg_captured_exposure_per_review": _rate(captured_amount, n_reviewed),
                }
            )
    return pd.DataFrame(rows), ranked_by_strategy


def assign_holdout_periods(rel_day: pd.Series, window_days: int = 15) -> pd.Series:
    """Partition holdout rel_day into balanced consecutive windows, merging short tails."""
    if rel_day.empty:
        return pd.Series(dtype="string", index=rel_day.index)
    days = rel_day.astype(int)
    min_day = int(days.min())
    max_day = int(days.max())
    raw_idx = (days - min_day) // window_days
    n_periods = int(raw_idx.max()) + 1
    if n_periods >= 2:
        last_window_days = max_day - (min_day + (n_periods - 1) * window_days) + 1
        if last_window_days < max(1, window_days // 2):
            raw_idx = raw_idx.clip(upper=n_periods - 2)
    return ("P" + (raw_idx + 1).astype(str)).astype("string")


def evaluate_time_block_stability(
    test: pd.DataFrame,
    ranked_by_strategy: dict[str, pd.DataFrame],
    capacities: tuple[float, ...] = SENSITIVITY_CAPACITIES,
    window_days: int = 15,
) -> pd.DataFrame:
    """Evaluate precision, recall, alert volume, exposure coverage, and Wilson 95% CIs by period."""
    test_with_period = test.assign(
        period_id=assign_holdout_periods(test.rel_day, window_days=window_days),
        _fraud_amount=_amount(test),
    )
    day_to_period = (
        test_with_period[["rel_day", "period_id"]]
        .drop_duplicates()
        .set_index("rel_day")["period_id"]
    )
    daily_n = test_with_period.groupby("rel_day").size()

    period_totals = (
        test_with_period.groupby("period_id", sort=True)
        .agg(
            rel_day_start=("rel_day", "min"),
            rel_day_end=("rel_day", "max"),
            n_days=("rel_day", "nunique"),
            n_period_transactions=("isFraud", "size"),
            n_period_frauds=("isFraud", "sum"),
            period_fraud_amount_proxy=("_fraud_amount", "sum"),
        )
        .reset_index()
    )

    rows: list[dict] = []
    for strategy_id in ("baseline_top_amount", "raw_rule_triggers", "marginal_dedup_stack"):
        hits = ranked_by_strategy[strategy_id]
        for cap in capacities:
            reviewed = daily_review(hits, daily_n, cap)
            reviewed = reviewed.assign(
                period_id=reviewed.rel_day.map(day_to_period),
                _fraud_amount=_amount(reviewed),
            )
            grouped = reviewed.groupby("period_id", sort=False).agg(
                n_reviewed=("isFraud", "size"),
                fraud_count=("isFraud", "sum"),
                captured_fraud_amount_proxy=("_fraud_amount", "sum"),
            )
            for p in period_totals.itertuples(index=False):
                if p.period_id in grouped.index:
                    rec = grouped.loc[p.period_id]
                    n_rev = int(rec["n_reviewed"])
                    frauds = int(rec["fraud_count"])
                    captured = float(rec["captured_fraud_amount_proxy"])
                else:
                    n_rev, frauds, captured = 0, 0, 0.0
                false_positives = n_rev - frauds
                precision = _rate(frauds, n_rev)
                ci_low, ci_high = _wilson_scalar(frauds, n_rev)
                period_base_rate = _rate(int(p.n_period_frauds), int(p.n_period_transactions))
                rows.append(
                    {
                        "strategy_id": strategy_id,
                        "strategy_name": STRATEGY_LABELS[strategy_id],
                        "capacity": float(cap),
                        "period_id": str(p.period_id),
                        "rel_day_start": int(p.rel_day_start),
                        "rel_day_end": int(p.rel_day_end),
                        "n_days": int(p.n_days),
                        "n_test_transactions": int(p.n_period_transactions),
                        "n_test_frauds": int(p.n_period_frauds),
                        "test_fraud_amount_proxy": float(p.period_fraud_amount_proxy),
                        "n_reviewed": n_rev,
                        "review_rate": _rate(n_rev, int(p.n_period_transactions)),
                        "fraud_count": frauds,
                        "false_positives": false_positives,
                        "precision": precision,
                        "precision_ci_low": ci_low,
                        "precision_ci_high": ci_high,
                        "false_positive_rate_in_queue": _rate(false_positives, n_rev),
                        "recall": _rate(frauds, int(p.n_period_frauds)),
                        "captured_fraud_amount_proxy": captured,
                        "amount_coverage": _rate(captured, float(p.period_fraud_amount_proxy)),
                        "normal_interference": _rate(
                            false_positives,
                            int(p.n_period_transactions) - int(p.n_period_frauds),
                        ),
                        "lift_vs_holdout_base": _rate(precision, period_base_rate),
                    }
                )
    return pd.DataFrame(rows)


def evaluate_cost_benefit_grid(
    strategy_comparison: pd.DataFrame,
    scenarios: tuple[CostScenario, ...] = DEFAULT_COST_SCENARIOS,
) -> pd.DataFrame:
    """Evaluate net value proxy and ROI across explicit cost and recovery assumptions."""
    rows: list[dict] = []
    for row in strategy_comparison.itertuples(index=False):
        n_rev = int(row.n_reviewed)
        frauds = int(row.fraud_count)
        false_positives = int(row.false_positives)
        captured = float(row.captured_fraud_amount_proxy)
        for scenario in scenarios:
            gross_recovered = captured * scenario.loss_recovery_factor
            manual_cost = n_rev * scenario.manual_review_unit_cost
            fp_cost = false_positives * scenario.false_positive_friction_cost
            total_cost = manual_cost + fp_cost
            net_value = gross_recovered - total_cost
            roi = _rate(net_value, total_cost)
            break_even_recovery = float(total_cost / captured) if captured > 0 else float("nan")
            rows.append(
                {
                    "strategy_id": row.strategy_id,
                    "strategy_name": row.strategy_name,
                    "capacity": float(row.capacity),
                    "scenario_id": scenario.scenario_id,
                    "scenario_label": scenario.scenario_label,
                    "manual_review_unit_cost": float(scenario.manual_review_unit_cost),
                    "false_positive_friction_cost": float(scenario.false_positive_friction_cost),
                    "loss_recovery_factor": float(scenario.loss_recovery_factor),
                    "n_reviewed": n_rev,
                    "fraud_count": frauds,
                    "false_positives": false_positives,
                    "precision": float(row.precision),
                    "recall": float(row.recall),
                    "captured_fraud_amount_proxy": captured,
                    "amount_coverage": float(row.amount_coverage),
                    "gross_recovered_proxy": gross_recovered,
                    "manual_review_cost": manual_cost,
                    "false_positive_cost": fp_cost,
                    "total_operating_cost": total_cost,
                    "net_value_proxy": net_value,
                    "roi_proxy": roi,
                    "break_even_recovery_factor": break_even_recovery,
                    "is_negative_net_value": bool(net_value < 0.0),
                }
            )
    return pd.DataFrame(rows)


def build_unified_sensitivity_table(
    comparison_df: pd.DataFrame,
    cost_grid_df: pd.DataFrame,
    stability_df: pd.DataFrame,
) -> pd.DataFrame:
    """Combine comparison, cost-benefit grid, and time-block stability into one structured CSV."""
    comp = comparison_df.assign(
        analysis_section="strategy_capacity_comparison",
        period_id="ALL_HOLDOUT",
        scenario_id="NONE",
    )
    cost = cost_grid_df.assign(
        analysis_section="cost_benefit_sensitivity",
        period_id="ALL_HOLDOUT",
    )
    stab = stability_df.assign(
        analysis_section="time_block_stability",
        scenario_id="NONE",
    )
    combined = pd.concat([comp, cost, stab], ignore_index=True, sort=False)
    leading = [
        "analysis_section",
        "strategy_id",
        "strategy_name",
        "capacity",
        "period_id",
        "rel_day_start",
        "rel_day_end",
        "n_days",
        "scenario_id",
        "scenario_label",
        "manual_review_unit_cost",
        "false_positive_friction_cost",
        "loss_recovery_factor",
        "rules_selected",
        "n_test_transactions",
        "n_test_frauds",
        "test_fraud_amount_proxy",
        "n_hit",
        "capacity_slots",
        "n_reviewed",
        "review_rate",
        "fraud_count",
        "false_positives",
        "precision",
        "precision_ci_low",
        "precision_ci_high",
        "false_positive_rate_in_queue",
        "recall",
        "captured_fraud_amount_proxy",
        "amount_coverage",
        "normal_interference",
        "lift_vs_holdout_base",
        "avg_captured_exposure_per_review",
        "gross_recovered_proxy",
        "manual_review_cost",
        "false_positive_cost",
        "total_operating_cost",
        "net_value_proxy",
        "roi_proxy",
        "break_even_recovery_factor",
        "is_negative_net_value",
    ]
    ordered = [c for c in leading if c in combined.columns]
    ordered.extend(c for c in combined.columns if c not in ordered)
    return combined.loc[:, ordered]


def _rule_label(rule: dict) -> str:
    return f"R{int(rule['priority']):02d}:{rule['dimension']}={rule['value']}"


def _assign_tier_and_action(priority: int, amount: float) -> tuple[str, str]:
    if priority <= 2 or (np.isfinite(amount) and amount >= 500.0):
        return (
            "P1_CRITICAL",
            "Hold & Step-Up Verification + Senior Analyst Review",
        )
    if priority <= 5:
        return (
            "P2_HIGH",
            "Queue for Manual Risk-Ops Review (SLA 4h)",
        )
    return (
        "P3_STANDARD",
        "Batch Analyst Review / Passive Monitoring",
    )


def build_risk_ops_review_queue_sample(
    test: pd.DataFrame,
    frozen_queue: list[dict],
    *,
    capacity: float = 0.02,
    sample_size: int = 80,
) -> pd.DataFrame:
    """Build a deterministic actionable Risk-Ops review queue sample with blank feedback columns."""
    daily_n = test.groupby("rel_day").size()
    hits = rank_daily_hits(test, frozen_queue)
    reviewed = daily_review(hits, daily_n, capacity).copy()
    if reviewed.empty:
        return pd.DataFrame(columns=list(QUEUE_SAMPLE_COLUMNS))

    reviewed["queue_position"] = reviewed.groupby("rel_day").cumcount() + 1
    # Select the most recent holdout days in operational queue order.
    sample = (
        reviewed.sort_values(["rel_day", "queue_position"], ascending=[False, True])
        .head(sample_size)
        .copy()
    )

    sample_features = test.set_index("TransactionID").loc[sample["TransactionID"]].reset_index()
    masks = _rule_masks(sample_features, frozen_queue)
    labels = [_rule_label(rule) for rule in frozen_queue]

    triggered_list: list[str] = []
    tiers: list[str] = []
    actions: list[str] = []
    for row_idx, row in enumerate(sample.itertuples(index=False)):
        matched_labels = [labels[rule_idx] for rule_idx, mask in enumerate(masks) if mask[row_idx]]
        triggered_list.append("; ".join(matched_labels))
        amt = float(row.TransactionAmt) if pd.notna(row.TransactionAmt) else float("nan")
        tier, action = _assign_tier_and_action(int(row.priority), amt)
        tiers.append(tier)
        actions.append(action)

    out = pd.DataFrame(
        {
            "TransactionID": sample["TransactionID"].to_numpy(),
            "rel_day": sample["rel_day"].astype(int).to_numpy(),
            "queue_position": sample["queue_position"].astype(int).to_numpy(),
            "transaction_amt_proxy": sample["TransactionAmt"].to_numpy(),
            "primary_rule_priority": sample["priority"].astype(int).to_numpy(),
            "triggered_rules": triggered_list,
            "priority_tier": tiers,
            "recommended_action": actions,
            "analyst_verdict": "",
            "confirmed_fraud_flag": "",
            "customer_complaint_flag": "",
            "disposition_notes": "",
        }
    )
    return out.loc[:, list(QUEUE_SAMPLE_COLUMNS)]


def render_sensitivity_report(
    comparison_df: pd.DataFrame,
    cost_grid_df: pd.DataFrame,
    stability_df: pd.DataFrame,
    queue_sample_df: pd.DataFrame,
) -> str:
    """Render a concise, decision-grade Markdown report with exact computed tables."""
    strat_c_2pct = comparison_df.loc[
        comparison_df.strategy_id.eq("marginal_dedup_stack") & comparison_df.capacity.eq(0.02)
    ].iloc[0]

    lines: list[str] = [
        "# Fraud Rule Strategy Sensitivity, Stability & Cost-Benefit Analysis",
        "",
        "> **Scope & Honest Limitations**",
        (
            "> - **Offline public benchmark**: All metrics are computed deterministically on the "
            f"IEEE-CIS holdout window (`block_30d >= {DISCOVERY_BLOCKS}`, "
            f"{int(strat_c_2pct.n_test_transactions):,} transactions, "
            f"{int(strat_c_2pct.n_test_frauds):,} fraud events, "
            f"${float(strat_c_2pct.test_fraud_amount_proxy):,.2f} total fraud exposure proxy)."
        ),
        (
            "> - **Exposure proxy, not net chargeback loss**: `TransactionAmt` represents gross "
            "transaction amount exposure rather than realized net chargeback loss, dispute "
            "recovery, or interchange fees."
        ),
        (
            f"> - **Low-precision operational reality**: At 2.0% daily review capacity, Strategy C "
            f"achieves **{strat_c_2pct.precision * 100:.2f}% precision** "
            f"(95% Wilson CI: [{strat_c_2pct.precision_ci_low * 100:.2f}%, "
            f"{strat_c_2pct.precision_ci_high * 100:.2f}%]), meaning "
            f"**{strat_c_2pct.false_positive_rate_in_queue * 100:.2f}% of manual reviews are "
            f"false positives** ({int(strat_c_2pct.false_positives):,} of "
            f"{int(strat_c_2pct.n_reviewed):,} alerts). "
            "Rule-only queues are therefore highly sensitive to review labor cost and customer "
            "friction."
        ),
        "",
        "## 1. Multi-Capacity & Multi-Strategy Comparison",
        "",
        "| Strategy | Daily Cap | Reviewed | True Frauds | False Positives | Precision (95% Wilson CI) | Recall | Exposure Coverage | Captured Exposure Proxy ($) | Normal Interference |",
        "| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |",
    ]
    for r in comparison_df.itertuples(index=False):
        ci_str = (
            f"{r.precision * 100:.2f}% "
            f"[{r.precision_ci_low * 100:.2f}%, {r.precision_ci_high * 100:.2f}%]"
        )
        lines.append(
            f"| {r.strategy_name} | {r.capacity * 100:.1f}% | {int(r.n_reviewed):,} | "
            f"{int(r.fraud_count):,} | {int(r.false_positives):,} | {ci_str} | "
            f"{r.recall * 100:.2f}% | {r.amount_coverage * 100:.2f}% | "
            f"{r.captured_fraud_amount_proxy:,.2f} | {r.normal_interference * 100:.2f}% |"
        )

    lines.extend(
        [
            "",
            "## 2. Time-Block Stability Analysis (Strategy C: Marginal-Deduplicated Stack)",
            "",
            (
                "Holdout days are partitioned into balanced 15-day windows (with the 2-day tail "
                "merged into the final window) to expose period-to-period precision and coverage "
                "variance."
            ),
            "",
            "| Daily Cap | Period | Rel Days | Period Txs | Reviewed | True Frauds | Precision (95% Wilson CI) | Recall | Exposure Coverage |",
            "| ---: | --- | --- | ---: | ---: | ---: | --- | ---: | ---: |",
        ]
    )
    strat_c_stab = stability_df.loc[stability_df.strategy_id.eq("marginal_dedup_stack")]
    for r in strat_c_stab.itertuples(index=False):
        ci_str = (
            f"{r.precision * 100:.2f}% "
            f"[{r.precision_ci_low * 100:.2f}%, {r.precision_ci_high * 100:.2f}%]"
        )
        lines.append(
            f"| {r.capacity * 100:.1f}% | {r.period_id} | {int(r.rel_day_start)}-{int(r.rel_day_end)} "
            f"({int(r.n_days)}d) | {int(r.n_test_transactions):,} | {int(r.n_reviewed):,} | "
            f"{int(r.fraud_count):,} | {ci_str} | {r.recall * 100:.2f}% | "
            f"{r.amount_coverage * 100:.2f}% |"
        )

    lines.extend(
        [
            "",
            "## 3. Cost-Benefit Sensitivity Grid & Negative-Net-Value Failure Regimes",
            "",
            (
                "Economic proxy formula: `net_value_proxy = captured_fraud_amount_proxy * "
                "loss_recovery_factor - (n_reviewed * manual_review_unit_cost + "
                "false_positives * false_positive_friction_cost)`."
            ),
            "",
            "### Strategy C (Marginal-Deduplicated Rule Stack) Across Scenarios & Capacities",
            "",
            "| Scenario | Unit Review ($) | FP Friction ($) | Recovery Factor | Daily Cap | Gross Recovered Proxy ($) | Total Cost ($) | Net Value Proxy ($) | ROI Proxy | Break-Even Recovery | Regime |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
        ]
    )
    strat_c_cost = cost_grid_df.loc[cost_grid_df.strategy_id.eq("marginal_dedup_stack")]
    for r in strat_c_cost.itertuples(index=False):
        regime = "**NEGATIVE NET VALUE**" if r.is_negative_net_value else "Positive"
        be_str = (
            f"{r.break_even_recovery_factor * 100:.1f}%"
            if np.isfinite(r.break_even_recovery_factor)
            else "N/A"
        )
        lines.append(
            f"| {r.scenario_label} | {r.manual_review_unit_cost:.2f} | "
            f"{r.false_positive_friction_cost:.2f} | {r.loss_recovery_factor * 100:.0f}% | "
            f"{r.capacity * 100:.1f}% | {r.gross_recovered_proxy:,.2f} | "
            f"{r.total_operating_cost:,.2f} | {r.net_value_proxy:,.2f} | "
            f"{r.roi_proxy * 100:.1f}% | {be_str} | {regime} |"
        )

    lines.extend(
        [
            "",
            "### Cross-Strategy Net Value Proxy at 2.0% Daily Capacity",
            "",
            "| Scenario | Baseline A: Top-Amount ($) | Strategy B: Raw Rules ($) | Strategy C: Marginal-Dedup ($) |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    cap2_cost = cost_grid_df.loc[cost_grid_df.capacity.eq(0.02)]
    pivot = cap2_cost.pivot(index="scenario_id", columns="strategy_id", values="net_value_proxy")
    labels_by_id = dict(zip(cap2_cost.scenario_id, cap2_cost.scenario_label, strict=False))
    for scenario in DEFAULT_COST_SCENARIOS:
        sid = scenario.scenario_id
        if sid in pivot.index:
            lines.append(
                f"| {labels_by_id[sid]} | "
                f"{pivot.loc[sid, 'baseline_top_amount']:,.2f} | "
                f"{pivot.loc[sid, 'raw_rule_triggers']:,.2f} | "
                f"{pivot.loc[sid, 'marginal_dedup_stack']:,.2f} |"
            )

    tier_counts = queue_sample_df["priority_tier"].value_counts().to_dict()
    lines.extend(
        [
            "",
            "## 4. Risk-Ops Review Queue Operational Handoff",
            "",
            (
                f"- Deliverable: `outputs/risk_ops_review_queue_sample.csv` ({len(queue_sample_df)} "
                "rows sampled deterministically from the latest holdout days under Strategy C at "
                "2.0% daily capacity)."
            ),
            (
                "- Tier distribution in sample: "
                + ", ".join(f"`{k}`={v}" for k, v in sorted(tier_counts.items()))
                + "."
            ),
            (
                "- Includes blank downstream disposition columns (`analyst_verdict`, "
                "`confirmed_fraud_flag`, `customer_complaint_flag`, `disposition_notes`) so "
                "Risk-Ops analysts can close the feedback loop and calibrate true false-positive "
                "friction and chargeback recovery rates in production."
            ),
            "",
        ]
    )
    return "\n".join(lines)
