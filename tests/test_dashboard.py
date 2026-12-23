from itertools import pairwise
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def test_dashboard_renders_all_pages():
    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=30).run()
    assert not app.exception
    for page in ["总览", "维度拆解", "损失帕累托", "变化归因", "规则回测", "AI 风险解读"]:
        app.radio[0].set_value(page).run()
        assert not app.exception


def test_dashboard_outputs_and_wording():
    summary = pd.read_json(ROOT / "outputs" / "summary.json", typ="series")
    daily = pd.read_csv(ROOT / "outputs" / "daily_trend.csv")
    dimensions = pd.read_csv(ROOT / "outputs" / "dimension_breakdown.csv")
    assert summary["pareto_combinations_80pct"] == 16
    assert round(summary["pareto_80pct_tx_share"] * 100, 2) == 57.65
    assert summary["fraud_amount_rate_bp"] == 386.74
    assert {"lower", "upper", "rate"}.issubset(daily.columns)
    assert {"dimension", "segment", "p_value", "lift", "loss_share"}.issubset(dimensions.columns)



def test_dimension_threshold_has_no_outlier_dead_zone():
    from fraud_da.dashboard_utils import threshold_options

    counts, options = threshold_options([11_628, 33_024, 37_699, 68_519, 439_670])
    retained_groups = [sum(count >= threshold for count in counts) for threshold in options]
    assert options == [500, 11_629, 33_025, 37_700, 68_520]
    assert options[-1] < counts[-1]
    assert retained_groups == sorted(retained_groups, reverse=True)
    assert all(left - right == 1 for left, right in pairwise(retained_groups))


def test_dimension_selector_renders_and_filters():
    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=30).run()
    app.radio[0].set_value("维度拆解").run()
    assert not app.exception
    assert len(app.select_slider) == 1
    app.select_slider[0].set_value(11629).run()
    assert not app.exception
    assert app.select_slider[0].value == 11629
    assert any("4 / 5" in item.value for item in app.caption)


def test_ai_uses_offline_summary_without_key(monkeypatch):
    import fraud_da.ai_assistant as assistant

    analyze = assistant.analyze

    monkeypatch.setattr(assistant, "ROOT", ROOT / "missing_ai_config")
    for name in (
        "AI_API_KEY", "AI_BASE_URL", "AI_MODEL", "AI_TIMEOUT_SECONDS",
        "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "OPENAI_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)
    answer, mode = analyze(
        "为什么观察期后半段异常日明显增多？",
        {"summary": {"anomaly_days": 104, "baseline_rate_pct": 2.53}},
    )
    assert mode == "本地离线摘要"
    assert "104" in answer
    assert 280 <= len(answer) <= 400
    assert not any(
        label in answer
        for label in ("【核心结论】", "核心结论：", "关键数据依据：", "排查建议与口径边界：")
    )
    assert "TransactionDT" in answer
    assert "TransactionAmt" in answer


def test_ai_settings_prefer_ai_prefix_and_report_source(monkeypatch, tmp_path):
    import fraud_da.ai_assistant as assistant

    monkeypatch.setattr(assistant, "ROOT", tmp_path)
    for name in (
        "AI_API_KEY", "AI_BASE_URL", "AI_MODEL", "AI_TIMEOUT_SECONDS",
        "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "OPENAI_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AI_API_KEY", "test-ai-key")
    monkeypatch.setenv("AI_MODEL", "qwen-test")
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")
    settings = assistant.load_settings()
    status = assistant.public_status()
    assert settings["api_key"] == "test-ai-key"
    assert settings["model"] == "qwen-test"
    assert status["source"] == "AI_*"
    assert "test-ai-key" not in str(status)

    monkeypatch.delenv("AI_API_KEY")
    monkeypatch.delenv("AI_MODEL")
    assert assistant.load_settings()["source"] == "OPENAI_*"


def test_online_ai_payload_uses_qwen_compatibility(monkeypatch):
    import json

    import fraud_da.ai_assistant as assistant

    monkeypatch.setattr(
        assistant,
        "load_settings",
        lambda: {
            "api_key": "test-key",
            "base_url": "https://example.test/v1",
            "model": "qwen-test",
            "timeout": 7,
        },
    )

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode()

    captured = {}

    def fake_urlopen(request, timeout):
        captured["payload"] = json.loads(request.data)
        captured["timeout"] = timeout
        return Response()

    monkeypatch.setattr(assistant, "urlopen", fake_urlopen)
    answer, mode = assistant.analyze("question", {"summary": {}})
    assert answer == "ok"
    assert mode == "在线模型生成 · qwen-test"
    assert captured["payload"]["max_tokens"] == 720
    assert captured["payload"]["temperature"] == 0.35
    assert captured["payload"]["enable_thinking"] is False
    assert captured["timeout"] == 7


def test_ai_preset_selects_without_generating_until_submit(monkeypatch):
    import dotenv

    monkeypatch.setattr(dotenv, "load_dotenv", lambda *args, **kwargs: None)
    for name in (
        "AI_API_KEY", "AI_BASE_URL", "AI_MODEL", "AI_TIMEOUT_SECONDS",
        "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "OPENAI_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)
    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=30).run()
    app.radio[0].set_value(app.radio[0].options[-1]).run()
    assert not app.exception
    app.button(key="ai_prompt_0").click().run()
    assert not app.exception
    assert app.session_state["ai_question"] == app.session_state["ai_selected_prompt"]
    assert "ai_answer" not in app.session_state
    assert any(app.session_state["ai_selected_prompt"] in item.value for item in app.caption)
    assert app.button(key="generate_ai").label == "生成 AI 解读"
    app.button(key="generate_ai").click().run()
    assert not app.exception
    answer = app.session_state["ai_answer"]
    assert 280 <= len(answer) <= 400


def test_overview_point_layers_never_label_normal_days_as_anomaly():
    import altair as alt

    from fraud_da.dashboard_utils import overview_point_layers

    df = pd.DataFrame(
        {
            "rel_day": [1, 2, 3, 4],
            "n": [100, 200, 300, 400],
            "frauds": [2, 10, 3, 20],
            "rate": [0.02, 0.05, 0.01, 0.05],
            "fraud_amount": [100.0, 500.0, 150.0, 900.0],
            "异常": [False, True, False, True],
        }
    )
    tip = [
        alt.Tooltip("rel_day:Q", title="相对日", format=".0f"),
        alt.Tooltip("n:Q", title="交易笔数", format=","),
        alt.Tooltip("frauds:Q", title="欺诈笔数", format=","),
        alt.Tooltip("rate:Q", title="欺诈率", format=".2%"),
        alt.Tooltip("fraud_amount:Q", title="欺诈金额近似", format="$,.0f"),
    ]
    base = alt.Chart(df).encode(x="rel_day:Q", tooltip=tip)
    colors = alt.Scale(
        domain=["每日欺诈率", "7 日滚动均值", "控制限", "超限异常点", "常规交易日"],
        range=["#2563EB", "#F59E0B", "#93C5FD", "#E11D48", "#94A3B8"],
    )
    legend = alt.Legend(orient="top")

    on_layers = overview_point_layers(base, highlight=True, colors=colors, legend=legend, tooltip=tip)
    assert len(on_layers) == 1
    on_spec = on_layers[0].to_dict()
    assert on_spec["transform"][0]["filter"] == "datum.异常 === true"
    assert on_spec["transform"][1]["calculate"] == '"超限异常点"'
    assert len(on_spec["encoding"]["tooltip"]) == 5
    assert any(t["field"] == "fraud_amount" for t in on_spec["encoding"]["tooltip"])

    off_layers = overview_point_layers(base, highlight=False, colors=colors, legend=legend, tooltip=tip)
    assert len(off_layers) == 2
    normal_spec = off_layers[0].to_dict()
    anomaly_spec = off_layers[1].to_dict()
    assert normal_spec["transform"][0]["filter"] == "datum.异常 !== true"
    assert normal_spec["transform"][1]["calculate"] == '"常规交易日"'
    assert normal_spec["mark"]["size"] < anomaly_spec["mark"]["size"]
    assert anomaly_spec["transform"][0]["filter"] == "datum.异常 === true"
    assert anomaly_spec["transform"][1]["calculate"] == '"超限异常点"'
    for spec in (normal_spec, anomaly_spec):
        assert len(spec["encoding"]["tooltip"]) == 5
        assert any(t["field"] == "fraud_amount" for t in spec["encoding"]["tooltip"])

    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=30).run()
    app.toggle(key="overview_highlight").set_value(False).run()
    assert not app.exception


def test_build_ai_report_is_enriched_compact_and_deidentified(monkeypatch):
    import json

    import fraud_da.ai_assistant as assistant
    from fraud_da.dashboard_utils import build_ai_report

    summary = json.loads((ROOT / "outputs" / "summary.json").read_text(encoding="utf-8"))
    pareto = pd.read_csv(ROOT / "outputs" / "loss_pareto.csv")
    capacities = pd.read_csv(ROOT / "outputs" / "rule_capacity_comparison.csv")
    backtests = pd.read_csv(ROOT / "outputs" / "rule_set_backtest.csv")
    anomalies = pd.read_csv(ROOT / "outputs" / "anomaly_days.csv")

    report = build_ai_report(summary, pareto, capacities, backtests, anomalies)
    serialized = json.dumps(report, ensure_ascii=False)
    assert "TransactionID" not in serialized
    assert len(serialized.encode("utf-8")) < 15_000

    for key in (
        "summary",
        "pareto_80pct_top_combinations",
        "rule_capacity_summary",
        "rule_precision_decay",
        "mix_decomposition",
        "dimension_associations",
        "top_dimensions",
        "top_anomaly_days",
    ):
        assert report.get(key), f"missing section: {key}"

    assert len(report["pareto_80pct_top_combinations"]) == 16
    assert report["pareto_80pct_top_combinations"][0]["product"] == "W"
    assert report["pareto_80pct_top_combinations"][0]["card6"] == "credit"
    assert report["pareto_80pct_top_combinations"][-1]["cum_loss_share_pct"] >= 80.0
    assert any(item["capacity_pct"] == 2.0 for item in report["rule_capacity_summary"])
    assert report["rule_precision_decay"][0]["rule"] == "ProductCD|amount_band=S|100-200"
    assert report["mix_decomposition"]["method"] == "symmetric_kitagawa"
    assert len(report["mix_decomposition"]["transitions"]) == 5

    # Verify online request receives the enriched report JSON
    monkeypatch.setattr(
        assistant,
        "load_settings",
        lambda: {
            "api_key": "test-key",
            "base_url": "https://example.test/v1",
            "model": "qwen-test",
            "timeout": 7,
        },
    )

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode()

    captured = {}

    def fake_urlopen(request, timeout):
        captured["payload"] = json.loads(request.data)
        return Response()

    monkeypatch.setattr(assistant, "urlopen", fake_urlopen)
    assistant.analyze("哪些产品与卡类型组合贡献了 80% 的欺诈金额？", report)
    user_content = captured["payload"]["messages"][1]["content"]
    assert "pareto_80pct_top_combinations" in user_content
    assert "rule_precision_decay" in user_content
    assert "mix_decomposition" in user_content
    assert "TransactionID" not in user_content
