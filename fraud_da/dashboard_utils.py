"""Cached dashboard helpers for interactive filtering."""

import numpy as np
import streamlit as st


@st.cache_data(show_spinner=False)
def threshold_options(values):
    counts = sorted({int(value) for value in values})
    if len(counts) <= 1:
        return counts, [500]
    candidates = counts[:-1]
    if len(candidates) > 8:
        indexes = np.linspace(0, len(candidates) - 1, 8, dtype=int)
        candidates = [candidates[index] for index in indexes]
    options = [500]
    for count in candidates:
        rounded = max(500, count + 1)
        if rounded < counts[-1]:
            options.append(rounded)
    return counts, sorted(set(options))


@st.cache_data(show_spinner=False)
def pareto_view(frame):
    result = frame.copy()
    card_labels = {
        "credit": "信用卡",
        "debit": "借记卡",
        "charge card": "签账卡",
        "debit or credit": "借贷合一卡",
    }
    result["组合"] = (
        result.ProductCD.fillna("缺失").astype(str)
        + " × "
        + result.card6.fillna("缺失").astype(str).map(lambda value: card_labels.get(value, value))
        + " × "
        + result.amount_band.fillna("缺失").astype(str)
    )
    result["rank"] = np.arange(1, len(result) + 1)
    result["累计近似损失"] = result.cum_loss_share
    return result


@st.cache_data(show_spinner=False)
def rule_dimensions(frame, dimension_labels):
    labels = dict(dimension_labels)
    return sorted(frame.dimension.unique(), key=lambda item: labels.get(item, item))
