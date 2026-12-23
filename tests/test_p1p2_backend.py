import json
from http.client import HTTPException
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from fraud_da import ai_assistant
from fraud_da.breakdown import mix_rate_decomposition
from fraud_da.db import query
from fraud_da.monitoring import daily_monitoring
from fraud_da.rules import MIN_LIFT, MIN_RULE_N, freeze_queue


def test_freeze_queue_exports_incremental_precision_and_lift_and_rejects_low_lift():
    n = 10_000
    df = pd.DataFrame({
        "TransactionID": np.arange(n), "block_30d": 0, "ProductCD": "W",
        "card6": "credit", "amount_band": "low", "isFraud": 0, "TransactionAmt": 10.0,
    })
    df.loc[:599, ["ProductCD", "isFraud", "TransactionAmt"]] = ["A", 1, 100.0]
    df.loc[600:999, ["card6", "isFraud", "TransactionAmt"]] = ["B", 1, 90.0]
    df.loc[600:899, "isFraud"] = 0
    candidates = pd.DataFrame([
        {"dimension": "ProductCD", "value": "A", "n_discovery": 600,
         "precision_discovery": 1.0, "lift_discovery": 1.0,
         "fraud_amount_discovery": 60_000.0},
        {"dimension": "card6", "value": "B", "n_discovery": 400,
         "precision_discovery": 0.25, "lift_discovery": 2.5,
         "fraud_amount_discovery": 36_000.0},
    ])
    queue = freeze_queue(df, candidates)
    assert [rule["value"] for rule in queue] == ["A"]
    selected = queue[0]
    assert selected["n_incremental_discovery"] >= MIN_RULE_N
    assert selected["precision_incremental_discovery"] == pytest.approx(1.0)
    assert selected["lift_incremental_discovery"] >= MIN_LIFT
    assert selected["frauds_incremental_discovery"] == 600


def test_mix_rate_decomposition_keeps_complete_blocks_empty_when_none_are_complete():
    rows = []
    for block in range(3):
        for day in range(block * 30, block * 30 + 2):
            rows.extend({"block_30d": block, "rel_day": day, "ProductCD": None,
                         "isFraud": fraud} for fraud in (0, 1))
    result = mix_rate_decomposition(pd.DataFrame(rows))
    assert result["complete_blocks"] == []
    assert result["used_blocks"] == [0, 1, 2]
    assert result["fallback_to_incomplete"] is True


def test_rolling_sigma_uses_prior_days_only_and_has_lower_bound():
    rows = []
    for day in range(40):
        frauds = 2 if day % 2 == 0 else 18
        for i in range(20):
            rows.append({"rel_day": day, "isFraud": int(i < frauds), "fraud_amount": 1.0})
    frame = pd.DataFrame(rows)
    daily, _ = daily_monitoring(frame)
    mutated = frame.copy()
    mutated.loc[mutated.rel_day.eq(30), "isFraud"] = 0
    daily_mutated, _ = daily_monitoring(mutated)
    day30 = daily.loc[daily.rel_day.eq(30)].iloc[0]
    day30_mutated = daily_mutated.loc[daily_mutated.rel_day.eq(30)].iloc[0]
    assert day30.rolling_sigma_z == pytest.approx(day30_mutated.rolling_sigma_z)
    assert day30.rolling_lower == pytest.approx(day30_mutated.rolling_lower)
    assert (daily.rolling_sigma_z >= 1.0).all()
    assert daily.loc[daily.rel_day.gt(30), "rolling_sigma_z"].nunique() >= 1


def test_month_mix_coalesces_null_productcd():
    frame = pd.DataFrame({
        "block_30d": [0, 0, 0], "ProductCD": [None, "W", None],
        "isFraud": [1, 0, 0], "fraud_amount": [10.0, 0.0, 0.0],
    })
    result = query(frame, Path("sql/07_month_mix.sql"))
    assert set(result.ProductCD) == {"缺失", "W"}
    assert int(result.loc[result.ProductCD.eq("缺失"), "n"].iloc[0]) == 2


def test_ai_settings_uses_effective_prefix_and_handles_empty_content(monkeypatch):
    for name in ("AI_API_KEY", "AI_BASE_URL", "AI_MODEL", "AI_TIMEOUT_SECONDS",
                 "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "OPENAI_TIMEOUT_SECONDS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AI_API_KEY", "")
    monkeypatch.setenv("AI_BASE_URL", "")
    monkeypatch.setenv("AI_MODEL", "")
    monkeypatch.setenv("AI_TIMEOUT_SECONDS", "30")
    monkeypatch.setenv("OPENAI_API_KEY", "openai-key")
    settings = ai_assistant.load_settings()
    assert settings["source"] == "OPENAI_*"
    assert settings["api_key"] == "openai-key"

    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps({"choices": [{"message": {"content": None}}]}).encode()

    monkeypatch.setattr(ai_assistant, "urlopen", lambda *args, **kwargs: Response())
    answer, source = ai_assistant.analyze("当前汇总", {"summary": {}})
    assert answer
    assert "空内容" in source

    def raise_http(*args, **kwargs):
        raise HTTPException("POST", 503, "unavailable", {})

    monkeypatch.setattr(ai_assistant, "urlopen", raise_http)
    answer, source = ai_assistant.analyze("当前汇总", {"summary": {}})
    assert answer
    assert "不可用" in source
