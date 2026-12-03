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
    assert {"total_transactions", "fraud_rate", "mix", "rule_candidates"} <= summary.keys()
    for path in OUTPUTS.glob("*.csv"):
        import pandas as pd

        assert "TransactionID" not in pd.read_csv(path, nrows=0).columns
    report = (OUTPUTS.parent / "docs" / "业务分析报告.md").read_text(encoding="utf-8")
    assert f"{summary['total_transactions']:,}" in report
