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
    source = (ROOT / "dashboard.py").read_text(encoding="utf-8")
    banned = [
        chr(76) + chr(97) + chr(110) + chr(101) + chr(121),
        chr(87) + chr(105) + chr(108) + chr(115) + chr(111) + chr(110),
        chr(72) + chr(111) + chr(108) + chr(109),
        chr(85) + chr(76) + chr(66),
        chr(28548) + chr(26126),
    ]
    assert not any(term in source for term in banned)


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
        "CHURN_AI_API_KEY", "CHURN_AI_BASE_URL", "CHURN_AI_MODEL", "CHURN_AI_TIMEOUT_SECONDS",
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
    assert not any(label in answer for label in ("?????", "???????", "??????????"))
    assert "TransactionDT" in answer
    assert "TransactionAmt" in answer


def test_ai_settings_prefer_ai_prefix_and_report_source(monkeypatch, tmp_path):
    import fraud_da.ai_assistant as assistant

    monkeypatch.setattr(assistant, "ROOT", tmp_path)
    for name in (
        "AI_API_KEY", "AI_BASE_URL", "AI_MODEL", "AI_TIMEOUT_SECONDS",
        "CHURN_AI_API_KEY", "CHURN_AI_BASE_URL", "CHURN_AI_MODEL", "CHURN_AI_TIMEOUT_SECONDS",
        "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "OPENAI_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AI_API_KEY", "test-ai-key")
    monkeypatch.setenv("AI_MODEL", "qwen-test")
    monkeypatch.setenv("CHURN_AI_API_KEY", "test-churn-key")
    monkeypatch.setenv("CHURN_AI_MODEL", "churn-test")
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")
    settings = assistant.load_settings()
    status = assistant.public_status()
    assert settings["api_key"] == "test-ai-key"
    assert settings["model"] == "qwen-test"
    assert status["source"] == "AI_*"
    assert "test-ai-key" not in str(status)

    monkeypatch.delenv("AI_API_KEY")
    monkeypatch.delenv("AI_MODEL")
    assert assistant.load_settings()["source"] == "CHURN_AI_*"
    monkeypatch.delenv("CHURN_AI_API_KEY")
    monkeypatch.delenv("CHURN_AI_MODEL")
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
        "CHURN_AI_API_KEY", "CHURN_AI_BASE_URL", "CHURN_AI_MODEL", "CHURN_AI_TIMEOUT_SECONDS",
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
