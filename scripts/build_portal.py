"""Build the self-contained Apache ECharts static portal from outputs/."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

DIM_LABELS: dict[str, str] = {
    "ProductCD": "产品类型",
    "card4": "卡组织",
    "card6": "卡类型",
    "amount_band": "交易金额段",
    "p_email_group": "付款邮箱组",
    "email_match": "收付款邮箱匹配",
    "DeviceType": "设备类型",
    "os_group": "操作系统",
    "rel_hour": "相对小时",
    "dist_missing": "距离字段缺失",
    "addr_missing": "地址字段缺失",
    "identity_fields_missing": "身份字段缺失",
}

VALUE_LABELS: dict[str, str] = {
    "desktop": "桌面端",
    "mobile": "移动端",
    "credit": "信用卡",
    "debit": "借记卡",
    "charge card": "签账卡",
    "debit or credit": "借贷合一卡",
    "visa": "Visa",
    "mastercard": "Mastercard",
    "discover": "Discover",
    "american express": "American Express",
    "0": "非缺失",
    "1": "缺失",
}

AMOUNT_BAND_ORDER: list[str] = [
    "<25",
    "25-50",
    "50-100",
    "100-200",
    "200-500",
    "500-1000",
    ">=1000",
]

PRODUCT_ORDER: list[str] = ["W", "C", "R", "H", "S"]


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    """Read UTF-8 CSV rows as dictionaries."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def to_float(value: str | None, digits: int | None = None) -> float | None:
    """Parse float safely; return None on empty values."""
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return None
    num = float(text)
    return round(num, digits) if digits is not None else num


def to_int(value: str | None) -> int:
    """Parse integer safely from numeric string."""
    if value is None or not str(value).strip():
        return 0
    return round(float(str(value).strip()))


def to_bool(value: str | None) -> bool:
    """Parse boolean string from CSV."""
    return str(value or "").strip().lower() == "true"


def format_dim_label(dimension: str) -> str:
    """Translate single or composite dimension keys into Chinese."""
    return " × ".join(DIM_LABELS.get(part, part) for part in dimension.split("|"))


def format_segment_value(dimension: str, value: str) -> str:
    """Translate single segment value into readable Chinese label."""
    text = (value or "").strip()
    if not text or text.lower() == "nan":
        return "缺失"
    if dimension == "rel_hour" and text.isdigit():
        return f"{int(text):02d}时"
    return VALUE_LABELS.get(text.lower(), text)


def format_rule_value(dimension: str, value: str) -> str:
    """Translate pipe-joined composite rule values."""
    dims = dimension.split("|")
    vals = value.split("|")
    parts = [
        format_segment_value(d, v) for d, v in zip(dims, vals, strict=False)
    ]
    return " × ".join(parts)


def load_portal_data(outputs_dir: Path) -> dict[str, Any]:
    """Read all aggregate CSV/JSON outputs and compile compact portal payload."""
    with (outputs_dir / "summary.json").open("r", encoding="utf-8") as handle:
        summary = json.load(handle)

    with (outputs_dir / "review_rule_policy.json").open(
        "r", encoding="utf-8"
    ) as handle:
        raw_policy = json.load(handle)

    policy = {
        "version": raw_policy.get("version", 1),
        "discovery_blocks": raw_policy.get("discovery_blocks", []),
        "test_block_minimum": raw_policy.get("test_block_minimum", 4),
        "capacity_rates": raw_policy.get("capacity_rates", []),
        "capacity_limit": raw_policy.get("capacity_limit", ""),
        "rules_count": len(raw_policy.get("rules", [])),
    }

    daily_rows = read_csv_rows(outputs_dir / "daily_trend.csv")
    daily = [
        {
            "day": to_int(r["rel_day"]),
            "n": to_int(r["n"]),
            "frauds": to_int(r["frauds"]),
            "rate": to_float(r["rate"], 6),
            "amt": to_float(r["fraud_amount"], 2),
            "roll7": to_float(r["rolling7"], 6),
            "base": to_bool(r["in_baseline"]),
            "base_rate": to_float(r["baseline_rate"], 6),
            "lo": to_float(r["lower"], 6),
            "hi": to_float(r["upper"], 6),
            "c_lo": to_float(r["classic_lower"], 6),
            "c_hi": to_float(r["classic_upper"], 6),
            "r_base": to_float(r["rolling_baseline_rate"], 6),
            "r_lo": to_float(r["rolling_lower"], 6),
            "r_hi": to_float(r["rolling_upper"], 6),
            "a_adj": to_bool(r["anomaly"]),
            "a_cls": to_bool(r["classic_anomaly"]),
            "a_rol": to_bool(r["rolling_anomaly"]),
        }
        for r in daily_rows
    ]

    anomaly_rows = read_csv_rows(outputs_dir / "anomaly_days.csv")
    anomalies = [
        {
            "day": to_int(r["rel_day"]),
            "n": to_int(r["n"]),
            "frauds": to_int(r["frauds"]),
            "rate": to_float(r["rate"], 6),
            "upper": to_float(r["upper"], 6),
            "roll7": to_float(r["rolling7"], 6),
            "amt": to_float(r["fraud_amount"], 2),
            "in_base": to_bool(r["in_baseline"]),
            "roll_anom": to_bool(r["rolling_anomaly"]),
        }
        for r in anomaly_rows
    ]

    assoc_rows = read_csv_rows(outputs_dir / "dimension_associations.csv")
    associations = [
        {
            "dim": r["dimension"],
            "label": DIM_LABELS.get(r["dimension"], r["dimension"]),
            "groups": to_int(r["groups"]),
            "v": to_float(r["cramers_v"], 6),
            "p": to_float(r["p_value"]),
            "fdr": to_float(r["p_adj_fdr"]),
            "sparse": to_bool(r["sparse_expected"]),
        }
        for r in assoc_rows
    ]

    breakdown_rows = read_csv_rows(outputs_dir / "dimension_breakdown.csv")
    breakdown_map: dict[str, list[dict[str, Any]]] = {}
    for r in breakdown_rows:
        dim = r["dimension"]
        item = {
            "seg": r["segment"],
            "label": format_segment_value(dim, r["segment"]),
            "n": to_int(r["n"]),
            "frauds": to_int(r["frauds"]),
            "amt": to_float(r["fraud_amount"], 2),
            "rate": to_float(r["rate"], 6),
            "lo": to_float(r["ci95_lower"], 6),
            "hi": to_float(r["ci95_upper"], 6),
            "lift": to_float(r["lift"], 4),
            "loss_share": to_float(r["loss_share"], 6),
            "fdr": to_float(r["p_adj_fdr"]),
        }
        breakdown_map.setdefault(dim, []).append(item)

    for dim, items in breakdown_map.items():
        if dim == "amount_band":
            order = {k: i for i, k in enumerate(AMOUNT_BAND_ORDER)}
            items.sort(key=lambda x: order.get(x["seg"], 99))
        elif dim == "rel_hour":
            items.sort(key=lambda x: to_int(x["seg"]))
        else:
            items.sort(key=lambda x: -(x["rate"] or 0.0))

    amount_rows = read_csv_rows(outputs_dir / "amount_band_summary.csv")
    band_idx = {k: i for i, k in enumerate(AMOUNT_BAND_ORDER)}
    amount_bands = [
        {
            "band": r["amount_band"],
            "n": to_int(r["transactions"]),
            "frauds": to_int(r["frauds"]),
            "rate": to_float(r["fraud_rate"], 6),
            "amt": to_float(r["fraud_amount"], 2),
        }
        for r in amount_rows
    ]
    amount_bands.sort(key=lambda x: band_idx.get(x["band"], 99))

    email_rows = read_csv_rows(outputs_dir / "email_device_summary.csv")
    email_device = [
        {
            "email": r["p_email_group"],
            "device": r["DeviceType"],
            "device_label": format_segment_value("DeviceType", r["DeviceType"]),
            "n": to_int(r["transactions"]),
            "frauds": to_int(r["frauds"]),
            "rate": to_float(r["fraud_rate"], 6),
            "amt": to_float(r["fraud_amount"], 2),
        }
        for r in email_rows
    ]

    pareto_rows = read_csv_rows(outputs_dir / "loss_pareto.csv")
    pareto_top20 = []
    for idx, r in enumerate(pareto_rows[:20], start=1):
        card6_raw = r["card6"].strip() or "缺失"
        card6_lbl = format_segment_value("card6", card6_raw)
        pareto_top20.append(
            {
                "rank": idx,
                "product": r["ProductCD"],
                "card6": card6_lbl,
                "band": r["amount_band"],
                "combo": f"{r['ProductCD']}·{card6_lbl}·{r['amount_band']}",
                "n": to_int(r["n"]),
                "loss": to_float(r["loss"], 2),
                "cum_loss": to_float(r["cum_loss_share"], 6),
                "cum_tx": to_float(r["cum_transaction_share"], 6),
            }
        )

    month_rows = read_csv_rows(outputs_dir / "month_mix.csv")
    blocks_map: dict[int, dict[str, Any]] = {}
    for r in month_rows:
        b = to_int(r["block_30d"])
        entry = blocks_map.setdefault(
            b,
            {
                "block": b,
                "days": to_int(r["days"]),
                "total_n": to_int(r["block_transactions"]),
                "rate": to_float(r["block_fraud_rate"], 6),
                "complete": to_bool(r["is_complete"]),
                "products": {},
            },
        )
        total_n = entry["total_n"] or 1
        prod_n = to_int(r["n"])
        entry["products"][r["ProductCD"]] = {
            "n": prod_n,
            "share": round(prod_n / total_n, 6),
            "frauds": to_int(r["frauds"]),
            "rate": to_float(r["fraud_rate"], 6),
            "amt": to_float(r["fraud_amount"], 2),
        }
    month_mix = [blocks_map[k] for k in sorted(blocks_map)]

    product_rows = read_csv_rows(outputs_dir / "product_summary.csv")
    products = [
        {
            "product": r["ProductCD"],
            "n": to_int(r["transactions"]),
            "frauds": to_int(r["frauds"]),
            "rate": to_float(r["fraud_rate"], 6),
            "amt": to_float(r["fraud_amount"], 2),
        }
        for r in product_rows
    ]

    strat_rows = read_csv_rows(outputs_dir / "product_stratified_check.csv")
    stratified = [
        {
            "stratum": r["product_stratum"],
            "dim": r["dimension"],
            "dim_label": DIM_LABELS.get(r["dimension"], r["dimension"]),
            "seg": format_segment_value(r["dimension"], r["segment"]),
            "n": to_int(r["n"]),
            "frauds": to_int(r["frauds"]),
            "rate": to_float(r["rate"], 6),
            "lift": to_float(r["lift"], 4),
            "share": to_float(r["segment_share"], 6),
            "loss_share": to_float(r["loss_share"], 6),
            "p": to_float(r["p_value"]),
        }
        for r in strat_rows
    ]

    cap_rows = read_csv_rows(outputs_dir / "rule_capacity_comparison.csv")
    capacities = [
        {
            "cap": to_float(r["capacity"], 4),
            "label": f"{round((to_float(r['capacity']) or 0) * 100)}%",
            "rules": to_int(r["rules_selected"]),
            "reviewed": to_int(r["n_reviewed"]),
            "hit": to_int(r["n_hit"]),
            "days": to_int(r["review_days"]),
            "frauds": to_int(r["fraud_count"]),
            "precision": to_float(r["precision"], 6),
            "recall": to_float(r["recall"], 6),
            "amt": to_float(r["captured_fraud_amount"], 2),
            "amt_cov": to_float(r["amount_coverage"], 6),
            "disturb": to_float(r["normal_interference"], 6),
            "rand_frauds": to_float(r["random_expected_frauds"], 2),
            "rand_amt": to_float(r["random_expected_amount_share"], 6),
            "test_frauds": to_int(r["test_fraud_transactions"]),
        }
        for r in cap_rows
    ]

    queue_rows = read_csv_rows(outputs_dir / "rule_queue_selected.csv")
    frozen_keys = set()
    rule_queue = []
    for r in queue_rows:
        dim = r["dimension"]
        val = r["value"]
        frozen_keys.add(f"{dim}||{val}")
        rule_queue.append(
            {
                "priority": to_int(r["priority"]),
                "dim": dim,
                "dim_label": format_dim_label(dim),
                "val": val,
                "val_label": format_rule_value(dim, val),
                "n_disc": to_int(r["n_discovery"]),
                "p_disc": to_float(r["precision_discovery"], 6),
                "lift_disc": to_float(r["lift_discovery"], 3),
                "amt_disc": to_float(r["fraud_amount_discovery"], 2),
                "n_inc": to_int(r["n_incremental_discovery"]),
                "p_inc": to_float(r["precision_incremental_discovery"], 6),
                "lift_inc": to_float(r["lift_incremental_discovery"], 3),
                "caps": {
                    "uncapped": {
                        "n": to_int(r["n_test_uncapped"]),
                        "p": to_float(r["precision_test_uncapped"], 6),
                        "rec": to_float(r["recall_contribution_uncapped"], 6),
                        "amt": to_float(r["amount_coverage_uncapped"], 6),
                    },
                    "2pct": {
                        "n": to_int(r["n_test_2pct"]),
                        "p": to_float(r["precision_test_2pct"], 6),
                        "rec": to_float(r["recall_contribution_2pct"], 6),
                        "amt": to_float(r["amount_coverage_2pct"], 6),
                    },
                    "3pct": {
                        "n": to_int(r["n_test_3pct"]),
                        "p": to_float(r["precision_test_3pct"], 6),
                        "rec": to_float(r["recall_contribution_3pct"], 6),
                        "amt": to_float(r["amount_coverage_3pct"], 6),
                    },
                    "5pct": {
                        "n": to_int(r["n_test_5pct"]),
                        "p": to_float(r["precision_test_5pct"], 6),
                        "rec": to_float(r["recall_contribution_5pct"], 6),
                        "amt": to_float(r["amount_coverage_5pct"], 6),
                    },
                },
            }
        )

    backtest_rows = read_csv_rows(outputs_dir / "rule_set_backtest.csv")
    decay_keys = {
        f"{x['dimension']}||{x['value']}"
        for x in summary.get("rule_precision_decay", [])
    }
    backtests = []
    for r in backtest_rows:
        dim = r["dimension"]
        val = r["value"]
        key = f"{dim}||{val}"
        p_disc = to_float(r["precision_discovery"], 6) or 0.0
        p_test = to_float(r["precision_test"], 6) or 0.0
        backtests.append(
            {
                "dim": dim,
                "dim_label": format_dim_label(dim),
                "val": val,
                "val_label": format_rule_value(dim, val),
                "n_disc": to_int(r["n_discovery"]),
                "p_disc": p_disc,
                "lift_disc": to_float(r["lift_discovery"], 3),
                "amt_disc": to_float(r["fraud_amount_discovery"], 2),
                "n_test": to_int(r["n_test"]),
                "hit_rate": to_float(r["hit_rate"], 6),
                "p_test": p_test,
                "recall": to_float(r["recall_test"], 6),
                "amt_cov": to_float(r["amount_coverage"], 6),
                "disturb": to_float(r["normal_interference"], 6),
                "delta": round(p_test - p_disc, 6),
                "frozen": key in frozen_keys,
                "decay_top": key in decay_keys,
            }
        )

    mix = summary["mix"]
    kitagawa_products = []
    for item in mix.get("detail", []):
        w0 = float(item["w0"])
        w1 = float(item["w1"])
        r0 = float(item["r0"])
        r1 = float(item["r1"])
        struct_c = (w1 - w0) * (r0 + r1) / 2.0
        rate_c = (r1 - r0) * (w0 + w1) / 2.0
        kitagawa_products.append(
            {
                "product": item["product"],
                "w0": round(w0, 6),
                "w1": round(w1, 6),
                "r0": round(r0, 6),
                "r1": round(r1, 6),
                "struct": round(struct_c, 6),
                "rate": round(rate_c, 6),
                "total": round(struct_c + rate_c, 6),
            }
        )

    kitagawa_traj = [
        {
            "label": f"Block {t['first_block']}→{t['last_block']}",
            "r0": round(float(t["first_rate"]), 6),
            "r1": round(float(t["last_rate"]), 6),
            "total": round(float(t["total_change"]), 6),
            "struct": round(float(t["structure_effect"]), 6),
            "rate": round(float(t["rate_effect"]), 6),
        }
        for t in mix.get("trajectory", [])
    ]

    return {
        "meta": {
            "source": summary.get("source", "IEEE-CIS"),
            "total_tx": summary["total_transactions"],
            "fraud_tx": summary["fraud_transactions"],
            "fraud_rate": round(float(summary["fraud_rate"]), 6),
            "tx_amount": round(float(summary["transaction_amount"]), 2),
            "fraud_amount": round(float(summary["fraud_amount_approx"]), 2),
            "fraud_amt_rate": round(float(summary["fraud_amount_rate"]), 6),
            "fraud_amt_bp": round(float(summary["fraud_amount_rate_bp"]), 2),
            "days": summary["relative_time_days"],
            "anomaly_days": summary["anomaly_days"],
            "monitoring": summary["monitoring"],
            "structure_check": summary["structure_check"],
            "pareto_80_combos": summary["pareto_combinations_80pct"],
            "pareto_80_tx_share": round(
                float(summary["pareto_80pct_tx_share"]), 6
            ),
            "pareto_total_combos": len(pareto_rows),
            "periods": summary["periods"],
            "rule_candidates": summary["rule_candidates"],
            "rule_queue_size": summary["rule_queue_size"],
            "policy": policy,
        },
        "daily": daily,
        "anomalies": anomalies,
        "associations": associations,
        "breakdown": breakdown_map,
        "kitagawa": {
            "first_block": mix["first_block"],
            "last_block": mix["last_block"],
            "first_rate": round(float(mix["first_rate"]), 6),
            "last_rate": round(float(mix["last_rate"]), 6),
            "total_change": round(float(mix["total_change"]), 6),
            "structure_effect": round(float(mix["structure_effect"]), 6),
            "rate_effect": round(float(mix["rate_effect"]), 6),
            "products": kitagawa_products,
            "trajectory": kitagawa_traj,
        },
        "month_mix": month_mix,
        "products": products,
        "stratified": stratified,
        "pareto_top20": pareto_top20,
        "amount_bands": amount_bands,
        "email_device": email_device,
        "capacities": capacities,
        "rule_queue": rule_queue,
        "backtests": backtests,
    }


CSS_TEXT = """
:root {
  --canvas-bg: #EEF1F5;
  --surface: #FFFFFF;
  --surface-subtle: #F8FAFC;
  --border: #D8DEE6;
  --border-light: #E5E9F0;
  --ink: #0F172A;
  --ink-sub: #334155;
  --ink-muted: #64748B;
  --ink-faint: #94A3B8;
  --indigo: #4338CA;
  --indigo-hover: #3730A3;
  --indigo-soft: #EEF2FF;
  --indigo-mid: #6366F1;
  --indigo-pale: #C7D2FE;
  --crimson: #E11D48;
  --crimson-soft: #FFF1F2;
  --crimson-border: #FECDD3;
  --teal: #0D9488;
  --teal-soft: #F0FDFA;
  --amber: #D97706;
  --amber-soft: #FFFBEB;
  --slate: #64748B;
  --slate-soft: #F1F5F9;
  --radius: 6px;
  --radius-sm: 4px;
  --font-sans: 'Inter', 'Segoe UI', 'PingFang SC', 'Microsoft YaHei',
    system-ui, -apple-system, sans-serif;
  --font-mono: 'JetBrains Mono', Consolas, ui-monospace, 'SFMono-Regular',
    monospace;
}
* { box-sizing: border-box; }
html, body {
  margin: 0;
  padding: 0;
  background: var(--canvas-bg);
  color: var(--ink);
  font-family: var(--font-sans);
  font-size: 13px;
  line-height: 1.48;
  -webkit-font-smoothing: antialiased;
}
.mono {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
}
.num {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
}

/* Dual-layer pure white sticky header */
.radar-header {
  position: sticky;
  top: 0;
  z-index: 50;
  background: var(--surface);
  border-bottom: 1px solid var(--border);
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
}
.header-top {
  max-width: 1400px;
  margin: 0 auto;
  padding: 0 24px;
  height: 52px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  border-bottom: 1px solid var(--border-light);
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.brand-mark {
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  display: block;
}
.brand-word {
  font-family: var(--font-mono);
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--ink);
}
.brand-sep {
  width: 1px;
  height: 14px;
  background: var(--border);
}
.brand-title {
  margin: 0;
  font-size: 13.5px;
  font-weight: 600;
  color: var(--ink-sub);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.header-chips {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}
.chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 24px;
  padding: 0 9px;
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 500;
  color: var(--ink-sub);
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.chip-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex-shrink: 0;
}
.dot-indigo { background: var(--indigo); }
.dot-slate { background: var(--slate); }
.dot-teal { background: var(--teal); }
.dot-crimson { background: var(--crimson); }

.header-nav-bar {
  max-width: 1400px;
  margin: 0 auto;
  padding: 0 24px;
  height: 42px;
  display: flex;
  align-items: stretch;
  justify-content: space-between;
  gap: 16px;
}
.tab-nav {
  display: flex;
  align-items: stretch;
  gap: 4px;
  overflow-x: auto;
  scrollbar-width: none;
}
.tab-nav::-webkit-scrollbar { display: none; }
.nav-btn {
  appearance: none;
  border: none;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--ink-muted);
  font-family: var(--font-sans);
  font-size: 12.5px;
  font-weight: 500;
  padding: 0 12px;
  margin-bottom: -1px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  white-space: nowrap;
  transition: color 0.14s ease, border-color 0.14s ease, background 0.14s ease;
}
.nav-btn:hover {
  color: var(--ink);
  background: var(--surface-subtle);
}
.nav-btn.active {
  color: var(--indigo);
  font-weight: 600;
  border-bottom-color: var(--indigo);
  background: transparent;
}
.nav-idx {
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: var(--ink-faint);
  font-weight: 600;
}
.nav-btn.active .nav-idx { color: var(--indigo); }
.nav-scope {
  display: inline-flex;
  align-items: center;
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--ink-muted);
  white-space: nowrap;
  flex-shrink: 0;
}

/* Main workspace & Swiss 12-col grid */
.workspace {
  max-width: 1400px;
  margin: 0 auto;
  padding: 18px 24px 44px;
}
.cdn-banner {
  display: none;
  background: var(--crimson-soft);
  border: 1px solid var(--crimson-border);
  color: #9F1239;
  padding: 9px 14px;
  border-radius: var(--radius);
  margin-bottom: 16px;
  font-size: 12.5px;
}
.view-section { display: none; }
.view-section.active { display: block; }

.page-bar {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 14px;
  padding-bottom: 11px;
  border-bottom: 1px solid var(--border);
}
.page-eyebrow {
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--indigo);
  margin-bottom: 2px;
}
.page-title {
  margin: 0;
  font-size: 19px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--ink);
  line-height: 1.25;
}
.page-sub {
  margin: 3px 0 0;
  font-size: 12.5px;
  color: var(--ink-muted);
  font-variant-numeric: tabular-nums;
}
.page-tag {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--ink-sub);
  background: var(--surface);
  border: 1px solid var(--border);
  padding: 4px 10px;
  border-radius: var(--radius-sm);
  white-space: nowrap;
}

.swiss-grid {
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 14px;
  align-items: stretch;
}
.swiss-grid:last-child { margin-bottom: 0; }
.span-12 { grid-column: span 12; min-width: 0; }
.span-8 { grid-column: span 8; min-width: 0; }
.span-7 { grid-column: span 7; min-width: 0; }
.span-6 { grid-column: span 6; min-width: 0; }
.span-5 { grid-column: span 5; min-width: 0; }
.span-4 { grid-column: span 4; min-width: 0; }

.side-stack {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
}

.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 15px 16px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
  min-width: 0;
}
.card-tight {
  padding: 0;
  overflow: hidden;
}
.card-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}
.card-head-flush {
  padding: 11px 14px;
  border-bottom: 1px solid var(--border-light);
  margin-bottom: 0;
}
.card-title {
  margin: 0;
  font-size: 13.5px;
  font-weight: 650;
  color: var(--ink);
  line-height: 1.35;
  letter-spacing: -0.01em;
}
.card-sub {
  margin: 2px 0 0;
  font-size: 11.5px;
  color: var(--ink-muted);
  font-variant-numeric: tabular-nums;
}

/* Precision hairline KPI ledger (replaces bulky equal rounded boxes) */
.ledger-grid-2 {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1px;
  background: var(--border-light);
}
.ledger-cell {
  background: var(--surface);
  padding: 11px 13px;
  min-width: 0;
}
.ledger-label {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  font-weight: 600;
  color: var(--ink-muted);
  margin-bottom: 4px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.ledger-dot {
  width: 5px;
  height: 5px;
  border-radius: 1px;
  flex-shrink: 0;
  background: var(--accent, var(--indigo));
}
.ledger-val {
  font-family: var(--font-mono);
  font-size: 18px;
  font-weight: 700;
  letter-spacing: -0.025em;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
  line-height: 1.2;
}
.ledger-foot {
  margin-top: 3px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: var(--ink-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* Controls */
.controls {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.seg-group {
  display: inline-flex;
  background: var(--slate-soft);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 2px;
  gap: 1px;
}
.seg-btn {
  appearance: none;
  border: none;
  background: transparent;
  color: var(--ink-muted);
  font-family: var(--font-sans);
  font-size: 11.5px;
  font-weight: 500;
  padding: 4px 9px;
  border-radius: 3px;
  cursor: pointer;
  transition: all 0.14s ease;
  white-space: nowrap;
}
.seg-btn:hover { color: var(--ink); }
.seg-btn.active {
  background: var(--surface);
  color: var(--indigo);
  font-weight: 600;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.select-ctl, .search-ctl {
  font-family: var(--font-sans);
  font-size: 12px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 4px 9px;
  outline: none;
  height: 28px;
}
.select-ctl:focus, .search-ctl:focus {
  border-color: var(--indigo);
  box-shadow: 0 0 0 2px rgba(67, 56, 202, 0.12);
}
.check-ctl {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 28px;
  font-size: 11.5px;
  color: var(--ink-sub);
  cursor: pointer;
  user-select: none;
  padding: 0 8px;
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
}
.check-ctl input {
  accent-color: var(--indigo);
  margin: 0;
}

/* Charts */
.chart-box-ctrl { width: 100%; height: 396px; }
.chart-box-vol { width: 100%; height: 286px; }
.chart-box-std { width: 100%; height: 372px; }
.chart-box-tall { width: 100%; height: 420px; }
.chart-box-par { width: 100%; height: 390px; }
.chart-box-hm { width: 100%; height: 430px; }
.chart-box-cap { width: 100%; height: 342px; }
.chart-box-gain { width: 100%; height: 270px; }
.chart-box-scatter { width: 100%; height: 440px; }

.stat-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  padding: 7px 11px;
  background: var(--surface-subtle);
  border: 1px solid var(--border-light);
  border-radius: var(--radius-sm);
  margin-bottom: 8px;
  font-size: 11.5px;
  color: var(--ink-sub);
}
.stat-strip strong {
  font-family: var(--font-mono);
  color: var(--ink);
  font-weight: 600;
}

/* Badges & pills */
.pill {
  display: inline-block;
  padding: 1px 6px;
  border-radius: 3px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
  border: 1px solid transparent;
}
.pill-indigo {
  background: var(--indigo-soft);
  color: var(--indigo);
  border-color: #C7D2FE;
}
.pill-crimson {
  background: var(--crimson-soft);
  color: #BE123C;
  border-color: #FECDD3;
}
.pill-teal {
  background: var(--teal-soft);
  color: #0F766E;
  border-color: #99F6E4;
}
.pill-amber {
  background: var(--amber-soft);
  color: #B45309;
  border-color: #FDE68A;
}
.pill-slate {
  background: var(--slate-soft);
  color: #475569;
  border-color: var(--border);
}

/* Mini key-value audit list & progress bars */
.kv-list {
  padding: 4px 14px 10px;
}
.kv-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 6px 0;
  border-bottom: 1px dashed var(--border-light);
  font-size: 12px;
}
.kv-row:last-child { border-bottom: none; }
.kv-k { color: var(--ink-muted); white-space: nowrap; }
.kv-v {
  font-family: var(--font-mono);
  font-size: 11.5px;
  font-weight: 600;
  color: var(--ink);
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.top-list {
  padding: 8px 14px 12px;
  display: flex;
  flex-direction: column;
  gap: 9px;
}
.top-item-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 8px;
  font-size: 11.5px;
  margin-bottom: 4px;
}
.top-item-name {
  color: var(--ink);
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.top-item-meta {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--ink-sub);
  white-space: nowrap;
}
.bar-track {
  width: 100%;
  height: 4px;
  background: var(--border-light);
  border-radius: 2px;
  overflow: hidden;
}
.bar-fill {
  height: 100%;
  background: var(--indigo);
  border-radius: 2px;
}

.side-note {
  padding: 9px 14px 12px;
  border-top: 1px solid var(--border-light);
  background: var(--surface-subtle);
  font-size: 11.5px;
  color: var(--ink-sub);
  line-height: 1.55;
}
.side-note strong {
  color: var(--ink);
  font-family: var(--font-mono);
}

/* Data tables */
.table-wrap {
  width: 100%;
  overflow-x: auto;
  border: 1px solid var(--border-light);
  border-radius: var(--radius-sm);
}
.table-wrap-flush {
  border: none;
  border-radius: 0;
}
.table-scroll {
  max-height: 440px;
  overflow-y: auto;
}
table.data-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
table.data-table th {
  position: sticky;
  top: 0;
  z-index: 2;
  background: var(--surface-subtle);
  color: var(--ink-muted);
  font-size: 11px;
  font-weight: 600;
  text-align: left;
  padding: 8px 10px;
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
}
table.data-table th.r, table.data-table td.r { text-align: right; }
table.data-table td {
  padding: 7px 10px;
  border-bottom: 1px solid var(--border-light);
  color: var(--ink-sub);
  white-space: nowrap;
}
table.data-table tbody tr:last-child td { border-bottom: none; }
table.data-table tbody tr:hover td { background: #F5F7FB; }
table.data-table tbody tr.row-active td {
  background: var(--indigo-soft);
  color: var(--ink);
}
table.data-table td.strong-ink {
  color: var(--ink);
  font-weight: 600;
}

.callout {
  background: var(--surface-subtle);
  border: 1px solid var(--border-light);
  border-left: 3px solid var(--indigo);
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  padding: 9px 13px;
  font-size: 12px;
  color: var(--ink-sub);
  margin-top: 10px;
  line-height: 1.55;
}
.callout strong { color: var(--ink); }

.radar-footer {
  max-width: 1400px;
  margin: 0 auto;
  padding: 0 24px 28px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: var(--ink-muted);
}

/* Responsive */
@media (max-width: 1200px) {
  .span-8, .span-7, .span-6, .span-5, .span-4 { grid-column: span 12; }
  .header-chips { display: none; }
}
@media (max-width: 768px) {
  .header-top, .header-nav-bar, .workspace, .radar-footer {
    padding-left: 14px;
    padding-right: 14px;
  }
  .nav-scope { display: none; }
  .ledger-grid-2 { grid-template-columns: 1fr; }
}
"""


HTML_BODY = """
<header class="radar-header">
  <div class="header-top">
    <div class="brand">
      <svg class="brand-mark" viewBox="0 0 28 28" aria-hidden="true">
        <rect width="28" height="28" rx="6" fill="#4338CA" />
        <circle cx="14" cy="14" r="8" fill="none" stroke="#C7D2FE" stroke-width="1.3"
                stroke-opacity="0.65" />
        <circle cx="14" cy="14" r="3.5" fill="none" stroke="#FFFFFF" stroke-width="1.4" />
        <line x1="14" y1="4.5" x2="14" y2="23.5" stroke="#C7D2FE" stroke-width="1"
              stroke-opacity="0.45" />
        <line x1="4.5" y1="14" x2="23.5" y2="14" stroke="#C7D2FE" stroke-width="1"
              stroke-opacity="0.45" />
        <line x1="14" y1="14" x2="20" y2="8.5" stroke="#FFFFFF" stroke-width="1.6"
              stroke-linecap="round" />
        <circle cx="20" cy="8.5" r="2.2" fill="#FB7185" />
      </svg>
      <span class="brand-word">RADAR</span>
      <span class="brand-sep" aria-hidden="true"></span>
      <h1 class="brand-title">IEEE-CIS 交易风控审计台</h1>
    </div>
    <div class="header-chips">
      <span class="chip" id="chip-txns">
        <span class="chip-dot dot-indigo"></span>590,540 txns
      </span>
      <span class="chip">
        <span class="chip-dot dot-slate"></span>Block 0–6
      </span>
      <span class="chip">
        <span class="chip-dot dot-teal"></span>PostgreSQL 零漂移
      </span>
    </div>
  </div>
  <div class="header-nav-bar">
    <nav class="tab-nav" id="main-nav" aria-label="主导航">
      <button class="nav-btn active" data-view="overview" type="button">
        <span class="nav-idx">01</span><span>交易监控总览</span>
      </button>
      <button class="nav-btn" data-view="dimensions" type="button">
        <span class="nav-idx">02</span><span>维度拆解与结构分解</span>
      </button>
      <button class="nav-btn" data-view="pareto" type="button">
        <span class="nav-idx">03</span><span>金额帕累托与邮箱设备</span>
      </button>
      <button class="nav-btn" data-view="rules" type="button">
        <span class="nav-idx">04</span><span>规则回测与容量决策</span>
      </button>
    </nav>
    <div class="nav-scope" id="nav-scope">D1–182 · 时区未知</div>
  </div>
</header>

<main class="workspace">
  <div class="cdn-banner" id="cdn-banner">
    图表库加载失败：无法从 jsDelivr / unpkg / cdnjs 获取 Apache ECharts 5.5.1，
    请检查网络连接后刷新页面。下方汇总指标与明细表仍可正常查阅。
  </div>

  <!-- VIEW 1: 交易监控总览 -->
  <section class="view-section active" id="view-overview">
    <div class="page-bar">
      <div>
        <div class="page-eyebrow">SPC / P-Chart Monitoring</div>
        <h2 class="page-title">交易监控总览</h2>
        <p class="page-sub" id="ov-subtitle"></p>
      </div>
      <div class="page-tag" id="ov-meta"></div>
    </div>

    <div class="swiss-grid">
      <div class="card span-8">
        <div class="card-head">
          <div>
            <h3 class="card-title">每日欺诈率统计过程控制图（P 图）</h3>
            <p class="card-sub" id="ctrl-sub"></p>
          </div>
          <div class="controls">
            <div class="seg-group" id="ctrl-mode-group">
              <button class="seg-btn active" data-mode="adjusted" type="button">
                过离散校正
              </button>
              <button class="seg-btn" data-mode="classic" type="button">
                经典二项 3σ
              </button>
              <button class="seg-btn" data-mode="rolling" type="button">
                前 30 日滑动基线
              </button>
            </div>
            <label class="check-ctl">
              <input type="checkbox" id="ctrl-only-anom" />
              仅高亮异常点
            </label>
          </div>
        </div>
        <div class="stat-strip" id="ctrl-strip"></div>
        <div class="chart-box-ctrl" id="chart-control"></div>
      </div>

      <div class="side-stack span-4">
        <div class="card card-tight">
          <div class="card-head card-head-flush">
            <div>
              <h3 class="card-title">核心审计指标</h3>
              <p class="card-sub">全量样本口径汇总</p>
            </div>
            <span class="pill pill-indigo">ALL TXNS</span>
          </div>
          <div class="ledger-grid-2" id="ov-kpis"></div>
        </div>

        <div class="card card-tight" style="flex: 1;">
          <div class="card-head card-head-flush">
            <div>
              <h3 class="card-title">控制限口径对照与异常解读</h3>
              <p class="card-sub">三种检出标准横向校准</p>
            </div>
          </div>
          <div class="table-wrap table-wrap-flush">
            <table class="data-table" id="tbl-ctrl-compare"></table>
          </div>
          <div class="side-note" id="ov-diag"></div>
        </div>
      </div>
    </div>

    <div class="swiss-grid">
      <div class="card span-12">
        <div class="card-head">
          <div>
            <h3 class="card-title">每日交易量与欺诈损失金额趋势</h3>
            <p class="card-sub">
              朱红柱标识当前口径下的超限异常日；右轴为当日欺诈近似损失金额（千美元）
            </p>
          </div>
        </div>
        <div class="chart-box-vol" id="chart-volume"></div>
      </div>
    </div>

    <div class="swiss-grid">
      <div class="card span-12">
        <div class="card-head">
          <div>
            <h3 class="card-title">过离散校正超限异常日明细（25 天）</h3>
            <p class="card-sub">
              全部 25 天均为偏高超限（基线期 1 天，观测期 24 天），支持多字段排序
            </p>
          </div>
          <div class="controls">
            <select class="select-ctl" id="anom-sort">
              <option value="rate">按欺诈率降序</option>
              <option value="day">按相对日升序</option>
              <option value="amt">按欺诈金额降序</option>
            </select>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table" id="tbl-anomalies"></table>
        </div>
      </div>
    </div>
  </section>

  <!-- VIEW 2: 维度拆解与结构分解 -->
  <section class="view-section" id="view-dimensions">
    <div class="page-bar">
      <div>
        <div class="page-eyebrow">Association &amp; Kitagawa Decomposition</div>
        <h2 class="page-title">维度拆解与结构分解</h2>
        <p class="page-sub">
          11 维 Cramér's V 效应量与 BH-FDR 检验 · 分组 95% Wilson CI · 对称 Kitagawa 分解
        </p>
      </div>
      <div class="page-tag">n ≥ 500 · 完整块 Block 0–5</div>
    </div>

    <div class="swiss-grid">
      <div class="card span-5">
        <div class="card-head">
          <div>
            <h3 class="card-title">11 维 Cramér's V 关联强度排行</h3>
            <p class="card-sub">
              全部 11 维 BH-FDR 显著（p_adj &lt; 1e-77）；点击柱体切换右侧明细
            </p>
          </div>
        </div>
        <div class="chart-box-tall" id="chart-cramer"></div>
      </div>

      <div class="card span-7">
        <div class="card-head">
          <div>
            <h3 class="card-title" id="bd-title">维度分组拆解</h3>
            <p class="card-sub" id="bd-sub"></p>
          </div>
          <div class="controls">
            <select class="select-ctl" id="bd-dim-select"></select>
            <div class="seg-group" id="bd-mode-group">
              <button class="seg-btn active" data-bdmode="rate" type="button">
                欺诈率与 95% CI
              </button>
              <button class="seg-btn" data-bdmode="vol" type="button">
                样本量与损失占比
              </button>
            </div>
          </div>
        </div>
        <div class="chart-box-tall" id="chart-breakdown"></div>
      </div>
    </div>

    <div class="swiss-grid">
      <div class="card span-6">
        <div class="card-head">
          <div>
            <h3 class="card-title">完整块（Block 0→5）对称 Kitagawa 分解</h3>
            <p class="card-sub" id="kita-sub"></p>
          </div>
          <div class="controls">
            <div class="seg-group" id="kita-mode-group">
              <button class="seg-btn active" data-kmode="waterfall" type="button">
                0→5 总体瀑布
              </button>
              <button class="seg-btn" data-kmode="product" type="button">
                分产品贡献
              </button>
              <button class="seg-btn" data-kmode="trajectory" type="button">
                逐块轨迹
              </button>
            </div>
          </div>
        </div>
        <div class="chart-box-std" id="chart-kitagawa"></div>
      </div>

      <div class="card span-6">
        <div class="card-head">
          <div>
            <h3 class="card-title">月度（30 日块）产品结构占比与总体欺诈率</h3>
            <p class="card-sub">
              左轴为 5 类产品交易量堆叠占比，右轴为当期总体欺诈率曲线
            </p>
          </div>
          <div class="controls">
            <label class="check-ctl">
              <input type="checkbox" id="mix-inc-b6" />
              含不完整 Block 6（2天）
            </label>
          </div>
        </div>
        <div class="chart-box-std" id="chart-month-mix"></div>
      </div>
    </div>

    <div class="swiss-grid">
      <div class="card span-12">
        <div class="card-head">
          <div>
            <h3 class="card-title">产品汇总与混杂分层检验</h3>
            <p class="card-sub" id="strat-sub"></p>
          </div>
          <div class="controls">
            <div class="seg-group" id="strat-tab-group">
              <button class="seg-btn active" data-stab="product" type="button">
                产品汇总（5 类）
              </button>
              <button class="seg-btn" data-stab="strat" type="button">
                分层混杂检验（总体 / W / 非 W）
              </button>
            </div>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table" id="tbl-strat"></table>
        </div>
        <div class="callout" id="strat-callout"></div>
      </div>
    </div>
  </section>

  <!-- VIEW 3: 金额帕累托与邮箱设备 -->
  <section class="view-section" id="view-pareto">
    <div class="page-bar">
      <div>
        <div class="page-eyebrow">Loss Concentration &amp; Cross-Risk Matrix</div>
        <h2 class="page-title">金额帕累托与邮箱设备</h2>
        <p class="page-sub">
          ProductCD × card6 × amount_band 损失集中度 · 金额段风险曲线 · 邮箱 × 设备交叉热力
        </p>
      </div>
      <div class="page-tag">80% 损失覆盖线 · 36 组交叉矩阵</div>
    </div>

    <div class="swiss-grid">
      <div class="card span-8">
        <div class="card-head">
          <div>
            <h3 class="card-title">
              ProductCD × 卡类型 × 金额段 损失帕累托图（Top 20 组合）
            </h3>
            <p class="card-sub" id="par-sub"></p>
          </div>
        </div>
        <div class="chart-box-par" id="chart-pareto"></div>
      </div>

      <div class="side-stack span-4">
        <div class="card card-tight">
          <div class="card-head card-head-flush">
            <div>
              <h3 class="card-title">损失集中度指标</h3>
              <p class="card-sub">帕累托头部分布汇总</p>
            </div>
            <span class="pill pill-teal">PARETO 80</span>
          </div>
          <div class="ledger-grid-2" id="par-kpis"></div>
        </div>

        <div class="card card-tight" style="flex: 1;">
          <div class="card-head card-head-flush">
            <div>
              <h3 class="card-title">Top 5 核心损失组合</h3>
              <p class="card-sub">按欺诈损失金额占全量排序</p>
            </div>
          </div>
          <div class="top-list" id="par-top5"></div>
        </div>
      </div>
    </div>

    <div class="swiss-grid">
      <div class="card span-6">
        <div class="card-head">
          <div>
            <h3 class="card-title">交易金额区间欺诈损失与欺诈率</h3>
            <p class="card-sub" id="amt-sub">
              小额区间欺诈率更高，中高额区间承载主要绝对损失
            </p>
          </div>
        </div>
        <div class="chart-box-hm" id="chart-amount"></div>
      </div>

      <div class="card span-6">
        <div class="card-head">
          <div>
            <h3 class="card-title">付款邮箱组 × 设备类型交叉风险热力图</h3>
            <p class="card-sub">
              非缺失设备叠加特定邮箱域呈现显著风险分层
            </p>
          </div>
          <div class="controls">
            <div class="seg-group" id="hm-mode-group">
              <button class="seg-btn active" data-hmode="rate" type="button">
                欺诈率 (%)
              </button>
              <button class="seg-btn" data-hmode="amt" type="button">
                欺诈损失 ($k)
              </button>
            </div>
          </div>
        </div>
        <div class="chart-box-hm" id="chart-heatmap"></div>
      </div>
    </div>

    <div class="swiss-grid">
      <div class="card span-12">
        <div class="card-head">
          <div>
            <h3 class="card-title">邮箱域名 × 设备类型全量明细（36 组）</h3>
            <p class="card-sub">按欺诈损失金额降序排列，支持域名检索与设备筛选</p>
          </div>
          <div class="controls">
            <input
              type="text"
              class="search-ctl"
              id="ed-search"
              placeholder="筛选邮箱域名..."
            />
            <select class="select-ctl" id="ed-device">
              <option value="all">全部设备</option>
              <option value="mobile">移动端</option>
              <option value="desktop">桌面端</option>
              <option value="缺失">缺失</option>
            </select>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table" id="tbl-email-device"></table>
        </div>
      </div>
    </div>
  </section>

  <!-- VIEW 4: 规则回测与容量决策 -->
  <section class="view-section" id="view-rules">
    <div class="page-bar">
      <div>
        <div class="page-eyebrow">Rule Backtest &amp; Review Capacity</div>
        <h2 class="page-title">规则回测与容量决策</h2>
        <p class="page-sub" id="rule-subtitle"></p>
      </div>
      <div class="page-tag">发现期 Block 0–3 · 留出期 Block 4–6</div>
    </div>

    <div class="swiss-grid">
      <div class="card span-8">
        <div class="card-head">
          <div>
            <h3 class="card-title">2% / 3% / 5% 按日复核容量核心指标对比</h3>
            <p class="card-sub">
              精确率保持稳定，相对随机抽检具备多倍捕获增益
            </p>
          </div>
        </div>
        <div class="chart-box-cap" id="chart-capacity"></div>
      </div>

      <div class="side-stack span-4">
        <div class="card card-tight">
          <div class="card-head card-head-flush">
            <div>
              <h3 class="card-title">留出期参考指标</h3>
              <p class="card-sub">3% 日复核容量基准档</p>
            </div>
            <span class="pill pill-indigo">HOLDOUT</span>
          </div>
          <div class="ledger-grid-2" id="rule-kpis"></div>
        </div>

        <div class="card card-tight" style="flex: 1;">
          <div class="card-head card-head-flush">
            <div>
              <h3 class="card-title">策略冻结窗口与参数</h3>
              <p class="card-sub">来自 review_rule_policy.json</p>
            </div>
          </div>
          <div class="kv-list" id="rule-policy-kv"></div>
        </div>
      </div>
    </div>

    <div class="swiss-grid">
      <div class="card span-5">
        <div class="card-head">
          <div>
            <h3 class="card-title">捕获欺诈笔数 vs 随机基线 &amp; 挽回金额</h3>
            <p class="card-sub">左轴笔数对比，右轴捕获金额（千美元）</p>
          </div>
        </div>
        <div class="chart-box-gain" id="chart-cap-gain"></div>
      </div>

      <div class="card span-7" style="display: flex; flex-direction: column;">
        <div class="card-head">
          <div>
            <h3 class="card-title">容量档位决策矩阵（留出期 62 天）</h3>
            <p class="card-sub">复核工作量、捕获增益、金额覆盖与正常交易打扰对照</p>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table" id="tbl-cap-matrix"></table>
        </div>
        <div class="callout" id="rule-cap-note" style="margin-top: auto;"></div>
      </div>
    </div>

    <div class="swiss-grid">
      <div class="card span-12">
        <div class="card-head">
          <div>
            <h3 class="card-title">冻结的 11 条规则优先级队列明细</h3>
            <p class="card-sub" id="queue-sub"></p>
          </div>
          <div class="controls">
            <div class="seg-group" id="queue-cap-group">
              <button class="seg-btn" data-qcap="2pct" type="button">2% 容量</button>
              <button class="seg-btn active" data-qcap="3pct" type="button">
                3% 容量
              </button>
              <button class="seg-btn" data-qcap="5pct" type="button">5% 容量</button>
              <button class="seg-btn" data-qcap="uncapped" type="button">无上限</button>
            </div>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table" id="tbl-queue"></table>
        </div>
      </div>
    </div>

    <div class="swiss-grid">
      <div class="card span-12">
        <div class="card-head">
          <div>
            <h3 class="card-title">36 条候选规则发现期 vs 留出期精确率稳健性</h3>
            <p class="card-sub">
              对角虚线为无衰减基准（y = x）；气泡大小映射留出期金额覆盖率
            </p>
          </div>
        </div>
        <div class="chart-box-scatter" id="chart-backtest-scatter"></div>
      </div>
    </div>

    <div class="swiss-grid">
      <div class="card span-12">
        <div class="card-head">
          <div>
            <h3 class="card-title">规则集回测明细（36 条候选规则）</h3>
            <p class="card-sub">支持按冻结状态、衰减预警与关键字检索</p>
          </div>
          <div class="controls">
            <select class="select-ctl" id="bt-filter">
              <option value="all">全部 36 条</option>
              <option value="frozen">冻结队列（11 条）</option>
              <option value="decay">精确率衰减 Top 5</option>
            </select>
            <input
              type="text"
              class="search-ctl"
              id="bt-search"
              placeholder="筛选维度或条件..."
            />
          </div>
        </div>
        <div class="table-wrap table-scroll">
          <table class="data-table" id="tbl-backtest"></table>
        </div>
      </div>
    </div>
  </section>
</main>

<footer class="radar-footer">
  <span>RADAR · IEEE-CIS 聚合风控静态门户</span>
  <span>数据源：outputs/ 汇总报表 · 零敏感明细字段 · Apache ECharts 5.5.1</span>
</footer>
"""


JS_TEXT = """
(function () {
  "use strict";

  const DATA = window.__PORTAL_DATA__;
  const CHARTS = {};
  const C = {
    indigo: "#4338CA",
    indigoMid: "#6366F1",
    indigoSoft: "#818CF8",
    indigoPale: "#C7D2FE",
    crimson: "#E11D48",
    crimsonSoft: "#FDA4AF",
    teal: "#0D9488",
    tealLight: "#5EEAD4",
    amber: "#D97706",
    slate: "#64748B",
    slateLight: "#94A3B8",
    ink: "#0F172A",
    gridLine: "#E8ECF2",
    axisLine: "#CBD5E1"
  };

  const FONT_MONO = "'JetBrains Mono', Consolas, ui-monospace, monospace";
  const TIP_STYLE = {
    backgroundColor: "rgba(15, 23, 42, 0.96)",
    borderColor: "#334155",
    borderWidth: 1,
    textStyle: { color: "#F8FAFC", fontSize: 11.5 }
  };

  const dayMap = {};
  DATA.daily.forEach((d) => {
    dayMap[d.day] = d;
  });

  const state = {
    view: "overview",
    ctrlMode: "adjusted",
    onlyAnom: false,
    anomSort: "rate",
    dimKey: "ProductCD",
    bdMode: "rate",
    kitaMode: "waterfall",
    mixIncB6: false,
    stratTab: "product",
    hmMode: "rate",
    edSearch: "",
    edDevice: "all",
    queueCap: "3pct",
    btFilter: "all",
    btSearch: ""
  };

  const fmtInt = (n) => Number(n || 0).toLocaleString("en-US");
  const fmtPct = (v, d = 2) =>
    v === null || v === undefined ? "—" : (v * 100).toFixed(d) + "%";
  const fmtPp = (v, d = 2) => {
    if (v === null || v === undefined) return "—";
    const num = (v * 100).toFixed(d);
    return (v >= 0 ? "+" : "") + num + " pp";
  };
  const fmtMoney = (v) => {
    const n = Number(v || 0);
    if (Math.abs(n) >= 1e6) return "$" + (n / 1e6).toFixed(2) + "M";
    if (Math.abs(n) >= 1e3) return "$" + (n / 1e3).toFixed(1) + "k";
    return "$" + n.toFixed(0);
  };
  const fmtMoneyExact = (v) =>
    "$" + Number(v || 0).toLocaleString("en-US", { maximumFractionDigits: 0 });
  const fmtPval = (p) => {
    if (p === null || p === undefined) return "—";
    if (p === 0) return "< 1e-300";
    if (p < 0.0001) return p.toExponential(1);
    return p.toFixed(4);
  };
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  function getChart(id) {
    if (!window.echarts) return null;
    const el = document.getElementById(id);
    if (!el) return null;
    if (!CHARTS[id]) {
      CHARTS[id] = window.echarts.init(el, null, { renderer: "canvas" });
    }
    return CHARTS[id];
  }

  function setChart(id, option) {
    const chart = getChart(id);
    if (!chart) return;
    chart.setOption(option, true);
  }

  function resizeVisibleCharts() {
    Object.values(CHARTS).forEach((ch) => {
      try {
        ch.resize();
      } catch (_e) {}
    });
  }

  function updateHeaderScope(viewName) {
    const m = DATA.meta;
    const chip = document.getElementById("chip-txns");
    if (chip) {
      chip.innerHTML =
        '<span class="chip-dot dot-indigo"></span>' + fmtInt(m.total_tx) + " txns";
    }
    const scopes = {
      overview:
        "D1–" + m.days + " · σz = " + m.monitoring.sigma_z.toFixed(2) + " · 时区未知",
      dimensions: "11 dims · n ≥ 500 · BH-FDR",
      pareto: m.pareto_80_combos + " / " + m.pareto_total_combos + " 组合覆 80% 损失",
      rules: "Block 0–3 → 4–6 · " + m.rule_queue_size + " / " + m.rule_candidates + " 规则"
    };
    const scopeEl = document.getElementById("nav-scope");
    if (scopeEl) scopeEl.textContent = scopes[viewName] || "";
  }

  function renderLedger(elId, items) {
    document.getElementById(elId).innerHTML = items
      .map(
        (k) =>
          '<div class="ledger-cell" style="--accent:' + k.accent + '">' +
          '<div class="ledger-label"><span class="ledger-dot"></span>' +
          esc(k.label) + "</div>" +
          '<div class="ledger-val">' + esc(k.value) + "</div>" +
          '<div class="ledger-foot">' + esc(k.foot) + "</div></div>"
      )
      .join("");
  }

  function renderOverviewStatic() {
    const m = DATA.meta;
    const mon = m.monitoring;
    document.getElementById("ov-subtitle").textContent =
      "前 " + mon.baseline_days + " 天基线 " + fmtPct(mon.baseline_rate) +
      "（σz = " + mon.sigma_z.toFixed(2) + "）。过离散校正检出 " +
      mon.adjusted.days + " 天超限（全部偏高）；经典二项 3σ 会报 " +
      mon.classic.days + " 天，滑动基线检出 " + mon.rolling.days + " 天。";
    document.getElementById("ov-meta").textContent =
      "D1–" + m.days + " · 基线 " + mon.baseline_days + " 天 · 时区未知";

    renderLedger("ov-kpis", [
      {
        label: "总交易笔数",
        value: fmtInt(m.total_tx),
        foot: "总额 " + fmtMoney(m.tx_amount),
        accent: C.indigo
      },
      {
        label: "欺诈交易笔数",
        value: fmtInt(m.fraud_tx),
        foot: "日均 " + (m.fraud_tx / m.days).toFixed(1) + " 笔",
        accent: C.crimson
      },
      {
        label: "总体欺诈率",
        value: fmtPct(m.fraud_rate),
        foot: m.fraud_amt_bp.toFixed(1) + " bp 金额率",
        accent: C.indigo
      },
      {
        label: "欺诈损失近似",
        value: fmtMoney(m.fraud_amount),
        foot: fmtMoneyExact(m.fraud_amount),
        accent: C.amber
      },
      {
        label: "过离散超限日",
        value: m.anomaly_days + " 天",
        foot: "基线 " + mon.adjusted.baseline_alerts +
          " · 观测 " + mon.adjusted.after_baseline_alerts,
        accent: C.crimson
      },
      {
        label: "过离散系数 σz",
        value: mon.sigma_z.toFixed(2),
        foot: "基线率 " + fmtPct(mon.baseline_rate),
        accent: C.teal
      }
    ]);

    const peak = DATA.anomalies.slice().sort((a, b) => b.rate - a.rate)[0];
    const maxAmtDay = DATA.anomalies.slice().sort((a, b) => b.amt - a.amt)[0];
    const rollOverlap = DATA.anomalies.filter((a) => a.roll_anom).length;
    document.getElementById("ov-diag").innerHTML =
      "<strong>异常解读：</strong>" +
      "校正后最高欺诈率出现于第 <strong>" + peak.day + "</strong> 天（<strong>" +
      fmtPct(peak.rate) + "</strong>，超上限 <strong>" +
      fmtPp(peak.rate - peak.upper) + "</strong>）；" +
      "单日最大欺诈金额为第 <strong>" + maxAmtDay.day + "</strong> 天（<strong>" +
      fmtMoneyExact(maxAmtDay.amt) + "</strong>）。" +
      "其中 <strong>" + rollOverlap + "</strong> 天在前 30 日滑动基线下仍触发超限。";
  }

  function renderCtrlCompareTable() {
    const mon = DATA.meta.monitoring;
    const rows = [
      { key: "adjusted", name: "过离散校正", s: mon.adjusted },
      { key: "classic", name: "经典二项 3σ", s: mon.classic },
      { key: "rolling", name: "滑动基线", s: mon.rolling }
    ];
    const head =
      "<thead><tr><th>检验口径</th><th class='r'>超限</th>" +
      "<th class='r'>偏高</th><th class='r'>基线</th><th class='r'>后续</th></tr></thead>";
    const body = rows
      .map((r) => {
        const cls = state.ctrlMode === r.key ? ' class="row-active"' : "";
        return (
          "<tr" + cls + "><td class='strong-ink'>" + r.name + "</td>" +
          "<td class='r mono'><strong>" + r.s.days + "</strong></td>" +
          "<td class='r mono'>" + r.s.high_days + "</td>" +
          "<td class='r mono'>" + r.s.baseline_alerts + "</td>" +
          "<td class='r mono'>" + r.s.after_baseline_alerts + "</td></tr>"
        );
      })
      .join("");
    document.getElementById("tbl-ctrl-compare").innerHTML =
      head + "<tbody>" + body + "</tbody>";
  }

  function renderControlCharts() {
    const mode = state.ctrlMode;
    const mon = DATA.meta.monitoring;
    const stat = mon[mode];
    const modeNames = {
      adjusted: "过离散校正 P 图（σz = " + mon.sigma_z.toFixed(2) + "）",
      classic: "经典二项 3σ 控制图（σz = 1.00，未校正日间波动）",
      rolling: "前 30 日滑动基线 P 图（第 31–182 天有效，动态 σz）"
    };
    document.getElementById("ctrl-sub").textContent = modeNames[mode];
    document.getElementById("ctrl-strip").innerHTML =
      "<span>超限 <strong>" + stat.days + " 天</strong></span>" +
      "<span>偏高 <strong>" + stat.high_days + " 天</strong></span>" +
      "<span>基线期内 <strong>" + stat.baseline_alerts + " 天</strong></span>" +
      "<span>观测期 <strong>" + stat.after_baseline_alerts + " 天</strong></span>" +
      (mode === "rolling"
        ? "<span>σz 区间 <strong>" + mon.rolling_sigma_z_min.toFixed(2) + "–" +
          mon.rolling_sigma_z_max.toFixed(2) + "</strong></span>"
        : "<span>固定基线 <strong>" + fmtPct(mon.baseline_rate) + "</strong></span>");

    renderCtrlCompareTable();

    const days = DATA.daily.map((d) => d.day);
    const getUpper = (d) =>
      mode === "adjusted" ? d.hi : mode === "classic" ? d.c_hi : d.r_hi;
    const getLower = (d) =>
      mode === "adjusted" ? d.lo : mode === "classic" ? d.c_lo : d.r_lo;
    const getBase = (d) => (mode === "rolling" ? d.r_base : d.base_rate);
    const isAnom = (d) =>
      mode === "adjusted" ? d.a_adj : mode === "classic" ? d.a_cls : d.a_rol;

    const normalPts = [];
    const anomPts = [];
    DATA.daily.forEach((d) => {
      const pt = [d.day - 1, +(d.rate * 100).toFixed(3)];
      if (isAnom(d)) {
        anomPts.push(pt);
      } else if (!state.onlyAnom) {
        normalPts.push(pt);
      }
    });

    const uclData = DATA.daily.map((d) => {
      const v = getUpper(d);
      return v === null ? null : +(v * 100).toFixed(3);
    });
    const lclData = DATA.daily.map((d) => {
      const v = getLower(d);
      return v === null ? null : +(v * 100).toFixed(3);
    });
    const baseData = DATA.daily.map((d) => {
      const v = getBase(d);
      return v === null ? null : +(v * 100).toFixed(3);
    });
    const roll7Data = DATA.daily.map((d) => +(d.roll7 * 100).toFixed(3));

    const ctrlOpt = {
      animationDuration: 320,
      tooltip: {
        trigger: "axis",
        confine: true,
        ...TIP_STYLE,
        formatter: (params) => {
          if (!params || !params.length) return "";
          const d = dayMap[Number(params[0].axisValue)];
          if (!d) return "";
          const u = getUpper(d);
          const l = getLower(d);
          const b = getBase(d);
          const flag = isAnom(d)
            ? '<span style="color:#FDA4AF;font-weight:600">超限异常</span>'
            : '<span style="color:#5EEAD4">正常范围</span>';
          return (
            '<div style="font-weight:600;margin-bottom:4px">第 ' +
            d.day + " 天 · " + flag + "</div>" +
            "交易 / 欺诈：<b>" + fmtInt(d.n) + " / " + fmtInt(d.frauds) + "</b><br/>" +
            "当日欺诈率：<b>" + fmtPct(d.rate) + "</b><br/>" +
            "7 日滚动均值：<b>" + fmtPct(d.roll7) + "</b><br/>" +
            "基线 / 控制限：<b>" + fmtPct(b) + "</b> [" +
            fmtPct(l) + ", " + fmtPct(u) + "]<br/>" +
            "欺诈金额：<b>" + fmtMoneyExact(d.amt) + "</b>"
          );
        }
      },
      legend: {
        top: 4,
        left: "center",
        itemWidth: 13,
        itemHeight: 8,
        itemGap: 14,
        textStyle: { color: "#475569", fontSize: 11 }
      },
      grid: { top: 46, left: 52, right: 20, bottom: 48 },
      xAxis: {
        type: "category",
        data: days,
        name: "相对天",
        nameLocation: "middle",
        nameGap: 26,
        nameTextStyle: { color: C.slate, fontSize: 11 },
        axisLine: { lineStyle: { color: C.axisLine } },
        axisTick: { show: false },
        axisLabel: { color: C.slate, fontSize: 10.5, fontFamily: FONT_MONO, interval: 14 }
      },
      yAxis: {
        type: "value",
        name: "欺诈率 (%)",
        nameGap: 10,
        nameTextStyle: { color: C.slate, fontSize: 10.5, align: "left" },
        min: 0,
        max: 8,
        axisLabel: {
          color: C.slate,
          fontSize: 10.5,
          fontFamily: FONT_MONO,
          formatter: "{value}%"
        },
        splitLine: { lineStyle: { color: C.gridLine } }
      },
      series: [
        {
          name: "控制上限 (UCL)",
          type: "line",
          data: uclData,
          showSymbol: false,
          lineStyle: { color: C.indigoSoft, width: 1.4, type: "dashed" },
          itemStyle: { color: C.indigoSoft },
          z: 2
        },
        {
          name: "控制下限 (LCL)",
          type: "line",
          data: lclData,
          showSymbol: false,
          lineStyle: { color: C.slateLight, width: 1.1, type: "dotted" },
          itemStyle: { color: C.slateLight },
          z: 2
        },
        {
          name: "基线率",
          type: "line",
          data: baseData,
          showSymbol: false,
          lineStyle: { color: C.slate, width: 1.2, type: "dashed" },
          itemStyle: { color: C.slate },
          markArea: {
            silent: true,
            itemStyle: { color: "rgba(67, 56, 202, 0.045)" },
            label: {
              show: true,
              position: "insideTop",
              distance: 6,
              color: C.indigo,
              fontSize: 10.5,
              fontFamily: FONT_MONO,
              formatter: "BASELINE D1–30"
            },
            data: [[{ xAxis: 0 }, { xAxis: 29 }]]
          },
          z: 1
        },
        {
          name: "7 日均值",
          type: "line",
          data: roll7Data,
          smooth: 0.2,
          showSymbol: false,
          lineStyle: { color: C.amber, width: 2 },
          itemStyle: { color: C.amber },
          z: 4
        },
        {
          name: "常规日",
          type: "scatter",
          data: normalPts,
          symbolSize: 5,
          itemStyle: {
            color: C.indigo,
            opacity: 0.65,
            borderColor: "#FFFFFF",
            borderWidth: 0.7
          },
          z: 5
        },
        {
          name: "超限异常",
          type: "scatter",
          data: anomPts,
          symbolSize: 8.5,
          itemStyle: {
            color: C.crimson,
            borderColor: "#FFFFFF",
            borderWidth: 1.4
          },
          z: 8
        }
      ]
    };
    setChart("chart-control", ctrlOpt);

    const volOpt = {
      animationDuration: 280,
      tooltip: {
        trigger: "axis",
        confine: true,
        ...TIP_STYLE,
        formatter: (params) => {
          if (!params || !params.length) return "";
          const d = dayMap[Number(params[0].axisValue)];
          if (!d) return "";
          return (
            "<b>第 " + d.day + " 天</b><br/>" +
            "交易笔数：<b>" + fmtInt(d.n) + "</b><br/>" +
            "欺诈笔数：<b>" + fmtInt(d.frauds) + "</b>（" + fmtPct(d.rate) + "）<br/>" +
            "欺诈金额：<b>" + fmtMoneyExact(d.amt) + "</b>"
          );
        }
      },
      legend: {
        top: 4,
        left: "center",
        itemWidth: 13,
        itemHeight: 8,
        itemGap: 18,
        textStyle: { color: "#475569", fontSize: 11 }
      },
      grid: { top: 44, left: 60, right: 62, bottom: 32 },
      xAxis: {
        type: "category",
        data: days,
        axisLine: { lineStyle: { color: C.axisLine } },
        axisTick: { show: false },
        axisLabel: { color: C.slate, fontSize: 10.5, fontFamily: FONT_MONO, interval: 11 }
      },
      yAxis: [
        {
          type: "value",
          name: "交易笔数",
          nameGap: 10,
          nameTextStyle: { color: C.slate, fontSize: 10.5 },
          axisLabel: { color: C.slate, fontSize: 10.5, fontFamily: FONT_MONO },
          splitLine: { lineStyle: { color: C.gridLine } }
        },
        {
          type: "value",
          name: "欺诈金额 ($k)",
          nameGap: 10,
          nameTextStyle: { color: C.slate, fontSize: 10.5 },
          axisLabel: {
            color: C.slate,
            fontSize: 10.5,
            fontFamily: FONT_MONO,
            formatter: "${value}k"
          },
          splitLine: { show: false }
        }
      ],
      series: [
        {
          name: "每日交易量（异常日标红）",
          type: "bar",
          barMaxWidth: 6,
          data: DATA.daily.map((d) => ({
            value: d.n,
            itemStyle: {
              color: isAnom(d) ? C.crimson : C.indigoPale,
              borderRadius: [1, 1, 0, 0]
            }
          }))
        },
        {
          name: "当日欺诈金额 ($k)",
          type: "line",
          yAxisIndex: 1,
          showSymbol: false,
          smooth: 0.15,
          lineStyle: { color: C.indigo, width: 1.6 },
          itemStyle: { color: C.indigo },
          data: DATA.daily.map((d) => +(d.amt / 1000).toFixed(2))
        }
      ]
    };
    setChart("chart-volume", volOpt);
  }

  function renderAnomaliesTable() {
    const rows = DATA.anomalies.slice();
    if (state.anomSort === "rate") {
      rows.sort((a, b) => b.rate - a.rate);
    } else if (state.anomSort === "amt") {
      rows.sort((a, b) => b.amt - a.amt);
    } else {
      rows.sort((a, b) => a.day - b.day);
    }
    const head =
      "<thead><tr>" +
      "<th>相对日</th><th class='r'>交易笔数</th><th class='r'>欺诈笔数</th>" +
      "<th class='r'>当日欺诈率</th><th class='r'>校正上限 UCL</th>" +
      "<th class='r'>超限幅度</th><th class='r'>7 日均值</th>" +
      "<th class='r'>欺诈金额</th><th>阶段 / 滑动基线</th></tr></thead>";
    const body = rows
      .map((r) => {
        const over = r.rate - r.upper;
        const stage = r.in_base
          ? '<span class="pill pill-amber">基线期</span>'
          : '<span class="pill pill-slate">观测期</span>';
        const rollTag = r.roll_anom
          ? ' <span class="pill pill-crimson">滑动亦超限</span>'
          : "";
        return (
          "<tr><td class='mono strong-ink'>D" + String(r.day).padStart(3, "0") + "</td>" +
          "<td class='r mono'>" + fmtInt(r.n) + "</td>" +
          "<td class='r mono'>" + fmtInt(r.frauds) + "</td>" +
          "<td class='r mono'><strong style='color:" + C.crimson + "'>" +
          fmtPct(r.rate) + "</strong></td>" +
          "<td class='r mono'>" + fmtPct(r.upper) + "</td>" +
          "<td class='r mono'>" + fmtPp(over) + "</td>" +
          "<td class='r mono'>" + fmtPct(r.roll7) + "</td>" +
          "<td class='r mono'>" + fmtMoneyExact(r.amt) + "</td>" +
          "<td>" + stage + rollTag + "</td></tr>"
        );
      })
      .join("");
    document.getElementById("tbl-anomalies").innerHTML =
      head + "<tbody>" + body + "</tbody>";
  }

  function initDimControls() {
    const sel = document.getElementById("bd-dim-select");
    sel.innerHTML = DATA.associations
      .map(
        (a) =>
          '<option value="' + esc(a.dim) + '">' +
          esc(a.label) + " (" + a.groups + "组)</option>"
      )
      .join("");
    sel.value = state.dimKey;
  }

  function renderCramerChart() {
    const items = DATA.associations.slice().reverse();
    const opt = {
      animationDuration: 320,
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        confine: true,
        ...TIP_STYLE,
        formatter: (params) => {
          const item = items[params[0].dataIndex];
          return (
            "<b>" + esc(item.label) + "</b> (" + esc(item.dim) + ")<br/>" +
            "Cramér's V：<b>" + item.v.toFixed(4) + "</b><br/>" +
            "分组数：<b>" + item.groups + "</b><br/>" +
            "BH-FDR p_adj：<b>" + fmtPval(item.fdr) + "</b>" +
            (item.sparse ? "<br/>提示：存在稀疏期望频数单元格" : "")
          );
        }
      },
      grid: { top: 20, left: 102, right: 58, bottom: 48 },
      xAxis: {
        type: "value",
        name: "Cramér's V",
        nameLocation: "middle",
        nameGap: 26,
        nameTextStyle: { color: C.slate, fontSize: 11 },
        max: 0.2,
        axisLabel: { color: C.slate, fontSize: 10.5, fontFamily: FONT_MONO },
        splitLine: { lineStyle: { color: C.gridLine } }
      },
      yAxis: {
        type: "category",
        data: items.map((x) => x.label),
        axisLine: { lineStyle: { color: C.axisLine } },
        axisTick: { show: false },
        axisLabel: { color: C.ink, fontSize: 11 }
      },
      series: [
        {
          name: "Cramér's V",
          type: "bar",
          barMaxWidth: 18,
          data: items.map((x) => ({
            value: +x.v.toFixed(4),
            itemStyle: {
              color:
                x.dim === state.dimKey
                  ? C.crimson
                  : x.v >= 0.1
                    ? C.indigo
                    : x.v >= 0.06
                      ? C.indigoSoft
                      : C.slateLight,
              borderRadius: [0, 3, 3, 0]
            }
          })),
          label: {
            show: true,
            position: "right",
            fontSize: 10.5,
            fontFamily: FONT_MONO,
            color: "#334155",
            formatter: (p) => Number(p.value).toFixed(4)
          }
        }
      ]
    };
    setChart("chart-cramer", opt);
    const ch = getChart("chart-cramer");
    if (ch && !ch._boundClick) {
      ch._boundClick = true;
      ch.on("click", (params) => {
        const list = DATA.associations.slice().reverse();
        const picked = list[params.dataIndex];
        if (picked) {
          state.dimKey = picked.dim;
          document.getElementById("bd-dim-select").value = picked.dim;
          renderCramerChart();
          renderBreakdownChart();
        }
      });
    }
  }

  function renderBreakdownChart() {
    const dim = state.dimKey;
    const assoc = DATA.associations.find((x) => x.dim === dim);
    const rows = DATA.breakdown[dim] || [];
    const basePct = +(DATA.meta.fraud_rate * 100).toFixed(2);
    document.getElementById("bd-title").textContent =
      (assoc ? assoc.label : dim) + " — 分组拆解";
    document.getElementById("bd-sub").textContent =
      "Cramér's V = " + (assoc ? assoc.v.toFixed(4) : "—") +
      " · " + rows.length + " 个有效分组（n ≥ 500）· 总体 " + basePct.toFixed(2) + "%";

    const labels = rows.map((r) => r.label);
    const rotateX = labels.length > 8 ? 35 : 0;
    const bottomPad = rotateX > 0 ? 72 : 42;

    if (state.bdMode === "rate") {
      const opt = {
        animationDuration: 280,
        tooltip: {
          trigger: "axis",
          axisPointer: { type: "shadow" },
          confine: true,
          ...TIP_STYLE,
          formatter: (params) => {
            const r = rows[params[0].dataIndex];
            if (!r) return "";
            return (
              "<b>" + esc(r.label) + "</b><br/>" +
              "欺诈率：<b>" + fmtPct(r.rate) + "</b>（95% CI " +
              fmtPct(r.lo) + " – " + fmtPct(r.hi) + "）<br/>" +
              "Lift：<b>" + r.lift.toFixed(2) + "x</b><br/>" +
              "交易 / 欺诈：<b>" + fmtInt(r.n) + " / " + fmtInt(r.frauds) + "</b><br/>" +
              "欺诈损失：<b>" + fmtMoneyExact(r.amt) + "</b>（" +
              fmtPct(r.loss_share) + "）"
            );
          }
        },
        legend: {
          top: 4,
          left: "center",
          itemWidth: 12,
          itemHeight: 8,
          textStyle: { color: "#475569", fontSize: 11 }
        },
        grid: { top: 44, left: 54, right: 24, bottom: bottomPad },
        xAxis: {
          type: "category",
          data: labels,
          axisLine: { lineStyle: { color: C.axisLine } },
          axisTick: { show: false },
          axisLabel: { color: "#334155", fontSize: 10.5, interval: 0, rotate: rotateX }
        },
        yAxis: {
          type: "value",
          name: "欺诈率 (%)",
          nameGap: 10,
          nameTextStyle: { color: C.slate, fontSize: 10.5 },
          axisLabel: {
            color: C.slate,
            fontSize: 10.5,
            fontFamily: FONT_MONO,
            formatter: "{value}%"
          },
          splitLine: { lineStyle: { color: C.gridLine } }
        },
        series: [
          {
            name: "分组欺诈率（高风险标红）",
            type: "bar",
            barMaxWidth: 28,
            data: rows.map((r) => ({
              value: +(r.rate * 100).toFixed(2),
              itemStyle: {
                color: r.lift >= 1.2 ? C.crimson : r.lift >= 1.0 ? C.amber : C.indigo,
                borderRadius: [3, 3, 0, 0]
              }
            })),
            markLine: {
              symbol: "none",
              silent: true,
              lineStyle: { color: C.slate, type: "dashed", width: 1.2 },
              label: {
                formatter: "总体 " + basePct.toFixed(2) + "%",
                position: "insideEndTop",
                color: C.slate,
                fontSize: 10.5,
                fontFamily: FONT_MONO
              },
              data: [{ yAxis: basePct }]
            }
          },
          {
            name: "95% Wilson CI",
            type: "custom",
            silent: true,
            itemStyle: { color: C.ink },
            renderItem: (_params, api) => {
              const x = api.coord([api.value(0), 0])[0];
              const yLo = api.coord([0, api.value(1)])[1];
              const yHi = api.coord([0, api.value(2)])[1];
              return {
                type: "group",
                children: [
                  {
                    type: "line",
                    shape: { x1: x, y1: yLo, x2: x, y2: yHi },
                    style: { stroke: C.ink, lineWidth: 1.4 }
                  },
                  {
                    type: "line",
                    shape: { x1: x - 4, y1: yLo, x2: x + 4, y2: yLo },
                    style: { stroke: C.ink, lineWidth: 1.4 }
                  },
                  {
                    type: "line",
                    shape: { x1: x - 4, y1: yHi, x2: x + 4, y2: yHi },
                    style: { stroke: C.ink, lineWidth: 1.4 }
                  }
                ]
              };
            },
            data: rows.map((r, i) => [
              i,
              +(r.lo * 100).toFixed(3),
              +(r.hi * 100).toFixed(3)
            ]),
            z: 6
          }
        ]
      };
      setChart("chart-breakdown", opt);
    } else {
      const opt = {
        animationDuration: 280,
        tooltip: {
          trigger: "axis",
          axisPointer: { type: "shadow" },
          confine: true,
          ...TIP_STYLE,
          formatter: (params) => {
            const r = rows[params[0].dataIndex];
            if (!r) return "";
            return (
              "<b>" + esc(r.label) + "</b><br/>" +
              "交易笔数：<b>" + fmtInt(r.n) + "</b><br/>" +
              "欺诈笔数：<b>" + fmtInt(r.frauds) + "</b>（" + fmtPct(r.rate) + "）<br/>" +
              "损失金额：<b>" + fmtMoneyExact(r.amt) + "</b><br/>" +
              "占总损失：<b>" + fmtPct(r.loss_share) + "</b>"
            );
          }
        },
        legend: {
          top: 4,
          left: "center",
          textStyle: { color: "#475569", fontSize: 11 }
        },
        grid: { top: 44, left: 60, right: 56, bottom: bottomPad },
        xAxis: {
          type: "category",
          data: labels,
          axisLine: { lineStyle: { color: C.axisLine } },
          axisTick: { show: false },
          axisLabel: { color: "#334155", fontSize: 10.5, interval: 0, rotate: rotateX }
        },
        yAxis: [
          {
            type: "value",
            name: "交易量 (k)",
            nameGap: 10,
            nameTextStyle: { color: C.slate, fontSize: 10.5 },
            axisLabel: {
              color: C.slate,
              fontSize: 10.5,
              fontFamily: FONT_MONO,
              formatter: "{value}k"
            },
            splitLine: { lineStyle: { color: C.gridLine } }
          },
          {
            type: "value",
            name: "损失占比 (%)",
            nameGap: 10,
            nameTextStyle: { color: C.slate, fontSize: 10.5 },
            axisLabel: {
              color: C.slate,
              fontSize: 10.5,
              fontFamily: FONT_MONO,
              formatter: "{value}%"
            },
            splitLine: { show: false }
          }
        ],
        series: [
          {
            name: "样本量 (千笔)",
            type: "bar",
            barMaxWidth: 28,
            itemStyle: { color: C.indigoPale, borderRadius: [3, 3, 0, 0] },
            data: rows.map((r) => +(r.n / 1000).toFixed(2))
          },
          {
            name: "损失金额占比 (%)",
            type: "line",
            yAxisIndex: 1,
            symbol: "circle",
            symbolSize: 6.5,
            lineStyle: { color: C.indigo, width: 2 },
            itemStyle: { color: C.indigo },
            data: rows.map((r) => +(r.loss_share * 100).toFixed(2))
          }
        ]
      };
      setChart("chart-breakdown", opt);
    }
  }

  function renderKitagawaChart() {
    const k = DATA.kitagawa;
    document.getElementById("kita-sub").textContent =
      "Block " + k.first_block + " (" + fmtPct(k.first_rate) + ") → Block " +
      k.last_block + " (" + fmtPct(k.last_rate) + ")：" + fmtPp(k.total_change) +
      " = 结构 " + fmtPp(k.structure_effect) + " + 费率 " + fmtPp(k.rate_effect);

    if (state.kitaMode === "waterfall") {
      const r0 = +(k.first_rate * 100).toFixed(3);
      const sEff = +(k.structure_effect * 100).toFixed(3);
      const rEff = +(k.rate_effect * 100).toFixed(3);
      const r1 = +(k.last_rate * 100).toFixed(3);
      const afterStruct = +(r0 + sEff).toFixed(3);

      const baseBar = [0, Math.min(r0, afterStruct), Math.min(afterStruct, r1), 0];
      const valBar = [
        { value: r0, itemStyle: { color: C.indigo, borderRadius: [3, 3, 0, 0] } },
        {
          value: Math.abs(sEff),
          raw: sEff,
          itemStyle: { color: sEff <= 0 ? C.teal : C.crimson, borderRadius: 3 }
        },
        {
          value: Math.abs(rEff),
          raw: rEff,
          itemStyle: { color: rEff <= 0 ? C.teal : C.crimson, borderRadius: 3 }
        },
        { value: r1, itemStyle: { color: "#312E81", borderRadius: [3, 3, 0, 0] } }
      ];
      const opt = {
        animationDuration: 320,
        tooltip: {
          trigger: "axis",
          axisPointer: { type: "shadow" },
          confine: true,
          ...TIP_STYLE,
          formatter: (params) => {
            const p = params[1];
            if (!p) return "";
            const d = valBar[p.dataIndex];
            const txt =
              d.raw !== undefined
                ? (d.raw >= 0 ? "+" : "") + d.raw.toFixed(2) + " pp"
                : d.value.toFixed(2) + "%";
            return "<b>" + p.name + "</b><br/>数值：<b>" + txt + "</b>";
          }
        },
        grid: { top: 40, left: 54, right: 24, bottom: 48 },
        xAxis: {
          type: "category",
          data: [
            "Block 0 基准",
            "结构效应 (组合)",
            "费率效应 (内生)",
            "Block 5 期末"
          ],
          axisLine: { lineStyle: { color: C.axisLine } },
          axisTick: { show: false },
          axisLabel: { color: "#334155", fontSize: 11, interval: 0 }
        },
        yAxis: {
          type: "value",
          name: "欺诈率 (%)",
          nameGap: 10,
          nameTextStyle: { color: C.slate, fontSize: 10.5 },
          max: 4.5,
          axisLabel: {
            color: C.slate,
            fontSize: 10.5,
            fontFamily: FONT_MONO,
            formatter: "{value}%"
          },
          splitLine: { lineStyle: { color: C.gridLine } }
        },
        series: [
          {
            name: "支撑",
            type: "bar",
            stack: "wf",
            silent: true,
            itemStyle: { color: "transparent" },
            data: baseBar
          },
          {
            name: "数值",
            type: "bar",
            stack: "wf",
            barMaxWidth: 44,
            data: valBar,
            label: {
              show: true,
              position: "top",
              fontSize: 11,
              fontWeight: 600,
              fontFamily: FONT_MONO,
              color: C.ink,
              formatter: (p) => {
                const d = valBar[p.dataIndex];
                if (d.raw !== undefined) {
                  return (d.raw >= 0 ? "+" : "") + d.raw.toFixed(2) + " pp";
                }
                return d.value.toFixed(2) + "%";
              }
            }
          }
        ]
      };
      setChart("chart-kitagawa", opt);
    } else if (state.kitaMode === "product") {
      const prods = k.products;
      const opt = {
        animationDuration: 280,
        tooltip: {
          trigger: "axis",
          axisPointer: { type: "shadow" },
          confine: true,
          ...TIP_STYLE,
          formatter: (params) => {
            const p = prods[params[0].dataIndex];
            return (
              "<b>产品 " + p.product + "</b>（Block 0→5）<br/>" +
              "占比变化：" + fmtPct(p.w0) + " → " + fmtPct(p.w1) + "<br/>" +
              "欺诈率变化：" + fmtPct(p.r0) + " → " + fmtPct(p.r1) + "<br/>" +
              "结构效应：<b>" + fmtPp(p.struct) + "</b><br/>" +
              "费率效应：<b>" + fmtPp(p.rate) + "</b>"
            );
          }
        },
        legend: {
          top: 4,
          left: "center",
          textStyle: { color: "#475569", fontSize: 11 }
        },
        grid: { top: 44, left: 54, right: 24, bottom: 44 },
        xAxis: {
          type: "category",
          data: prods.map((p) => "产品 " + p.product),
          axisLine: { lineStyle: { color: C.axisLine } },
          axisTick: { show: false },
          axisLabel: { color: "#334155", fontSize: 11, interval: 0 }
        },
        yAxis: {
          type: "value",
          name: "贡献 (pp)",
          nameGap: 10,
          nameTextStyle: { color: C.slate, fontSize: 10.5 },
          axisLabel: { color: C.slate, fontSize: 10.5, fontFamily: FONT_MONO },
          splitLine: { lineStyle: { color: C.gridLine } }
        },
        series: [
          {
            name: "结构效应 (pp)",
            type: "bar",
            barMaxWidth: 22,
            itemStyle: { color: C.teal, borderRadius: [2, 2, 0, 0] },
            data: prods.map((p) => +(p.struct * 100).toFixed(3))
          },
          {
            name: "费率效应 (pp)",
            type: "bar",
            barMaxWidth: 22,
            itemStyle: { color: C.crimson, borderRadius: [2, 2, 0, 0] },
            data: prods.map((p) => +(p.rate * 100).toFixed(3))
          }
        ]
      };
      setChart("chart-kitagawa", opt);
    } else {
      const tr = k.trajectory;
      const opt = {
        animationDuration: 280,
        tooltip: {
          trigger: "axis",
          axisPointer: { type: "shadow" },
          confine: true,
          ...TIP_STYLE,
          formatter: (params) => {
            const t = tr[params[0].dataIndex];
            return (
              "<b>" + t.label + "</b><br/>" +
              "欺诈率：" + fmtPct(t.r0) + " → " + fmtPct(t.r1) + "<br/>" +
              "总变化：<b>" + fmtPp(t.total) + "</b><br/>" +
              "结构效应：<b>" + fmtPp(t.struct) + "</b><br/>" +
              "费率效应：<b>" + fmtPp(t.rate) + "</b>"
            );
          }
        },
        legend: {
          top: 4,
          left: "center",
          textStyle: { color: "#475569", fontSize: 11 }
        },
        grid: { top: 44, left: 54, right: 24, bottom: 44 },
        xAxis: {
          type: "category",
          data: tr.map((t) => t.label),
          axisLine: { lineStyle: { color: C.axisLine } },
          axisTick: { show: false },
          axisLabel: { color: "#334155", fontSize: 10.5, fontFamily: FONT_MONO, interval: 0 }
        },
        yAxis: {
          type: "value",
          name: "变化 (pp)",
          nameGap: 10,
          nameTextStyle: { color: C.slate, fontSize: 10.5 },
          axisLabel: { color: C.slate, fontSize: 10.5, fontFamily: FONT_MONO },
          splitLine: { lineStyle: { color: C.gridLine } }
        },
        series: [
          {
            name: "结构效应 (pp)",
            type: "bar",
            barMaxWidth: 20,
            itemStyle: { color: C.teal, borderRadius: [2, 2, 0, 0] },
            data: tr.map((t) => +(t.struct * 100).toFixed(3))
          },
          {
            name: "费率效应 (pp)",
            type: "bar",
            barMaxWidth: 20,
            itemStyle: { color: C.crimson, borderRadius: [2, 2, 0, 0] },
            data: tr.map((t) => +(t.rate * 100).toFixed(3))
          },
          {
            name: "总变化 (pp)",
            type: "line",
            symbol: "circle",
            symbolSize: 6.5,
            lineStyle: { color: C.indigo, width: 2 },
            itemStyle: { color: C.indigo },
            data: tr.map((t) => +(t.total * 100).toFixed(3))
          }
        ]
      };
      setChart("chart-kitagawa", opt);
    }
  }

  function renderMonthMixChart() {
    const blocks = state.mixIncB6
      ? DATA.month_mix
      : DATA.month_mix.filter((b) => b.complete);
    const prodColors = {
      W: C.indigoPale,
      C: C.crimson,
      R: C.indigo,
      H: C.amber,
      S: C.teal
    };
    const prods = ["W", "C", "R", "H", "S"];
    const xLabels = blocks.map(
      (b) => "Block " + b.block + (b.complete ? "" : " (2天)")
    );
    const series = prods.map((p) => ({
      name: "产品 " + p,
      type: "bar",
      stack: "mix",
      barMaxWidth: 36,
      itemStyle: { color: prodColors[p] },
      data: blocks.map((b) => +((b.products[p]?.share || 0) * 100).toFixed(2))
    }));
    series.push({
      name: "总体欺诈率",
      type: "line",
      yAxisIndex: 1,
      symbol: "circle",
      symbolSize: 6.5,
      lineStyle: { color: C.ink, width: 2 },
      itemStyle: { color: C.ink, borderColor: "#FFFFFF", borderWidth: 1.4 },
      data: blocks.map((b) => +(b.rate * 100).toFixed(2)),
      z: 8
    });

    const opt = {
      animationDuration: 280,
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        confine: true,
        ...TIP_STYLE,
        formatter: (params) => {
          const b = blocks[params[0].dataIndex];
          if (!b) return "";
          let html =
            "<b>Block " + b.block + "</b>（" + b.days + "天，" +
            fmtInt(b.total_n) + "笔）<br/>总体欺诈率：<b>" +
            fmtPct(b.rate) + "</b><br/>";
          prods.forEach((p) => {
            const d = b.products[p];
            if (d) {
              html +=
                "产品 " + p + "：占比 <b>" + fmtPct(d.share) +
                "</b> · 欺诈率 " + fmtPct(d.rate) + "<br/>";
            }
          });
          return html;
        }
      },
      legend: {
        top: 4,
        left: "center",
        itemWidth: 11,
        itemHeight: 8,
        itemGap: 10,
        textStyle: { color: "#475569", fontSize: 10.5 }
      },
      grid: { top: 44, left: 54, right: 54, bottom: 44 },
      xAxis: {
        type: "category",
        data: xLabels,
        axisLine: { lineStyle: { color: C.axisLine } },
        axisTick: { show: false },
        axisLabel: { color: "#334155", fontSize: 10.5, fontFamily: FONT_MONO, interval: 0 }
      },
      yAxis: [
        {
          type: "value",
          name: "占比 (%)",
          nameGap: 10,
          nameTextStyle: { color: C.slate, fontSize: 10.5 },
          min: 0,
          max: 100,
          axisLabel: {
            color: C.slate,
            fontSize: 10.5,
            fontFamily: FONT_MONO,
            formatter: "{value}%"
          },
          splitLine: { lineStyle: { color: C.gridLine } }
        },
        {
          type: "value",
          name: "欺诈率 (%)",
          nameGap: 10,
          nameTextStyle: { color: C.slate, fontSize: 10.5 },
          min: 0,
          max: 5.5,
          axisLabel: {
            color: C.slate,
            fontSize: 10.5,
            fontFamily: FONT_MONO,
            formatter: "{value}%"
          },
          splitLine: { show: false }
        }
      ],
      series
    };
    setChart("chart-month-mix", opt);
  }

  function renderStratTable() {
    const sc = DATA.meta.structure_check;
    const totalTx = DATA.meta.total_tx;
    const totalAmt = DATA.meta.fraud_amount;
    const pW = DATA.products.find((p) => p.product === "W");
    const pC = DATA.products.find((p) => p.product === "C");
    const liftC = pC ? pC.rate / DATA.meta.fraud_rate : 0;

    document.getElementById("strat-sub").textContent =
      "识别结构混杂：地址缺失样本中 " + fmtPct(sc.c_share_of_addr_missing) +
      " 为产品 C（共 " + fmtInt(sc.addr_missing_and_c) + " 笔）";

    const findS = (st, dim, seg) =>
      DATA.stratified.find(
        (x) => x.stratum === st && x.dim === dim && x.seg === seg
      );
    const wMiss = findS("W", "addr_missing", "缺失");
    const nwMiss = findS("非 W", "addr_missing", "缺失");
    const nwOk = findS("非 W", "addr_missing", "非缺失");
    const nwSame = findS("非 W", "email_match", "一致");
    const nwDiff = findS("非 W", "email_match", "不一致");

    let callout = "<strong>结构混杂结论：</strong>";
    if (pW && pC) {
      callout +=
        "产品 W 占总交易 " + fmtPct(pW.n / totalTx) +
        "、欺诈损失 " + fmtPct(pW.amt / totalAmt) +
        "，欺诈率 " + fmtPct(pW.rate) + "；产品 C 占总交易 " +
        fmtPct(pC.n / totalTx) + "，欺诈率 " + fmtPct(pC.rate) +
        "（Lift " + liftC.toFixed(2) + "x）。";
    }
    if (wMiss && nwMiss && nwOk) {
      callout +=
        "在产品 W 内部，地址缺失仅 " + fmtInt(wMiss.n) + " 笔（p = " +
        fmtPval(wMiss.p) + "）；在非 W 产品内部，地址缺失欺诈率 " +
        fmtPct(nwMiss.rate) + " 显著高于非缺失 " + fmtPct(nwOk.rate) + "。";
    }
    if (nwSame && nwDiff) {
      callout +=
        "邮箱一致在非 W 层内欺诈率 " + fmtPct(nwSame.rate) +
        "，显著高于不一致 " + fmtPct(nwDiff.rate) + "。";
    }
    document.getElementById("strat-callout").innerHTML = callout;

    const tbl = document.getElementById("tbl-strat");
    if (state.stratTab === "product") {
      const head =
        "<thead><tr><th>产品代码</th><th class='r'>交易笔数</th>" +
        "<th class='r'>交易占比</th><th class='r'>欺诈笔数</th>" +
        "<th class='r'>欺诈率</th><th class='r'>欺诈金额</th>" +
        "<th class='r'>损失占比</th></tr></thead>";
      const body = DATA.products
        .map(
          (p) =>
            "<tr><td class='mono strong-ink'>" + esc(p.product) + "</td>" +
            "<td class='r mono'>" + fmtInt(p.n) + "</td>" +
            "<td class='r mono'>" + fmtPct(p.n / totalTx) + "</td>" +
            "<td class='r mono'>" + fmtInt(p.frauds) + "</td>" +
            "<td class='r'><span class='pill " +
            (p.rate > 0.05
              ? "pill-crimson"
              : p.rate > 0.035
                ? "pill-amber"
                : "pill-indigo") +
            "'>" + fmtPct(p.rate) + "</span></td>" +
            "<td class='r mono'>" + fmtMoneyExact(p.amt) + "</td>" +
            "<td class='r mono'>" + fmtPct(p.amt / totalAmt) + "</td></tr>"
        )
        .join("");
      tbl.innerHTML = head + "<tbody>" + body + "</tbody>";
    } else {
      const head =
        "<thead><tr><th>产品分层</th><th>维度</th><th>分组</th>" +
        "<th class='r'>样本量</th><th class='r'>层内占比</th>" +
        "<th class='r'>欺诈率</th><th class='r'>层内 Lift</th>" +
        "<th class='r'>层内损失比</th><th class='r'>p 值</th></tr></thead>";
      const body = DATA.stratified
        .map(
          (r) =>
            "<tr><td><span class='pill " +
            (r.stratum === "总体"
              ? "pill-slate"
              : r.stratum === "W"
                ? "pill-indigo"
                : "pill-crimson") +
            "'>" + esc(r.stratum) + "</span></td>" +
            "<td>" + esc(r.dim_label) + "</td>" +
            "<td class='strong-ink'>" + esc(r.seg) + "</td>" +
            "<td class='r mono'>" + fmtInt(r.n) + "</td>" +
            "<td class='r mono'>" + fmtPct(r.share) + "</td>" +
            "<td class='r mono'><strong>" + fmtPct(r.rate) + "</strong></td>" +
            "<td class='r mono'>" + r.lift.toFixed(2) + "x</td>" +
            "<td class='r mono'>" + fmtPct(r.loss_share) + "</td>" +
            "<td class='r mono'>" + fmtPval(r.p) + "</td></tr>"
        )
        .join("");
      tbl.innerHTML = head + "<tbody>" + body + "</tbody>";
    }
  }

  function renderParetoView() {
    const m = DATA.meta;
    const top20 = DATA.pareto_top20;
    const top20Loss = top20[top20.length - 1]?.cum_loss || 0;
    const top20Tx = top20[top20.length - 1]?.cum_tx || 0;
    const coreCum = top20[m.pareto_80_combos - 1]?.cum_loss || 0;
    const topBand = DATA.amount_bands.slice().sort((a, b) => b.amt - a.amt)[0];
    const maxRateBand = DATA.amount_bands.slice().sort((a, b) => b.rate - a.rate)[0];

    renderLedger("par-kpis", [
      {
        label: "80% 损失组合数",
        value: m.pareto_80_combos + " 个",
        foot: "共 " + m.pareto_total_combos + " 非零组合",
        accent: C.indigo
      },
      {
        label: "对应交易占比",
        value: fmtPct(m.pareto_80_tx_share),
        foot: "高度集中头部",
        accent: C.teal
      },
      {
        label: "Top 20 损失占比",
        value: fmtPct(top20Loss),
        foot: "交易 " + fmtPct(top20Tx),
        accent: C.crimson
      },
      {
        label: "最大损失金额段",
        value: topBand.band,
        foot: fmtMoney(topBand.amt) + " · " + fmtPct(topBand.rate),
        accent: C.amber
      }
    ]);

    const maxLoss = top20[0]?.loss || 1;
    document.getElementById("par-top5").innerHTML = top20
      .slice(0, 5)
      .map((item) => {
        const w = Math.max(6, Math.round((item.loss / maxLoss) * 100));
        return (
          '<div class="top-item">' +
          '<div class="top-item-head">' +
          '<span class="top-item-name"><span class="pill pill-indigo">#' +
          item.rank + "</span> " + esc(item.combo) + "</span>" +
          '<span class="top-item-meta">' + fmtMoney(item.loss) +
          " · " + fmtPct(item.cum_loss) + "</span></div>" +
          '<div class="bar-track"><div class="bar-fill" style="width:' +
          w + '%"></div></div></div>'
        );
      })
      .join("");

    document.getElementById("par-sub").textContent =
      "靛蓝柱为覆盖前 80% 欺诈损失的核心 " + m.pareto_80_combos +
      " 组（累计 " + fmtPct(coreCum) + "），Top 20 累计贡献 " + fmtPct(top20Loss);

    document.getElementById("amt-sub").textContent =
      "最高欺诈率区间 " + maxRateBand.band + "（" + fmtPct(maxRateBand.rate) +
      "），最大绝对损失区间 " + topBand.band + "（" + fmtMoney(topBand.amt) + "）";

    const parOpt = {
      animationDuration: 320,
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        confine: true,
        ...TIP_STYLE,
        formatter: (params) => {
          const item = top20[params[0].dataIndex];
          if (!item) return "";
          return (
            "<b>#" + item.rank + " " + esc(item.combo) + "</b><br/>" +
            "欺诈损失：<b>" + fmtMoneyExact(item.loss) + "</b><br/>" +
            "交易笔数：<b>" + fmtInt(item.n) + "</b><br/>" +
            "累计损失占比：<b>" + fmtPct(item.cum_loss) + "</b><br/>" +
            "累计交易占比：<b>" + fmtPct(item.cum_tx) + "</b>"
          );
        }
      },
      legend: {
        top: 4,
        left: "center",
        itemWidth: 12,
        itemHeight: 8,
        itemGap: 16,
        textStyle: { color: "#475569", fontSize: 11 }
      },
      grid: { top: 44, left: 60, right: 56, bottom: 92 },
      xAxis: {
        type: "category",
        data: top20.map((x) => x.combo),
        axisLine: { lineStyle: { color: C.axisLine } },
        axisTick: { show: false },
        axisLabel: { color: "#334155", fontSize: 10, interval: 0, rotate: 38 }
      },
      yAxis: [
        {
          type: "value",
          name: "损失 ($k)",
          nameGap: 10,
          nameTextStyle: { color: C.slate, fontSize: 10.5 },
          axisLabel: {
            color: C.slate,
            fontSize: 10.5,
            fontFamily: FONT_MONO,
            formatter: "${value}k"
          },
          splitLine: { lineStyle: { color: C.gridLine } }
        },
        {
          type: "value",
          name: "累计占比 (%)",
          nameGap: 10,
          nameTextStyle: { color: C.slate, fontSize: 10.5 },
          min: 0,
          max: 100,
          axisLabel: {
            color: C.slate,
            fontSize: 10.5,
            fontFamily: FONT_MONO,
            formatter: "{value}%"
          },
          splitLine: { show: false }
        }
      ],
      series: [
        {
          name: "单组合欺诈损失 ($k)",
          type: "bar",
          barMaxWidth: 24,
          data: top20.map((x) => ({
            value: +(x.loss / 1000).toFixed(1),
            itemStyle: {
              color: x.rank <= m.pareto_80_combos ? C.indigo : C.indigoPale,
              borderRadius: [3, 3, 0, 0]
            }
          }))
        },
        {
          name: "累计损失占比 (%)",
          type: "line",
          yAxisIndex: 1,
          symbol: "circle",
          symbolSize: 5.5,
          lineStyle: { color: C.crimson, width: 2.1 },
          itemStyle: { color: C.crimson },
          data: top20.map((x) => +(x.cum_loss * 100).toFixed(2)),
          markLine: {
            symbol: "none",
            silent: true,
            lineStyle: { color: C.teal, type: "dashed", width: 1.3 },
            label: {
              formatter: "80% 损失线",
              position: "insideMiddleTop",
              color: C.teal,
              fontSize: 10.5,
              fontFamily: FONT_MONO,
              backgroundColor: "rgba(255,255,255,0.92)",
              padding: [1, 5],
              borderRadius: 2
            },
            data: [{ yAxis: 80 }]
          }
        },
        {
          name: "累计交易占比 (%)",
          type: "line",
          yAxisIndex: 1,
          symbol: "none",
          lineStyle: { color: C.amber, width: 1.6, type: "dashed" },
          itemStyle: { color: C.amber },
          data: top20.map((x) => +(x.cum_tx * 100).toFixed(2))
        }
      ]
    };
    setChart("chart-pareto", parOpt);

    const ab = DATA.amount_bands;
    const baseRatePct = +(m.fraud_rate * 100).toFixed(2);
    const amtOpt = {
      animationDuration: 280,
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        confine: true,
        ...TIP_STYLE,
        formatter: (params) => {
          const r = ab[params[0].dataIndex];
          return (
            "<b>金额段 " + esc(r.band) + "</b><br/>" +
            "交易 / 欺诈：<b>" + fmtInt(r.n) + " / " + fmtInt(r.frauds) + "</b><br/>" +
            "欺诈率：<b>" + fmtPct(r.rate) + "</b><br/>" +
            "欺诈损失：<b>" + fmtMoneyExact(r.amt) + "</b>（" +
            fmtPct(r.amt / m.fraud_amount) + "）"
          );
        }
      },
      legend: {
        top: 4,
        left: "center",
        textStyle: { color: "#475569", fontSize: 11 }
      },
      grid: { top: 44, left: 58, right: 52, bottom: 40 },
      xAxis: {
        type: "category",
        data: ab.map((x) => x.band),
        axisLine: { lineStyle: { color: C.axisLine } },
        axisTick: { show: false },
        axisLabel: { color: "#334155", fontSize: 10.5, fontFamily: FONT_MONO, interval: 0 }
      },
      yAxis: [
        {
          type: "value",
          name: "欺诈损失 ($k)",
          nameGap: 10,
          nameTextStyle: { color: C.slate, fontSize: 10.5 },
          axisLabel: {
            color: C.slate,
            fontSize: 10.5,
            fontFamily: FONT_MONO,
            formatter: "${value}k"
          },
          splitLine: { lineStyle: { color: C.gridLine } }
        },
        {
          type: "value",
          name: "欺诈率 (%)",
          nameGap: 10,
          nameTextStyle: { color: C.slate, fontSize: 10.5 },
          min: 0,
          max: 8,
          axisLabel: {
            color: C.slate,
            fontSize: 10.5,
            fontFamily: FONT_MONO,
            formatter: "{value}%"
          },
          splitLine: { show: false }
        }
      ],
      series: [
        {
          name: "欺诈损失金额 ($k)",
          type: "bar",
          barMaxWidth: 32,
          itemStyle: { color: C.indigo, borderRadius: [3, 3, 0, 0] },
          data: ab.map((x) => +(x.amt / 1000).toFixed(1))
        },
        {
          name: "区间欺诈率 (%)",
          type: "line",
          yAxisIndex: 1,
          symbol: "circle",
          symbolSize: 7,
          lineStyle: { color: C.crimson, width: 2.2 },
          itemStyle: { color: C.crimson, borderColor: "#FFFFFF", borderWidth: 1.4 },
          data: ab.map((x) => +(x.rate * 100).toFixed(2)),
          markLine: {
            symbol: "none",
            silent: true,
            lineStyle: { color: C.slate, type: "dashed", width: 1.2 },
            label: {
              formatter: "总体 " + baseRatePct.toFixed(2) + "%",
              position: "insideEndTop",
              color: C.slate,
              fontSize: 10.5,
              fontFamily: FONT_MONO
            },
            data: [{ yAxis: baseRatePct }]
          }
        }
      ]
    };
    setChart("chart-amount", amtOpt);
  }

  function renderHeatmapChart() {
    const devOrder = ["mobile", "desktop", "缺失"];
    const devLabels = ["移动端", "桌面端", "缺失"];
    const emailStats = {};
    DATA.email_device.forEach((r) => {
      if (!emailStats[r.email]) emailStats[r.email] = { maxRate: 0, amt: 0 };
      emailStats[r.email].maxRate = Math.max(emailStats[r.email].maxRate, r.rate);
      emailStats[r.email].amt += r.amt;
    });
    const emails = Object.keys(emailStats).sort((a, b) =>
      state.hmMode === "rate"
        ? emailStats[a].maxRate - emailStats[b].maxRate
        : emailStats[a].amt - emailStats[b].amt
    );

    const lookup = {};
    DATA.email_device.forEach((r) => {
      lookup[r.email + "||" + r.device] = r;
    });

    let maxVal = 0;
    const rawCells = [];
    emails.forEach((em, yi) => {
      devOrder.forEach((dv, xi) => {
        const rec = lookup[em + "||" + dv];
        const val = rec
          ? state.hmMode === "rate"
            ? +(rec.rate * 100).toFixed(2)
            : +(rec.amt / 1000).toFixed(1)
          : 0;
        if (val > maxVal) maxVal = val;
        rawCells.push({ xi, yi, val, rec });
      });
    });
    const threshold = state.hmMode === "rate" ? 11 : maxVal * 0.45;
    const cells = rawCells.map((c) => ({
      value: [c.xi, c.yi, c.val],
      rec: c.rec,
      label: { color: c.val >= threshold ? "#FFFFFF" : C.ink }
    }));

    const opt = {
      animationDuration: 280,
      tooltip: {
        position: "top",
        confine: true,
        ...TIP_STYLE,
        formatter: (p) => {
          const r = p.data.rec;
          if (!r) return "";
          return (
            "<b>" + esc(r.email) + " × " + esc(r.device_label) + "</b><br/>" +
            "交易 / 欺诈：<b>" + fmtInt(r.n) + " / " + fmtInt(r.frauds) + "</b><br/>" +
            "欺诈率：<b>" + fmtPct(r.rate) + "</b><br/>" +
            "欺诈损失：<b>" + fmtMoneyExact(r.amt) + "</b>"
          );
        }
      },
      grid: { top: 14, left: 108, right: 20, bottom: 64 },
      xAxis: {
        type: "category",
        data: devLabels,
        axisLine: { lineStyle: { color: C.axisLine } },
        axisTick: { show: false },
        axisLabel: { color: C.ink, fontSize: 11, fontWeight: 600 },
        splitArea: { show: true }
      },
      yAxis: {
        type: "category",
        data: emails,
        axisLine: { lineStyle: { color: C.axisLine } },
        axisTick: { show: false },
        axisLabel: { color: "#334155", fontSize: 10.5, fontFamily: FONT_MONO },
        splitArea: { show: true }
      },
      visualMap: {
        min: 0,
        max: state.hmMode === "rate" ? 20 : Math.ceil(maxVal / 50) * 50,
        orient: "horizontal",
        left: "center",
        bottom: 6,
        itemWidth: 11,
        itemHeight: 160,
        text: state.hmMode === "rate" ? ["高风险 20%", "0%"] : ["高损失", "$0k"],
        textStyle: { color: C.slate, fontSize: 10.5, fontFamily: FONT_MONO },
        inRange: {
          color:
            state.hmMode === "rate"
              ? ["#EEF2FF", "#C7D2FE", "#FDE68A", "#FB7185", "#BE123C"]
              : ["#EEF2FF", "#C7D2FE", "#818CF8", "#4338CA", "#312E81"]
        }
      },
      series: [
        {
          name: "交叉风险",
          type: "heatmap",
          data: cells,
          label: {
            show: true,
            fontSize: 10.5,
            fontFamily: FONT_MONO,
            formatter: (p) => {
              const v = p.value[2];
              return state.hmMode === "rate" ? v.toFixed(1) + "%" : "$" + v.toFixed(1) + "k";
            }
          },
          itemStyle: { borderColor: "#FFFFFF", borderWidth: 1.5 }
        }
      ]
    };
    setChart("chart-heatmap", opt);
  }

  function renderEmailDeviceTable() {
    const q = state.edSearch.trim().toLowerCase();
    const dev = state.edDevice;
    const totalAmt = DATA.meta.fraud_amount;
    const rows = DATA.email_device.filter((r) => {
      if (dev !== "all" && r.device !== dev) return false;
      if (q && !r.email.toLowerCase().includes(q)) return false;
      return true;
    });
    const head =
      "<thead><tr><th>付款邮箱组</th><th>设备类型</th>" +
      "<th class='r'>交易笔数</th><th class='r'>欺诈笔数</th>" +
      "<th class='r'>欺诈率</th><th class='r'>欺诈损失金额</th>" +
      "<th class='r'>占总损失比</th></tr></thead>";
    const body = rows
      .map(
        (r) =>
          "<tr><td class='mono strong-ink'>" + esc(r.email) + "</td>" +
          "<td><span class='pill " +
          (r.device === "mobile"
            ? "pill-crimson"
            : r.device === "desktop"
              ? "pill-indigo"
              : "pill-slate") +
          "'>" + esc(r.device_label) + "</span></td>" +
          "<td class='r mono'>" + fmtInt(r.n) + "</td>" +
          "<td class='r mono'>" + fmtInt(r.frauds) + "</td>" +
          "<td class='r mono'><strong style='color:" +
          (r.rate >= 0.1 ? C.crimson : r.rate >= 0.05 ? C.amber : C.ink) +
          "'>" + fmtPct(r.rate) + "</strong></td>" +
          "<td class='r mono'>" + fmtMoneyExact(r.amt) + "</td>" +
          "<td class='r mono'>" + fmtPct(r.amt / totalAmt) + "</td></tr>"
      )
      .join("");
    document.getElementById("tbl-email-device").innerHTML =
      head + "<tbody>" + body + "</tbody>";
  }

  function renderRulesView() {
    const m = DATA.meta;
    const hold = m.periods.holdout;
    const disc = m.periods.discovery;
    const pol = m.policy;
    const caps = DATA.capacities;
    const cap3 = caps.find((c) => c.label === "3%") || caps[1];

    document.getElementById("rule-subtitle").textContent =
      "发现期（Block 0–3）冻结 " + m.rule_queue_size + " 条高 Lift 优先级规则，" +
      "留出期（Block 4–6，" + hold.days + " 天）按日容量上限动态排单回测。";

    renderLedger("rule-kpis", [
      {
        label: "留出期交易量",
        value: fmtInt(hold.transactions),
        foot: "欺诈 " + fmtInt(cap3.test_frauds) + " · " + fmtPct(hold.fraud_rate),
        accent: C.indigo
      },
      {
        label: "冻结规则队列",
        value: m.rule_queue_size + " 条",
        foot: "候选 " + m.rule_candidates + " 条筛选",
        accent: C.teal
      },
      {
        label: "队列命中池",
        value: fmtInt(cap3.hit),
        foot: "占留出期 " + fmtPct(cap3.hit / hold.transactions),
        accent: C.amber
      },
      {
        label: "3% 档精确率",
        value: fmtPct(cap3.precision),
        foot: "召回 " + fmtPct(cap3.recall) + " · 打扰 " + fmtPct(cap3.disturb),
        accent: C.crimson
      }
    ]);

    const lifts = caps.map((c) => c.frauds / c.rand_frauds);
    const minLift = Math.min(...lifts).toFixed(2);
    const maxLift = Math.max(...lifts).toFixed(2);
    document.getElementById("rule-policy-kv").innerHTML =
      '<div class="kv-row"><span class="kv-k">策略版本</span>' +
      '<span class="kv-v">v' + pol.version + "</span></div>" +
      '<div class="kv-row"><span class="kv-k">发现期窗口</span>' +
      '<span class="kv-v">Block ' + pol.discovery_blocks.join(",") +
      " (" + disc.days + "d)</span></div>" +
      '<div class="kv-row"><span class="kv-k">留出期起点</span>' +
      '<span class="kv-v">Block ≥ ' + pol.test_block_minimum +
      " (" + hold.days + "d)</span></div>" +
      '<div class="kv-row"><span class="kv-k">留出期损失总额</span>' +
      '<span class="kv-v">' + fmtMoneyExact(hold.fraud_amount) + "</span></div>" +
      '<div class="kv-row"><span class="kv-k">相对随机增益</span>' +
      '<span class="kv-v" style="color:' + C.teal + '">' +
      minLift + "x – " + maxLift + "x</span></div>";

    const capLabels = caps.map((c) => c.label + " (" + fmtInt(c.reviewed) + "笔)");
    const capOpt = {
      animationDuration: 320,
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        confine: true,
        ...TIP_STYLE,
        formatter: (params) => {
          const c = caps[params[0].dataIndex];
          return (
            "<b>" + c.label + " 日复核容量</b>（" + fmtInt(c.reviewed) + " 笔）<br/>" +
            "精确率：<b>" + fmtPct(c.precision) + "</b><br/>" +
            "召回率：<b>" + fmtPct(c.recall) + "</b>（捕获 " + fmtInt(c.frauds) + " 笔）<br/>" +
            "金额覆盖：<b>" + fmtPct(c.amt_cov) + "</b>（" + fmtMoneyExact(c.amt) + "）<br/>" +
            "正常打扰：<b>" + fmtPct(c.disturb) + "</b><br/>" +
            "随机金额基线：<b>" + fmtPct(c.rand_amt) + "</b>"
          );
        }
      },
      legend: {
        top: 4,
        left: "center",
        itemWidth: 11,
        itemHeight: 8,
        itemGap: 12,
        textStyle: { color: "#475569", fontSize: 10.5 }
      },
      grid: { top: 44, left: 54, right: 20, bottom: 38 },
      xAxis: {
        type: "category",
        data: capLabels,
        axisLine: { lineStyle: { color: C.axisLine } },
        axisTick: { show: false },
        axisLabel: { color: "#334155", fontSize: 11, fontFamily: FONT_MONO, interval: 0 }
      },
      yAxis: {
        type: "value",
        name: "比例 (%)",
        nameGap: 10,
        nameTextStyle: { color: C.slate, fontSize: 10.5 },
        max: 24,
        axisLabel: {
          color: C.slate,
          fontSize: 10.5,
          fontFamily: FONT_MONO,
          formatter: "{value}%"
        },
        splitLine: { lineStyle: { color: C.gridLine } }
      },
      series: [
        {
          name: "精确率",
          type: "bar",
          barMaxWidth: 22,
          itemStyle: { color: C.indigo, borderRadius: [2, 2, 0, 0] },
          data: caps.map((c) => +(c.precision * 100).toFixed(2))
        },
        {
          name: "召回率",
          type: "bar",
          barMaxWidth: 22,
          itemStyle: { color: C.teal, borderRadius: [2, 2, 0, 0] },
          data: caps.map((c) => +(c.recall * 100).toFixed(2))
        },
        {
          name: "金额覆盖",
          type: "bar",
          barMaxWidth: 22,
          itemStyle: { color: C.amber, borderRadius: [2, 2, 0, 0] },
          data: caps.map((c) => +(c.amt_cov * 100).toFixed(2))
        },
        {
          name: "正常打扰",
          type: "bar",
          barMaxWidth: 22,
          itemStyle: { color: C.crimson, borderRadius: [2, 2, 0, 0] },
          data: caps.map((c) => +(c.disturb * 100).toFixed(2))
        },
        {
          name: "随机金额基线",
          type: "bar",
          barMaxWidth: 22,
          itemStyle: { color: C.slateLight, borderRadius: [2, 2, 0, 0] },
          data: caps.map((c) => +(c.rand_amt * 100).toFixed(2))
        }
      ]
    };
    setChart("chart-capacity", capOpt);

    const gainOpt = {
      animationDuration: 300,
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        confine: true,
        ...TIP_STYLE,
        formatter: (params) => {
          const c = caps[params[0].dataIndex];
          const lift = (c.frauds / c.rand_frauds).toFixed(2);
          return (
            "<b>" + c.label + " 日复核容量</b><br/>" +
            "实际捕获：<b>" + fmtInt(c.frauds) + " 笔</b><br/>" +
            "随机期望：<b>" + c.rand_frauds.toFixed(1) + " 笔</b><br/>" +
            "相对随机增益：<b>" + lift + "x</b><br/>" +
            "捕获金额：<b>" + fmtMoneyExact(c.amt) + "</b>"
          );
        }
      },
      legend: {
        top: 4,
        left: "center",
        itemWidth: 11,
        itemHeight: 8,
        itemGap: 10,
        textStyle: { color: "#475569", fontSize: 10.5 }
      },
      grid: { top: 48, left: 52, right: 56, bottom: 28 },
      xAxis: {
        type: "category",
        data: caps.map((c) => c.label),
        axisLine: { lineStyle: { color: C.axisLine } },
        axisTick: { show: false },
        axisLabel: { color: "#334155", fontSize: 11, fontFamily: FONT_MONO, interval: 0 }
      },
      yAxis: [
        {
          type: "value",
          name: "欺诈笔数",
          nameGap: 10,
          nameTextStyle: { color: C.slate, fontSize: 10.5 },
          axisLabel: { color: C.slate, fontSize: 10.5, fontFamily: FONT_MONO },
          splitLine: { lineStyle: { color: C.gridLine } }
        },
        {
          type: "value",
          name: "金额 ($k)",
          nameGap: 10,
          nameTextStyle: { color: C.slate, fontSize: 10.5 },
          axisLabel: {
            color: C.slate,
            fontSize: 10.5,
            fontFamily: FONT_MONO,
            formatter: "${value}k"
          },
          splitLine: { show: false }
        }
      ],
      series: [
        {
          name: "队列捕获",
          type: "bar",
          barMaxWidth: 24,
          itemStyle: { color: C.indigo, borderRadius: [2, 2, 0, 0] },
          data: caps.map((c) => c.frauds)
        },
        {
          name: "随机基线",
          type: "bar",
          barMaxWidth: 24,
          itemStyle: { color: C.slateLight, borderRadius: [2, 2, 0, 0] },
          data: caps.map((c) => +c.rand_frauds.toFixed(1))
        },
        {
          name: "捕获金额 ($k)",
          type: "line",
          yAxisIndex: 1,
          symbol: "circle",
          symbolSize: 7,
          lineStyle: { color: C.teal, width: 2.1 },
          itemStyle: { color: C.teal, borderColor: "#FFFFFF", borderWidth: 1.4 },
          data: caps.map((c) => +(c.amt / 1000).toFixed(1))
        }
      ]
    };
    setChart("chart-cap-gain", gainOpt);

    const mHead =
      "<thead><tr><th>日容量</th><th class='r'>复核笔数</th>" +
      "<th class='r'>捕获欺诈</th><th class='r'>随机期望</th>" +
      "<th class='r'>增益</th><th class='r'>精确率</th>" +
      "<th class='r'>召回率</th><th class='r'>金额覆盖</th>" +
      "<th class='r'>捕获金额</th><th class='r'>打扰率</th></tr></thead>";
    const mBody = caps
      .map((c) => {
        const lift = c.frauds / c.rand_frauds;
        const cls = c.label === "3%" ? ' class="row-active"' : "";
        return (
          "<tr" + cls + "><td class='mono strong-ink'>" + c.label + "</td>" +
          "<td class='r mono'>" + fmtInt(c.reviewed) + "</td>" +
          "<td class='r mono'><strong>" + fmtInt(c.frauds) + "</strong></td>" +
          "<td class='r mono'>" + c.rand_frauds.toFixed(1) + "</td>" +
          "<td class='r'><span class='pill pill-teal'>" +
          lift.toFixed(2) + "x</span></td>" +
          "<td class='r mono'>" + fmtPct(c.precision) + "</td>" +
          "<td class='r mono'>" + fmtPct(c.recall) + "</td>" +
          "<td class='r mono'>" + fmtPct(c.amt_cov) + "</td>" +
          "<td class='r mono'>" + fmtMoney(c.amt) + "</td>" +
          "<td class='r mono'>" + fmtPct(c.disturb) + "</td></tr>"
        );
      })
      .join("");
    document.getElementById("tbl-cap-matrix").innerHTML =
      mHead + "<tbody>" + mBody + "</tbody>";

    const cap5 = caps.find((c) => c.label === "5%");
    const cap2 = caps.find((c) => c.label === "2%");
    if (cap2 && cap5) {
      document.getElementById("rule-cap-note").innerHTML =
        "<strong>容量边际特征：</strong>从 " + cap2.label + " 扩容至 " + cap5.label +
        "，留出期复核笔数增加 <strong>" + fmtInt(cap5.reviewed - cap2.reviewed) +
        "</strong> 笔，多捕获 <strong>" + fmtInt(cap5.frauds - cap2.frauds) +
        "</strong> 笔欺诈与 <strong>" + fmtMoneyExact(cap5.amt - cap2.amt) +
        "</strong> 损失，精确率维持在 <strong>" +
        fmtPct(cap5.precision) + "–" + fmtPct(cap2.precision) + "</strong> 区间。";
    }

    const frozenPts = [];
    const decayPts = [];
    const otherPts = [];
    DATA.backtests.forEach((b) => {
      const pt = [
        +(b.p_disc * 100).toFixed(2),
        +(b.p_test * 100).toFixed(2),
        +(b.amt_cov * 100).toFixed(2),
        b
      ];
      if (b.decay_top) {
        decayPts.push(pt);
      } else if (b.frozen) {
        frozenPts.push(pt);
      } else {
        otherPts.push(pt);
      }
    });

    const btOpt = {
      animationDuration: 320,
      tooltip: {
        trigger: "item",
        confine: true,
        ...TIP_STYLE,
        formatter: (p) => {
          const b = p.data[3];
          if (!b) return "";
          return (
            "<b>" + esc(b.dim_label) + " = " + esc(b.val_label) + "</b><br/>" +
            "发现期精确率：<b>" + fmtPct(b.p_disc) + "</b>（Lift " +
            b.lift_disc.toFixed(2) + "x）<br/>" +
            "留出期精确率：<b>" + fmtPct(b.p_test) + "</b>（变化 " +
            fmtPp(b.delta) + "）<br/>" +
            "召回 / 金额覆盖：<b>" + fmtPct(b.recall) + "</b> / <b>" +
            fmtPct(b.amt_cov) + "</b><br/>" +
            "正常交易打扰：<b>" + fmtPct(b.disturb) + "</b>"
          );
        }
      },
      legend: {
        top: 6,
        left: "center",
        itemGap: 20,
        textStyle: { color: "#475569", fontSize: 11.5 }
      },
      grid: { top: 52, left: 62, right: 36, bottom: 56 },
      xAxis: {
        type: "value",
        name: "发现期精确率 (%)",
        nameLocation: "middle",
        nameGap: 32,
        nameTextStyle: { color: C.slate, fontSize: 11.5 },
        min: 5,
        max: 30,
        axisLine: { lineStyle: { color: C.axisLine } },
        axisLabel: {
          color: C.slate,
          fontSize: 11,
          fontFamily: FONT_MONO,
          formatter: "{value}%"
        },
        splitLine: { lineStyle: { color: C.gridLine } }
      },
      yAxis: {
        type: "value",
        name: "留出期精确率 (%)",
        nameGap: 12,
        nameTextStyle: { color: C.slate, fontSize: 11.5 },
        min: 0,
        max: 38,
        axisLine: { lineStyle: { color: C.axisLine } },
        axisLabel: {
          color: C.slate,
          fontSize: 11,
          fontFamily: FONT_MONO,
          formatter: "{value}%"
        },
        splitLine: { lineStyle: { color: C.gridLine } }
      },
      series: [
        {
          name: "无衰减基准 (y=x)",
          type: "line",
          showSymbol: false,
          silent: true,
          lineStyle: { color: C.slate, type: "dashed", width: 1.2 },
          itemStyle: { color: C.slate },
          data: [[5, 5], [30, 30]]
        },
        {
          name: "冻结队列规则",
          type: "scatter",
          data: frozenPts,
          symbolSize: (d) => Math.max(9, Math.min(24, 7 + d[2] * 1.1)),
          itemStyle: {
            color: C.indigo,
            opacity: 0.86,
            borderColor: "#FFFFFF",
            borderWidth: 1.3
          },
          label: { show: false }
        },
        {
          name: "衰减预警 Top 5",
          type: "scatter",
          data: decayPts,
          symbolSize: (d) => Math.max(10, Math.min(24, 8 + d[2] * 1.1)),
          itemStyle: {
            color: C.crimson,
            opacity: 0.9,
            borderColor: "#FFFFFF",
            borderWidth: 1.5
          },
          label: { show: false }
        },
        {
          name: "其余候选规则",
          type: "scatter",
          data: otherPts,
          symbolSize: (d) => Math.max(7, Math.min(20, 6 + d[2] * 0.8)),
          itemStyle: {
            color: C.slateLight,
            opacity: 0.68,
            borderColor: "#FFFFFF",
            borderWidth: 1
          },
          label: { show: false }
        }
      ]
    };
    setChart("chart-backtest-scatter", btOpt);
  }

  function renderRuleQueueTable() {
    const capKey = state.queueCap;
    const capName = {
      "2pct": "2% 日容量",
      "3pct": "3% 日容量",
      "5pct": "5% 日容量",
      uncapped: "无上限全命中"
    }[capKey];
    document.getElementById("queue-sub").textContent =
      "当前口径：" + capName +
      " · 规则按发现期增量收益冻结，队列内按优先级升序与金额降序分配复核额度";

    const head =
      "<thead><tr><th>优先级</th><th>规则维度</th><th>命中条件</th>" +
      "<th class='r'>发现期样本</th><th class='r'>发现精确率</th>" +
      "<th class='r'>增量精确率</th><th class='r'>留出复核 (" + capName + ")</th>" +
      "<th class='r'>留出精确率</th><th class='r'>召回贡献</th>" +
      "<th class='r'>金额覆盖</th></tr></thead>";
    const body = DATA.rule_queue
      .map((r) => {
        const c = r.caps[capKey];
        const active = c.n > 0;
        return (
          "<tr><td><span class='pill pill-indigo'>P" + r.priority + "</span></td>" +
          "<td>" + esc(r.dim_label) + "</td>" +
          "<td class='strong-ink'>" + esc(r.val_label) + "</td>" +
          "<td class='r mono'>" + fmtInt(r.n_disc) + "</td>" +
          "<td class='r mono'>" + fmtPct(r.p_disc) + "</td>" +
          "<td class='r mono'>" + fmtPct(r.p_inc) + "</td>" +
          "<td class='r mono'>" +
          (active ? "<strong>" + fmtInt(c.n) + "</strong>" : "<span style='color:#94A3B8'>0</span>") +
          "</td>" +
          "<td class='r mono'>" + (active ? fmtPct(c.p) : "—") + "</td>" +
          "<td class='r mono'>" + (active ? fmtPct(c.rec) : "—") + "</td>" +
          "<td class='r mono'>" + (active ? fmtPct(c.amt) : "—") + "</td></tr>"
        );
      })
      .join("");
    document.getElementById("tbl-queue").innerHTML =
      head + "<tbody>" + body + "</tbody>";
  }

  function renderBacktestTable() {
    const q = state.btSearch.trim().toLowerCase();
    const rows = DATA.backtests.filter((b) => {
      if (state.btFilter === "frozen" && !b.frozen) return false;
      if (state.btFilter === "decay" && !b.decay_top) return false;
      if (q) {
        const hay = (b.dim_label + " " + b.val_label + " " + b.dim).toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    const head =
      "<thead><tr><th>规则维度与条件</th><th>状态</th>" +
      "<th class='r'>发现样本</th><th class='r'>发现精确率</th>" +
      "<th class='r'>留出精确率</th><th class='r'>变化</th>" +
      "<th class='r'>留出召回</th><th class='r'>金额覆盖</th>" +
      "<th class='r'>正常打扰</th></tr></thead>";
    const body = rows
      .map((b) => {
        const tag = b.decay_top
          ? '<span class="pill pill-crimson">衰减预警</span>'
          : b.frozen
            ? '<span class="pill pill-indigo">冻结队列</span>'
            : '<span class="pill pill-slate">候选</span>';
        const dCls = b.delta <= -0.025 ? C.crimson : b.delta >= 0.01 ? C.teal : C.slate;
        return (
          "<tr><td><span class='strong-ink'>" + esc(b.dim_label) +
          "</span> · " + esc(b.val_label) + "</td>" +
          "<td>" + tag + "</td>" +
          "<td class='r mono'>" + fmtInt(b.n_disc) + "</td>" +
          "<td class='r mono'>" + fmtPct(b.p_disc) + "</td>" +
          "<td class='r mono'><strong>" + fmtPct(b.p_test) + "</strong></td>" +
          "<td class='r mono' style='color:" + dCls + ";font-weight:600'>" +
          fmtPp(b.delta) + "</td>" +
          "<td class='r mono'>" + fmtPct(b.recall) + "</td>" +
          "<td class='r mono'>" + fmtPct(b.amt_cov) + "</td>" +
          "<td class='r mono'>" + fmtPct(b.disturb) + "</td></tr>"
        );
      })
      .join("");
    document.getElementById("tbl-backtest").innerHTML =
      head + "<tbody>" + body + "</tbody>";
  }

  function renderView(viewName) {
    state.view = viewName;
    document.querySelectorAll("#main-nav .nav-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === viewName);
    });
    document.querySelectorAll(".view-section").forEach((sec) => {
      sec.classList.toggle("active", sec.id === "view-" + viewName);
    });
    updateHeaderScope(viewName);
    if (viewName === "overview") {
      renderControlCharts();
    } else if (viewName === "dimensions") {
      renderCramerChart();
      renderBreakdownChart();
      renderKitagawaChart();
      renderMonthMixChart();
    } else if (viewName === "pareto") {
      renderParetoView();
      renderHeatmapChart();
    } else if (viewName === "rules") {
      renderRulesView();
    }
    window.setTimeout(resizeVisibleCharts, 40);
  }

  function bindEvents() {
    document.getElementById("main-nav").addEventListener("click", (e) => {
      const btn = e.target.closest(".nav-btn");
      if (btn && btn.dataset.view) renderView(btn.dataset.view);
    });

    document.getElementById("ctrl-mode-group").addEventListener("click", (e) => {
      const btn = e.target.closest(".seg-btn");
      if (!btn || !btn.dataset.mode) return;
      state.ctrlMode = btn.dataset.mode;
      e.currentTarget
        .querySelectorAll(".seg-btn")
        .forEach((b) => b.classList.toggle("active", b === btn));
      renderControlCharts();
    });

    document.getElementById("ctrl-only-anom").addEventListener("change", (e) => {
      state.onlyAnom = e.target.checked;
      renderControlCharts();
    });

    document.getElementById("anom-sort").addEventListener("change", (e) => {
      state.anomSort = e.target.value;
      renderAnomaliesTable();
    });

    document.getElementById("bd-dim-select").addEventListener("change", (e) => {
      state.dimKey = e.target.value;
      renderCramerChart();
      renderBreakdownChart();
    });

    document.getElementById("bd-mode-group").addEventListener("click", (e) => {
      const btn = e.target.closest(".seg-btn");
      if (!btn || !btn.dataset.bdmode) return;
      state.bdMode = btn.dataset.bdmode;
      e.currentTarget
        .querySelectorAll(".seg-btn")
        .forEach((b) => b.classList.toggle("active", b === btn));
      renderBreakdownChart();
    });

    document.getElementById("kita-mode-group").addEventListener("click", (e) => {
      const btn = e.target.closest(".seg-btn");
      if (!btn || !btn.dataset.kmode) return;
      state.kitaMode = btn.dataset.kmode;
      e.currentTarget
        .querySelectorAll(".seg-btn")
        .forEach((b) => b.classList.toggle("active", b === btn));
      renderKitagawaChart();
    });

    document.getElementById("mix-inc-b6").addEventListener("change", (e) => {
      state.mixIncB6 = e.target.checked;
      renderMonthMixChart();
    });

    document.getElementById("strat-tab-group").addEventListener("click", (e) => {
      const btn = e.target.closest(".seg-btn");
      if (!btn || !btn.dataset.stab) return;
      state.stratTab = btn.dataset.stab;
      e.currentTarget
        .querySelectorAll(".seg-btn")
        .forEach((b) => b.classList.toggle("active", b === btn));
      renderStratTable();
    });

    document.getElementById("hm-mode-group").addEventListener("click", (e) => {
      const btn = e.target.closest(".seg-btn");
      if (!btn || !btn.dataset.hmode) return;
      state.hmMode = btn.dataset.hmode;
      e.currentTarget
        .querySelectorAll(".seg-btn")
        .forEach((b) => b.classList.toggle("active", b === btn));
      renderHeatmapChart();
    });

    document.getElementById("ed-search").addEventListener("input", (e) => {
      state.edSearch = e.target.value;
      renderEmailDeviceTable();
    });

    document.getElementById("ed-device").addEventListener("change", (e) => {
      state.edDevice = e.target.value;
      renderEmailDeviceTable();
    });

    document.getElementById("queue-cap-group").addEventListener("click", (e) => {
      const btn = e.target.closest(".seg-btn");
      if (!btn || !btn.dataset.qcap) return;
      state.queueCap = btn.dataset.qcap;
      e.currentTarget
        .querySelectorAll(".seg-btn")
        .forEach((b) => b.classList.toggle("active", b === btn));
      renderRuleQueueTable();
    });

    document.getElementById("bt-filter").addEventListener("change", (e) => {
      state.btFilter = e.target.value;
      renderBacktestTable();
    });

    document.getElementById("bt-search").addEventListener("input", (e) => {
      state.btSearch = e.target.value;
      renderBacktestTable();
    });

    window.addEventListener("resize", resizeVisibleCharts);
  }

  function loadECharts(onReady) {
    if (window.echarts) {
      onReady();
      return;
    }
    const cdns = [
      "https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js",
      "https://unpkg.com/echarts@5.5.1/dist/echarts.min.js",
      "https://cdnjs.cloudflare.com/ajax/libs/echarts/5.5.1/echarts.min.js"
    ];
    let idx = 0;
    const tryNext = () => {
      if (idx >= cdns.length) {
        document.getElementById("cdn-banner").style.display = "block";
        return;
      }
      const script = document.createElement("script");
      script.src = cdns[idx++];
      script.async = true;
      script.onload = () => {
        if (window.echarts) {
          onReady();
        } else {
          tryNext();
        }
      };
      script.onerror = tryNext;
      document.head.appendChild(script);
    };
    tryNext();
  }

  function boot() {
    updateHeaderScope(state.view);
    renderOverviewStatic();
    renderAnomaliesTable();
    initDimControls();
    renderStratTable();
    renderEmailDeviceTable();
    renderRuleQueueTable();
    renderBacktestTable();
    bindEvents();
    loadECharts(() => {
      renderView(state.view);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
"""


FAVICON_URI = (
    "data:image/svg+xml,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 28 28'%3E"
    "%3Crect width='28' height='28' rx='6' fill='%234338CA'/%3E"
    "%3Ccircle cx='14' cy='14' r='8' fill='none' stroke='%23C7D2FE' stroke-width='1.4'/%3E"
    "%3Ccircle cx='14' cy='14' r='3.5' fill='none' stroke='%23FFFFFF' stroke-width='1.5'/%3E"
    "%3Cline x1='14' y1='14' x2='20' y2='8.5' stroke='%23FFFFFF' stroke-width='1.7'/%3E"
    "%3Ccircle cx='20' cy='8.5' r='2.3' fill='%23FB7185'/%3E%3C/svg%3E"
)


def render_html(data: dict[str, Any]) -> str:
    """Assemble the complete self-contained HTML document."""
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
        "</", "<\\/"
    )
    return (
        "<!DOCTYPE html>\n"
        '<html lang="zh-CN" translate="no" class="notranslate">\n'
        "<head>\n"
        '  <meta charset="UTF-8" />\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1.0" />\n'
        '  <meta name="google" content="notranslate" />\n'
        f'  <link rel="icon" type="image/svg+xml" href="{FAVICON_URI}" />\n'
        "  <title>RADAR · IEEE-CIS 交易风控审计台</title>\n"
        f"  <style>{CSS_TEXT}</style>\n"
        "</head>\n"
        "<body>\n"
        f"{HTML_BODY}\n"
        f"  <script>window.__PORTAL_DATA__={payload};</script>\n"
        f"  <script>{JS_TEXT}</script>\n"
        "</body>\n"
        "</html>\n"
    )


def build_portal(project_root: Path | None = None) -> Path:
    """Build portal/index.html from outputs/ under project_root."""
    root = project_root or Path(__file__).resolve().parent.parent
    outputs_dir = root / "outputs"
    portal_dir = root / "portal"
    portal_dir.mkdir(parents=True, exist_ok=True)

    data = load_portal_data(outputs_dir)
    html = render_html(data)

    if "transactionid" in html.lower():
        raise ValueError("Generated HTML must not contain sensitive identifier fields.")

    target = portal_dir / "index.html"
    target.write_text(html, encoding="utf-8")
    return target


def main() -> None:
    """CLI entrypoint."""
    out_path = build_portal()
    size_kb = out_path.stat().st_size / 1024.0
    print(f"Built {out_path.name} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
