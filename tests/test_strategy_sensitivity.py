"""Unit and deliverable contract tests for fraud_da.strategy_sensitivity."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from fraud_da.rules import evaluate_queue, freeze_queue, select_rules
from fraud_da.strategy_sensitivity import (
    DEFAULT_COST_SCENARIOS,
    QUEUE_FEEDBACK_COLUMNS,
    QUEUE_SAMPLE_COLUMNS,
    SENSITIVITY_CAPACITIES,
    CostScenario,
    assign_holdout_periods,
    build_risk_ops_review_queue_sample,
    build_unified_sensitivity_table,
    evaluate_cost_benefit_grid,
    evaluate_strategy_capacities,
    evaluate_time_block_stability,
    prepare_holdout,
    render_sensitivity_report,
)
from fraud_da.transform import transform

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS_DIR = ROOT / "outputs"
REPORTS_DIR = ROOT / "reports"
ABS_PATH_PATTERN = re.compile(r"[A-Za-z]:\\|/Users/|/home/", re.IGNORECASE)


def _prepared_frame(sample: pd.DataFrame) -> pd.DataFrame:
    df = transform(sample)
    # Match test_rules.py discovery/holdout split so discovery has >= MIN_RULE_N support
    df["block_30d"] = df.index // 600
    df["rel_day"] = df.index // 20
    df["ProductCD"] = np.where(df.index % 2 == 0, "W", "C")
    discovery = df.block_30d.lt(4)
    df.loc[discovery, "isFraud"] = 0
    df.loc[discovery & df.ProductCD.eq("W"), "isFraud"] = (
        df.loc[discovery & df.ProductCD.eq("W")].index % 5 == 0
    ).astype(int)
    df.loc[discovery & df.ProductCD.eq("C"), "isFraud"] = (
        df.loc[discovery & df.ProductCD.eq("C")].index % 100 == 0
    ).astype(int)
    return df


def test_strategy_sensitivity_deterministic_and_monotonic(sample):
    df = _prepared_frame(sample)
    candidates = select_rules(df)
    frozen = freeze_queue(df, candidates)
    test = prepare_holdout(df)

    comp_a, ranked_a = evaluate_strategy_capacities(df, candidates, frozen)
    comp_b, _ = evaluate_strategy_capacities(df, candidates, frozen)
    pd.testing.assert_frame_equal(comp_a, comp_b)

    assert set(comp_a["strategy_id"]) == {
        "baseline_top_amount",
        "raw_rule_triggers",
        "marginal_dedup_stack",
    }
    assert tuple(sorted(comp_a["capacity"].unique())) == SENSITIVITY_CAPACITIES

    for _, group in comp_a.groupby("strategy_id"):
        ordered = group.sort_values("capacity")
        for col in (
            "n_reviewed",
            "fraud_count",
            "recall",
            "captured_fraud_amount_proxy",
            "amount_coverage",
        ):
            assert ordered[col].is_monotonic_increasing, col
        assert (ordered["precision_ci_low"] <= ordered["precision"] + 1e-12).all()
        assert (ordered["precision"] <= ordered["precision_ci_high"] + 1e-12).all()

    # Exact parity with fraud_da.rules.evaluate_queue on shared capacities (2% and 5%)
    legacy_cap, _ = evaluate_queue(df, frozen)
    strat_c = comp_a.loc[comp_a.strategy_id.eq("marginal_dedup_stack")].set_index("capacity")
    for cap in (0.02, 0.05):
        leg = legacy_cap.loc[legacy_cap.capacity.eq(cap)].iloc[0]
        cur = strat_c.loc[cap]
        assert int(cur["n_reviewed"]) == int(leg["n_reviewed"])
        assert int(cur["fraud_count"]) == int(leg["fraud_count"])
        assert cur["precision"] == pytest.approx(leg["precision"])
        assert cur["recall"] == pytest.approx(leg["recall"])
        assert cur["captured_fraud_amount_proxy"] == pytest.approx(leg["captured_fraud_amount"])
        assert cur["amount_coverage"] == pytest.approx(leg["amount_coverage"])

    # Period stability sums match holdout totals exactly
    stability = evaluate_time_block_stability(test, ranked_a, window_days=15)
    for (sid, cap), grp in stability.groupby(["strategy_id", "capacity"]):
        full_row = comp_a.loc[comp_a.strategy_id.eq(sid) & comp_a.capacity.eq(cap)].iloc[0]
        assert int(grp["n_reviewed"].sum()) == int(full_row["n_reviewed"])
        assert int(grp["fraud_count"].sum()) == int(full_row["fraud_count"])
        assert float(grp["captured_fraud_amount_proxy"].sum()) == pytest.approx(
            float(full_row["captured_fraud_amount_proxy"])
        )
        assert (grp["precision_ci_low"] <= grp["precision"] + 1e-12).all()
        assert (grp["precision"] <= grp["precision_ci_high"] + 1e-12).all()


def test_assign_holdout_periods_merges_short_tail():
    rel_days = pd.Series(np.arange(121, 183))  # 62 days (4 * 15 + 2 tail)
    periods = assign_holdout_periods(rel_days, window_days=15)
    assert list(periods.unique()) == ["P1", "P2", "P3", "P4"]
    counts = periods.value_counts().to_dict()
    assert counts == {"P1": 15, "P2": 15, "P3": 15, "P4": 17}


def test_cost_benefit_grid_surfaces_negative_net_value_regimes(sample):
    df = _prepared_frame(sample)
    candidates = select_rules(df)
    frozen = freeze_queue(df, candidates)
    comp, ranked = evaluate_strategy_capacities(df, candidates, frozen)

    scenarios = (
        CostScenario("low_cost", "Low Cost", 1.0, 0.0, 1.0),
        *DEFAULT_COST_SCENARIOS,
        CostScenario("extreme_friction", "Extreme Friction", 50.0, 100.0, 0.1),
    )
    grid = evaluate_cost_benefit_grid(comp, scenarios=scenarios)
    assert grid["is_negative_net_value"].any(), "Must surface negative-net-value failure regimes"
    assert (~grid["is_negative_net_value"]).any(), "Must include positive-net-value scenarios"

    # Exact accounting identity check
    expected_cost = (
        grid["n_reviewed"] * grid["manual_review_unit_cost"]
        + grid["false_positives"] * grid["false_positive_friction_cost"]
    )
    expected_net = grid["captured_fraud_amount_proxy"] * grid["loss_recovery_factor"] - expected_cost
    np.testing.assert_allclose(grid["total_operating_cost"], expected_cost)
    np.testing.assert_allclose(grid["net_value_proxy"], expected_net)

    # Queue sample schema + unified table + markdown report smoke check
    test = prepare_holdout(df)
    queue_sample = build_risk_ops_review_queue_sample(test, frozen, capacity=0.02, sample_size=50)
    assert list(queue_sample.columns) == list(QUEUE_SAMPLE_COLUMNS)
    assert "isFraud" not in queue_sample.columns
    for col in QUEUE_FEEDBACK_COLUMNS:
        assert queue_sample[col].eq("").all()

    stability = evaluate_time_block_stability(test, ranked, window_days=15)
    unified = build_unified_sensitivity_table(comp, grid, stability)
    assert set(unified["analysis_section"]) == {
        "strategy_capacity_comparison",
        "cost_benefit_sensitivity",
        "time_block_stability",
    }
    report = render_sensitivity_report(comp, grid, stability, queue_sample)
    assert "NEGATIVE NET VALUE" in report
    assert "Wilson CI" in report


def test_generated_deliverables_schema_numbers_and_no_abs_paths():
    sensitivity_csv = OUTPUTS_DIR / "rule_strategy_sensitivity.csv"
    queue_csv = OUTPUTS_DIR / "risk_ops_review_queue_sample.csv"
    report_md = REPORTS_DIR / "rule_strategy_sensitivity.md"

    for path in (sensitivity_csv, queue_csv, report_md):
        assert path.is_file(), f"Missing deliverable: {path.name}"
        text = path.read_text(encoding="utf-8")
        assert not ABS_PATH_PATTERN.search(text), f"Absolute path leak detected in {path.name}"

    sens = pd.read_csv(sensitivity_csv)
    assert set(sens["analysis_section"]) == {
        "strategy_capacity_comparison",
        "cost_benefit_sensitivity",
        "time_block_stability",
    }

    # Verify exact preservation of 2% Strategy C metrics from rule_capacity_comparison.csv
    legacy = pd.read_csv(OUTPUTS_DIR / "rule_capacity_comparison.csv")
    leg_2pct = legacy.loc[legacy.capacity.eq(0.02)].iloc[0]
    cur_2pct = sens.loc[
        sens.analysis_section.eq("strategy_capacity_comparison")
        & sens.strategy_id.eq("marginal_dedup_stack")
        & sens.capacity.eq(0.02)
    ].iloc[0]
    assert int(cur_2pct["n_reviewed"]) == int(leg_2pct["n_reviewed"]) == 3551
    assert int(cur_2pct["fraud_count"]) == int(leg_2pct["fraud_count"]) == 472
    assert cur_2pct["precision"] == pytest.approx(leg_2pct["precision"])
    assert cur_2pct["recall"] == pytest.approx(leg_2pct["recall"])
    assert cur_2pct["amount_coverage"] == pytest.approx(leg_2pct["amount_coverage"])

    cost_rows = sens.loc[sens.analysis_section.eq("cost_benefit_sensitivity")]
    assert cost_rows["is_negative_net_value"].astype(bool).any()

    queue = pd.read_csv(queue_csv, keep_default_na=False)
    assert list(queue.columns) == list(QUEUE_SAMPLE_COLUMNS)
    assert 50 <= len(queue) <= 100
    assert queue["TransactionID"].is_unique
    assert "isFraud" not in queue.columns
    for col in QUEUE_FEEDBACK_COLUMNS:
        assert queue[col].eq("").all(), f"Feedback column {col} must be blank"
