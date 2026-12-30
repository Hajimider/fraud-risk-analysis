"""Generate multi-capacity rule strategy sensitivity, stability, and Risk-Ops queue deliverables."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fraud_da.config import IEEE_DATA_DIR, OUTPUTS
from fraud_da.demo import demo_transactions
from fraud_da.load import load_ieee
from fraud_da.rules import freeze_queue, select_rules
from fraud_da.strategy_sensitivity import (
    DEFAULT_COST_SCENARIOS,
    SENSITIVITY_CAPACITIES,
    build_risk_ops_review_queue_sample,
    build_unified_sensitivity_table,
    evaluate_cost_benefit_grid,
    evaluate_strategy_capacities,
    evaluate_time_block_stability,
    prepare_holdout,
    render_sensitivity_report,
)
from fraud_da.transform import transform

LOGGER = logging.getLogger(__name__)
REPORTS_DIR = ROOT / "reports"


def run_strategy_sensitivity(
    data_dir: Path,
    output_dir: Path,
    report_path: Path,
    *,
    demo: bool = False,
    sample_size: int = 80,
) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    raw = demo_transactions() if demo else load_ieee(data_dir)
    df = transform(raw)
    del raw

    candidates = select_rules(df)
    frozen_queue = freeze_queue(df, candidates)
    test = prepare_holdout(df)

    comparison_df, ranked_by_strategy = evaluate_strategy_capacities(
        df, candidates, frozen_queue, capacities=SENSITIVITY_CAPACITIES
    )
    stability_df = evaluate_time_block_stability(
        test, ranked_by_strategy, capacities=SENSITIVITY_CAPACITIES
    )
    cost_grid_df = evaluate_cost_benefit_grid(comparison_df, scenarios=DEFAULT_COST_SCENARIOS)
    unified_df = build_unified_sensitivity_table(comparison_df, cost_grid_df, stability_df)
    queue_sample_df = build_risk_ops_review_queue_sample(
        test, frozen_queue, capacity=0.02, sample_size=sample_size
    )
    report_md = render_sensitivity_report(
        comparison_df, cost_grid_df, stability_df, queue_sample_df
    )

    sensitivity_csv = output_dir / "rule_strategy_sensitivity.csv"
    queue_csv = output_dir / "risk_ops_review_queue_sample.csv"
    unified_df.to_csv(sensitivity_csv, index=False)
    queue_sample_df.to_csv(queue_csv, index=False)
    report_path.write_text(report_md, encoding="utf-8")

    LOGGER.info(
        "Wrote %s (%d rows), %s (%d rows), and %s",
        sensitivity_csv.name,
        len(unified_df),
        queue_csv.name,
        len(queue_sample_df),
        report_path.name,
    )
    return {
        "sensitivity_csv": sensitivity_csv,
        "queue_csv": queue_csv,
        "report_md": report_path,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run multi-capacity rule strategy sensitivity and Risk-Ops queue export"
    )
    parser.add_argument("--demo", action="store_true", help="Use synthetic demo dataset")
    parser.add_argument("--data-dir", type=Path, help="IEEE-CIS input directory")
    parser.add_argument("--output-dir", type=Path, help="Output directory for CSV deliverables")
    parser.add_argument("--report-path", type=Path, help="Output path for Markdown report")
    parser.add_argument("--sample-size", type=int, default=80, help="Risk-Ops queue sample size")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    data_dir = (args.data_dir or IEEE_DATA_DIR).resolve()
    output_dir = (args.output_dir or (ROOT / "outputs_demo" if args.demo else OUTPUTS)).resolve()
    report_path = (
        args.report_path
        or (REPORTS_DIR / ("rule_strategy_sensitivity_demo.md" if args.demo else "rule_strategy_sensitivity.md"))
    ).resolve()
    run_strategy_sensitivity(
        data_dir,
        output_dir,
        report_path,
        demo=args.demo,
        sample_size=args.sample_size,
    )


if __name__ == "__main__":
    main()
