import pytest
from streamlit.testing.v1 import AppTest

from fraud_da.config import OUTPUTS


def test_dashboard_pages_no_exception():
    if not (OUTPUTS / "summary.json").exists():
        pytest.skip("run_analysis.py has not created outputs")
    for page in ["总览", "维度拆解", "损失帕累托", "变化归因", "规则回测", "ULB 对照"]:
        app = AppTest.from_file("dashboard.py", default_timeout=30).run()
        app.sidebar.selectbox[0].set_value(page).run()
        assert not app.exception


def test_output_privacy_and_report_source():
    import json

    if not (OUTPUTS / "summary.json").exists():
        pytest.skip("run_analysis.py has not created outputs")
    summary = json.loads((OUTPUTS / "summary.json").read_text(encoding="utf-8"))
    assert {
        "total_transactions",
        "fraud_rate",
        "mix",
        "rule_candidates",
        "fraud_amount_rate_bp",
        "pareto_80pct_tx_share",
        "top_dimensions",
        "rule_precision_decay",
        "rule_capacity",
    } <= summary.keys()
    assert all(
        {
            "dimension",
            "value",
            "n",
            "rate",
            "wilson_low",
            "wilson_high",
            "lift",
            "loss_share",
            "p_holm",
        }
        <= row.keys()
        for row in summary["top_dimensions"]
    )
    assert len(summary["rule_capacity"]) == 3
    for path in OUTPUTS.glob("*.csv"):
        import pandas as pd

        assert "TransactionID" not in pd.read_csv(path, nrows=0).columns
    report = (OUTPUTS.parent / "docs" / "业务分析报告.md").read_text(encoding="utf-8")
    assert f"{summary['total_transactions']:,}" in report


def test_rendered_documents_and_aggregate_minimums():
    import json

    import pandas as pd

    summary = json.loads((OUTPUTS / "summary.json").read_text(encoding="utf-8"))
    documents = [
        OUTPUTS.parent / "README.md",
        OUTPUTS.parent / "docs" / "\u4e1a\u52a1\u5206\u6790\u62a5\u544a.md",
        OUTPUTS.parent / "docs" / "\u9762\u8bd5\u8bb2\u7a3f.md",
    ]
    expected_values = [
        f"{summary['total_transactions']:,}",
        f"{summary['fraud_rate']:.2%}",
        f"{summary['pareto_combinations_80pct']}",
    ]
    for path in documents:
        text = path.read_text(encoding="utf-8")
        assert "{{" not in text
        assert all(value in text for value in expected_values)
    readme = documents[0].read_text(encoding="utf-8")
    assert "docs/dashboard_overview.png" in readme
    assert (OUTPUTS.parent / "docs" / "dashboard_overview.png").is_file()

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
    for path in OUTPUTS.glob("*.csv"):
        frame = pd.read_csv(path)
        assert "TransactionID" not in frame.columns
        if not frame.empty:
            assert sample_columns[path.name] in frame.columns
            assert (frame[sample_columns[path.name]] >= 30).all()
