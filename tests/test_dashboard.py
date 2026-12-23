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
    import json

    summary = json.loads((ROOT / "outputs" / "summary.json").read_text(encoding="utf-8"))
    daily = pd.read_csv(ROOT / "outputs" / "daily_trend.csv")
    dimensions = pd.read_csv(ROOT / "outputs" / "dimension_breakdown.csv")
    pareto = pd.read_csv(ROOT / "outputs" / "loss_pareto.csv")
    capacities = pd.read_csv(ROOT / "outputs" / "rule_capacity_comparison.csv")
    queue = pd.read_csv(ROOT / "outputs" / "rule_queue_selected.csv")

    expected_bp = round(summary["fraud_amount_rate"] * 10000, 2)
    assert summary["fraud_amount_rate_bp"] == expected_bp
    reached = pareto.loc[pareto.cum_loss_share >= 0.8]
    assert summary["pareto_combinations_80pct"] == int(reached.index[0] + 1)
    assert summary["pareto_80pct_tx_share"] == reached.iloc[0]["cum_transaction_share"]
    assert {"lower", "upper", "rate", "rolling_sigma_z"}.issubset(daily.columns)
    assert {"dimension", "segment", "p_value", "lift", "loss_share"}.issubset(dimensions.columns)
    assert {"n_hit", "n_reviewed"}.issubset(capacities.columns)
    assert {
        "precision_incremental_discovery",
        "lift_incremental_discovery",
    }.issubset(queue.columns)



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
    frozen_rules = pd.read_csv(ROOT / "outputs" / "rule_queue_selected.csv")

    report = build_ai_report(
        summary, pareto, capacities, backtests, anomalies, frozen_rules=frozen_rules
    )
    serialized = json.dumps(report, ensure_ascii=False)
    assert "TransactionID" not in serialized
    assert len(serialized.encode("utf-8")) < 15_000

    for key in (
        "summary",
        "pareto_80pct_top_combinations",
        "rule_capacity_summary",
        "frozen_rule_queue",
        "rule_precision_decay",
        "mix_decomposition",
        "dimension_associations",
        "top_dimensions",
        "top_anomaly_days",
    ):
        assert report.get(key), f"missing section: {key}"

    expected_n = min(int(summary["pareto_combinations_80pct"]), 16)
    assert len(report["pareto_80pct_top_combinations"]) == expected_n
    assert report["pareto_80pct_top_combinations"][-1]["cum_loss_share_pct"] >= 80.0
    cap_2 = next(item for item in report["rule_capacity_summary"] if item["capacity_pct"] == 2.0)
    assert cap_2["n_hit"] >= cap_2["n_reviewed"]
    assert "precision_incremental_discovery_pct" in report["frozen_rule_queue"][0]
    assert "lift_incremental_discovery" in report["frozen_rule_queue"][0]
    assert len(report["frozen_rule_queue"]) == len(frozen_rules)
    assert report["summary"]["rolling_sigma_z_min"] is not None
    assert report["summary"]["rolling_sigma_z_max"] is not None
    assert report["rule_precision_decay"][0]["rule"] == (
        f"{summary['rule_precision_decay'][0]['dimension']}={summary['rule_precision_decay'][0]['value']}"
    )
    assert report["mix_decomposition"]["method"] == summary["mix"]["method"]
    assert len(report["mix_decomposition"]["transitions"]) == len(summary["mix"]["trajectory"])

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


def test_overview_header_uses_high_days_and_dynamic_source():
    from fraud_da.dashboard_utils import overview_header_text

    summary = {
        "is_demo": True,
        "monitoring": {
            "baseline_days": 30,
            "baseline_rate": 0.03,
            "sigma_z": 2.1,
            "adjusted": {"days": 10, "high_days": 7, "baseline_alerts": 1, "after_baseline_alerts": 9},
            "classic": {"days": 40, "high_days": 38, "baseline_alerts": 5, "after_baseline_alerts": 35},
        },
    }
    daily = pd.DataFrame({"rel_day": [5, 6, 40]})
    subtitle, meta = overview_header_text(summary, daily)
    assert "7 天偏高超限（共 10 天超限）" in subtitle
    assert "合成演示数据" in meta
    assert "第 5–40 天" in meta
    assert "IEEE-CIS" not in meta


def test_rule_dimension_dropdown_translates_pipe_keys_without_english():
    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=30).run()
    app.radio[0].set_value("规则回测").run()
    assert not app.exception
    dim_box = next(box for box in app.selectbox if box.key == "rule_dimension")
    assert all("|" not in opt for opt in dim_box.options)
    assert any("产品类型 × 交易金额段" == opt for opt in dim_box.options)
    assert not any("ProductCD" in opt or "DeviceType" in opt for opt in dim_box.options)


def test_attribution_trend_view_handles_zero_complete_blocks_safely():
    from fraud_da.dashboard_utils import attribution_trend_view

    month_mix = pd.DataFrame(
        {
            "block_30d": [0, 1],
            "days": [20, 15],
            "block_transactions": [1000, 800],
            "block_fraud_rate": [0.02, 0.05],
            "is_complete": [False, False],
        }
    )
    mix_info = {
        "full_block_days": 30,
        "complete_blocks": [],
        "used_blocks": [0, 1],
        "fallback_to_incomplete": True,
    }
    trend, subtitle, is_fallback = attribution_trend_view(month_mix, mix_info)
    assert is_fallback is True
    assert len(trend) == 2
    assert pd.notna(trend["block_fraud_rate"].max())
    assert "退化口径" in subtitle
    assert "Block 1" in subtitle

    # Completely empty month_mix must not return NaN max
    empty_trend, empty_sub, empty_fallback = attribution_trend_view(month_mix.iloc[:0], mix_info)
    assert empty_trend.empty
    assert empty_fallback is True
    assert "无可用" in empty_sub


def test_pareto_coverage_stats_clamps_and_avoids_fake_intersection():
    from fraud_da.dashboard_utils import pareto_coverage_stats

    pareto = pd.DataFrame(
        {
            "n": [10] * 50,
            "loss": [2.0] * 50,
            "cum_loss_share": [(i + 1) / 50 for i in range(50)],
        }
    )
    # 90% target requires 45 > 35 shown bars -> no fake point drawn
    stats = pareto_coverage_stats(pareto, 0.90, 500, 100.0)
    assert stats["needed"] == 45
    assert stats["achieved"] == 0.90

    # Zero loss / empty frame safe
    empty_stats = pareto_coverage_stats(pareto.iloc[:0], 0.80, 0, 0.0)
    assert empty_stats["needed"] == 0
    zero_stats = pareto_coverage_stats(pareto.assign(loss=0.0, cum_loss_share=0.0), 0.80, 500, 0.0)
    assert zero_stats["needed"] == 0

    # Target > 1.0 clamps at len(pareto)
    clamped = pareto_coverage_stats(pareto, 1.05, 500, 100.0)
    assert clamped["needed"] == len(pareto)


def test_build_ai_report_handles_empty_backtests_and_capacities():
    import json

    from fraud_da.dashboard_utils import build_ai_report

    summary = json.loads((ROOT / "outputs" / "summary.json").read_text(encoding="utf-8"))
    summary["rule_precision_decay"] = None
    empty_bt = pd.DataFrame(
        columns=["dimension", "value", "n_discovery", "n_test", "precision_discovery", "precision_test", "recall_test", "amount_coverage"]
    )
    empty_cap = pd.DataFrame(
        columns=["capacity", "rules_selected", "n_hit", "n_reviewed", "fraud_count", "precision", "recall", "captured_fraud_amount", "amount_coverage", "normal_interference", "random_expected_frauds", "random_expected_amount_share"]
    )
    empty_anoms = pd.DataFrame(
        columns=["rel_day", "n", "frauds", "rate", "upper", "fraud_amount", "rolling_anomaly"]
    )
    report = build_ai_report(summary, pd.DataFrame(), empty_cap, empty_bt, empty_anoms)
    assert report["summary"]["largest_rule_drop_pp"] is None
    assert report["summary"]["capacity_2pct_precision_pct"] is None
    assert report["rule_precision_decay"] == []
    assert report["rule_capacity_summary"] == []
    assert report["pareto_80pct_top_combinations"] == []
    assert json.dumps(report, allow_nan=False, ensure_ascii=False)
