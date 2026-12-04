import json

import pandas as pd
from streamlit.testing.v1 import AppTest

from fraud_da.config import OUTPUTS, ROOT

DIMENSIONS = [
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
PAGES = ["总览", "维度拆解", "损失帕累托", "变化归因", "规则回测", "ULB 对照"]
DIM_LABELS = dict(
    zip(
        DIMENSIONS,
        [
            "产品类型",
            "卡组织",
            "卡类型",
            "交易金额段",
            "付款邮箱组",
            "收付款邮箱匹配",
            "设备类型",
            "操作系统",
            "相对小时",
            "距离字段缺失",
            "地址字段缺失",
        ],
    )
)


def app():
    return AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=60).run()


def test_all_pages_render_without_exceptions():
    for page in PAGES:
        at = app()
        at.sidebar.radio(key="page_navigation").set_value(page).run()
        assert not at.exception, (page, [e.message for e in at.exception])


def test_all_page_two_dimensions_have_real_groups():
    at = app()
    at.sidebar.radio(key="page_navigation").set_value("维度拆解").run()
    for dimension in DIMENSIONS:
        at.selectbox[0].set_value(DIM_LABELS[dimension]).run()
        assert not at.exception, (dimension, [e.message for e in at.exception])
        g = pd.read_csv(OUTPUTS / "dimension_breakdown.csv")
        selected = g[g.dimension == dimension]
        assert not selected.empty and selected.segment.notna().all()
        assert (selected.n >= 500).all() and selected["rate"].notna().all()
        assert selected.segment.astype(str).str.strip().ne("").all()
        assert len(at.dataframe) >= 1 and not at.dataframe[-1].value.empty


def test_dashboard_interactive_controls():
    at = app()
    at.slider[0].set_value((1, 182)).run()
    at.toggle[0].set_value(False).run()
    assert not at.exception
    at.sidebar.radio(key="page_navigation").set_value("损失帕累托").run()
    at.slider[0].set_value(90).run()
    assert not at.exception
    at.sidebar.radio(key="page_navigation").set_value("规则回测").run()
    at.segmented_control[0].set_value("5%").run()
    at.segmented_control[1].set_value("金额覆盖率").run()
    assert not at.exception


def test_segmented_control_none_falls_back_to_default():
    at = app()
    at.sidebar.radio(key="page_navigation").set_value("维度拆解").run()
    at.segmented_control(key="dimension_order").set_value(None).run()
    assert not at.exception

    at.sidebar.radio(key="page_navigation").set_value("规则回测").run()
    at.segmented_control(key="backtest_measure").set_value(None).run()
    assert not at.exception


def test_dimensions_use_stable_unified_schema_and_privacy():
    f = pd.read_csv(OUTPUTS / "dimension_breakdown.csv")
    assert list(f.columns) == [
        "dimension",
        "segment",
        "n",
        "frauds",
        "fraud_amount",
        "rate",
        "wilson_low",
        "wilson_high",
        "lift",
        "loss_share",
        "p_value",
        "p_holm",
    ]
    assert set(f.dimension) == set(DIMENSIONS)
    source = (ROOT / "dashboard.py").read_text(encoding="utf-8")
    assert "use_container_width" not in source
    for path in OUTPUTS.glob("*.csv"):
        frame = pd.read_csv(path)
        assert "TransactionID" not in frame.columns
        if not frame.empty:
            n = next((c for c in ["n", "n_discovery", "n_test", "n_reviewed"] if c in frame), None)
            assert n is not None and (frame[n] >= 30).all(), path.name


def test_original_field_missing_rates_and_temporal_discovery_boundary():
    s = json.loads((OUTPUTS / "summary.json").read_text(encoding="utf-8"))
    for field in [
        "addr1",
        "dist1",
        "P_emaildomain",
        "R_emaildomain",
        "DeviceInfo",
        "id_30",
        "id_31",
    ]:
        assert 0 < s["field_missing_rates"][field] < 1
    assert s["field_missing_rates"]["P_emaildomain"] > 0.1
    assert s["field_missing_rates"]["id_30"] > 0.3
    assert s["field_missing_rates"]["DeviceInfo"] > 0.3
    assert s["field_missing_rates"]["TransactionDT"] == 0


def test_report_metrics_are_consistent_and_privacy_safe():
    s = json.loads((OUTPUTS / "summary.json").read_text(encoding="utf-8"))
    for path in [
        ROOT / "README.md",
        ROOT / "docs" / "业务分析报告.md",
        ROOT / "docs" / "面试讲稿.md",
    ]:
        text = path.read_text(encoding="utf-8")
        assert "{{" not in text
        assert f"{s['total_transactions']:,}" in text
        assert f"{s['fraud_rate']:.2%}" in text
        assert "因果" in text and "时区未知" in text
    assert (ROOT / "docs/dashboard_overview.png").is_file()


def test_page_one_laney_switch_and_page_three_layout():
    at = app()
    at.segmented_control(key="overview_limit_mode").set_value("Laney p′ 校准").run()
    assert not at.exception
    at.sidebar.radio(key="page_navigation").set_value("损失帕累托").run()
    assert not at.exception
    source = (ROOT / "dashboard.py").read_text(encoding="utf-8")
    page3 = source.split('elif page == "损失帕累托":', 1)[1].split('elif page == "变化归因":', 1)[0]
    assert page3.index("    header(") < page3.index("    target_pct = st.slider(")
    assert page3.count('"目标欺诈金额覆盖率"') == 1
    page2 = source.split('elif page == "维度拆解":', 1)[1].split('elif page == "损失帕累托":', 1)[0]
    assert 'sort=z["分组"].tolist()' in page2
    assert '["按 Lift", "按损失占比", "按笔数"]' in page2
