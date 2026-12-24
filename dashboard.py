import json
from html import escape
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from fraud_da.ai_assistant import analyze, public_status
from fraud_da.config import OUTPUTS
from fraud_da.dashboard_utils import (
    attribution_trend_view,
    build_ai_report,
    format_rule_dimension,
    overview_header_text,
    overview_point_layers,
    pareto_coverage_stats,
    pareto_view,
    rule_dimensions,
    threshold_options,
)

st.set_page_config(
    page_title="IEEE-CIS 交易风控监控",
    page_icon=":material/shield:",
    layout="wide",
)

# 注入防浏览器自动翻译守卫与亮色风控看板样式（主配色/字体/圆角由 config.toml 控制）
st.html(
    """
<script>
try {
  const root = document.documentElement;
  root.lang = 'zh-CN';
  root.translate = false;
  root.setAttribute('translate', 'no');
  root.classList.add('notranslate');
  if (!document.querySelector('meta[name="google"][content="notranslate"]')) {
    const meta = document.createElement('meta');
    meta.name = 'google';
    meta.content = 'notranslate';
    document.head.appendChild(meta);
  }
} catch (error) {}
</script>
<style>
  [data-testid="stMainBlockContainer"] {
    padding-top: 1.25rem;
    padding-bottom: 2rem;
    padding-left: 2rem;
    padding-right: 2rem;
    max-width: 1440px;
  }
  [data-testid="stSidebarContent"] {
    padding-top: 1.15rem;
  }
  [data-testid="stMetric"],
  [class*="st-key-card_"] {
    background-color: #FFFFFF;
    border-radius: 8px;
    box-shadow: 0 2px 8px rgba(37, 99, 235, 0.04);
  }
  [data-testid="stMetric"] {
    border: 1px solid #E2E8F0;
    padding: 0.75rem 0.95rem;
  }
  [class*="st-key-card_"] {
    border-color: #E2E8F0;
  }
  [data-testid="stSidebar"] div[role="radiogroup"] {
    gap: 2px;
  }
  [data-testid="stSidebar"] div[role="radiogroup"] label {
    padding: 6px 10px 6px 10px;
    border-radius: 0 6px 6px 0;
    border-left: 3px solid transparent;
    transition: background-color 0.15s ease, border-color 0.15s ease;
  }
  [data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {
    background-color: #EFF6FF;
    border-left: 3px solid #2563EB;
  }
  [data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) p {
    color: #1D4ED8;
    font-weight: 600;
  }
  [data-testid="stMetricLabel"] p {
    font-size: 12px;
    font-weight: 500;
    color: #64748B;
    letter-spacing: 0.01em;
  }
  [data-testid="stMetricValue"] {
    font-variant-numeric: tabular-nums;
    letter-spacing: -0.02em;
    color: #0F172A;
  }
  [data-testid="stMetricDelta"] {
    font-variant-numeric: tabular-nums;
    font-size: 12px;
  }
  [data-testid="stDataFrame"] {
    font-variant-numeric: tabular-nums;
  }
  .console-header {
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding-bottom: 10px;
    margin-bottom: 4px;
    border-bottom: 1px solid #E2E8F0;
  }
  .console-header-top {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
  }
  .console-title {
    margin: 0;
    font-size: 20px;
    font-weight: 600;
    line-height: 1.3;
    letter-spacing: -0.015em;
    color: #0F172A;
  }
  .console-meta {
    font-size: 12px;
    font-weight: 400;
    color: #64748B;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .console-subtitle {
    margin: 0;
    font-size: 13px;
    line-height: 1.45;
    color: #475569;
    font-variant-numeric: tabular-nums;
  }
  .panel-title {
    font-size: 13px;
    font-weight: 600;
    color: #0F172A;
    line-height: 1.4;
    margin: 0;
  }
  .panel-sub {
    font-size: 12px;
    color: #64748B;
    line-height: 1.4;
    margin: 0;
    font-variant-numeric: tabular-nums;
  }
  .sidebar-brand {
    padding-bottom: 10px;
    border-bottom: 1px solid #DBEAFE;
    margin-bottom: 6px;
  }
  .sidebar-brand-title {
    font-size: 14.5px;
    font-weight: 600;
    color: #0F172A;
    letter-spacing: -0.01em;
    line-height: 1.35;
  }
  .sidebar-brand-sub {
    font-size: 12px;
    color: #475569;
    margin-top: 2px;
  }
  .sidebar-kv {
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: 10px 12px;
    background: #FFFFFF;
    border: 1px solid #DBEAFE;
    border-radius: 8px;
    box-shadow: 0 1px 4px rgba(37, 99, 235, 0.04);
    font-size: 12px;
    line-height: 1.4;
  }
  .sidebar-kv-row {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 8px;
  }
  .sidebar-kv-key {
    color: #64748B;
    white-space: nowrap;
  }
  .sidebar-kv-val {
    color: #0F172A;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
    text-align: right;
    white-space: nowrap;
  }
  .sidebar-note {
    font-size: 11.5px;
    line-height: 1.55;
    color: #64748B;
    border-top: 1px solid #DBEAFE;
    padding-top: 10px;
    margin-top: 6px;
  }
  .ai-status-line {
    font-size: 12px;
    color: #475569;
    font-variant-numeric: tabular-nums;
    padding: 4px 0 2px 0;
  }
  .ai-status-dot {
    display: inline-block;
    width: 7px;
    height: 7px;
    border-radius: 999px;
    margin-right: 6px;
    vertical-align: middle;
  }
  .ai-answer-body {
    font-size: 14px;
    line-height: 1.75;
    color: #1E293B;
    padding: 4px 0 4px 14px;
    border-left: 3px solid #2563EB;
    font-variant-numeric: tabular-nums;
    max-width: 78ch;
  }
</style>
""",
    unsafe_allow_javascript=True,
)

# 亮色风控看板数据色板（宝蓝 + 珊瑚红 + 松石绿 + 暖琥珀）
C_BLUE = "#2563EB"       # 主监控色 / 正常基准 / 金额贡献
C_SKY = "#60A5FA"        # 低危分组 / 辅蓝
C_SKY_SOFT = "#93C5FD"   # 日常交易量底柱 / 控制限
C_SKY_PALE = "#BFDBFE"   # 对比基线 / 长尾柱
C_CORAL = "#E11D48"      # 超限异常 / 高危 Lift≥1 / 费率恶化 / 规则衰减
C_TEAL = "#0D9488"       # 结构改善 / 帕累托累计线 / 稳健规则
C_AMBER = "#F59E0B"      # 7 日滚动均值 / 参照线
C_MUTED = "#64748B"      # 辅助说明文本 / 基准虚线
C_LINE_SOFT = "#94A3B8"  # 引导虚线 / 零轴线

FONT_STACK = "'Inter', 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', system-ui, sans-serif"

THEME = {
    "view": {"stroke": None, "fill": "transparent"},
    "background": "transparent",
    "font": FONT_STACK,
    "axis": {
        "labelColor": "#475569",
        "titleColor": "#334155",
        "titleFontWeight": 400,
        "labelFontWeight": 400,
        "titlePadding": 8,
        "gridColor": "#EEF2F6",
        "domainColor": "#CBD5E1",
        "tickColor": "#CBD5E1",
        "labelFontSize": 11,
        "titleFontSize": 11,
    },
    "legend": {
        "labelColor": "#334155",
        "titleColor": "#0F172A",
        "labelFontSize": 11,
        "titleFontSize": 11,
        "symbolSize": 80,
    },
    "title": {
        "color": "#0F172A",
        "fontSize": 13,
        "fontWeight": 600,
        "anchor": "start",
        "offset": 8,
    },
    "header": {"labelColor": "#334155", "titleColor": "#0F172A"},
}

DIMS = {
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
}
RAW_LABELS = {
    "TransactionDT": "交易相对时间",
    "TransactionAmt": "交易金额",
    "ProductCD": "产品类型",
    "card4": "卡组织",
    "card6": "卡类型",
    "addr1": "地址编码",
    "dist1": "距离字段",
    "P_emaildomain": "付款邮箱域名",
    "R_emaildomain": "收款邮箱域名",
    "DeviceType": "设备类型",
    "DeviceInfo": "设备信息",
    "id_30": "操作系统原始值",
    "id_31": "浏览器原始值",
}
VALUE_LABELS = {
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


def display_value(dimension, value):
    if pd.isna(value) or str(value).lower() == "nan":
        return "缺失"
    text = str(value)
    if dimension == "rel_hour" and text.isdigit():
        return f"{int(text):02d}时"
    return VALUE_LABELS.get(text.lower(), text)


def queue_ai_prompt(prompt):
    st.session_state["ai_selected_prompt"] = prompt
    st.session_state["ai_question"] = prompt


@st.cache_data(show_spinner=False)
def data():
    try:
        read = lambda name, **kwargs: pd.read_csv(OUTPUTS / name, **kwargs)
        return (
            json.loads((OUTPUTS / "summary.json").read_text(encoding="utf-8")),
            read("daily_trend.csv"),
            read("anomaly_days.csv"),
            read("dimension_breakdown.csv"),
            read("loss_pareto.csv"),
            read("rule_candidates.csv"),
            read("rule_set_backtest.csv"),
            read("rule_capacity_comparison.csv"),
            read("dimension_associations.csv"),
            read("product_stratified_check.csv", dtype={"segment": "string"}),
            read("email_device_summary.csv"),
            read("month_mix.csv"),
            read("rule_queue_selected.csv", dtype={"value": "string"}),
            (OUTPUTS / "review_rule_policy.json").read_bytes(),
        )
    except FileNotFoundError as exc:
        st.error(f"缺少分析结果文件：{exc.filename}。请先运行 `python run_analysis.py`。")
        st.stop()


def style_chart(c):
    return (
        c.configure(**THEME)
        .configure_axis(labelFontSize=11, titleFontSize=11, labelLimit=170)
        .configure_legend(labelFontSize=11, titleFontSize=11)
        .configure_view(stroke=None)
        .configure_title(fontSize=13, fontWeight=600, anchor="start", color="#0F172A")
    )


def chart(c, height="content"):
    st.altair_chart(style_chart(c), width="stretch", height=height, theme=None)


def panel_title(title, subtitle=None):
    html = f'<div class="panel-title">{escape(title)}</div>'
    if subtitle:
        html += f'<div class="panel-sub">{escape(subtitle)}</div>'
    st.html(html)


def header(title, summary, meta=None):
    meta_html = f'<span class="console-meta">{escape(meta)}</span>' if meta else ""
    st.html(
        f"""
        <div class="console-header">
          <div class="console-header-top">
            <h1 class="console-title">{escape(title)}</h1>
            {meta_html}
          </div>
          <p class="console-subtitle">{escape(summary)}</p>
        </div>
        """
    )


def fmt_p(value):
    if pd.isna(value):
        return "—"
    return "<0.0001" if value < 1e-4 else f"{value:.2e}"


def card(name, **kwargs):
    return st.container(border=True, key=f"card_{name}", **kwargs)


def metric(
    label,
    value,
    delta=None,
    *,
    delta_color="off",
    delta_arrow="off",
    chart_data=None,
    help=None,
    height="content",
):
    opts = {}
    if chart_data is not None:
        opts.update(chart_data=list(chart_data), chart_type="line")
    if help:
        opts["help"] = help
    st.metric(
        label,
        value,
        delta,
        delta_color=delta_color,
        delta_arrow=delta_arrow,
        border=True,
        width="stretch",
        height=height,
        **opts,
    )


def cards(items):
    with st.container(horizontal=True, gap="small"):
        for label, value, delta, options in items:
            metric(label, value, delta, **options)


def table(frame, height=340, column_config=None):
    st.dataframe(
        frame,
        hide_index=True,
        width="stretch",
        height=height,
        column_config=column_config or {},
    )


def no_data(name):
    st.info(f"当前筛选下没有可展示的{name}。")


(
    s,
    daily,
    anomalies,
    dimensions,
    pareto,
    candidates,
    backtests,
    capacities,
    associations,
    strata,
    email_device,
    month_mix,
    frozen_rules,
    policy_download,
) = data()


def period_label(name):
    blocks = s["periods"][name]["blocks"]
    if not blocks:
        return "无数据"
    return f"Block {blocks[0]}" if len(blocks) == 1 else f"Block {blocks[0]}–{blocks[-1]}"


pages = ["总览", "维度拆解", "损失帕累托", "变化归因", "规则回测", "AI 风险解读"]
with st.sidebar:
    st.html(
        """
        <div class="sidebar-brand">
          <div class="sidebar-brand-title">IEEE-CIS 交易风控</div>
          <div class="sidebar-brand-sub">监控巡检与规则回测</div>
        </div>
        """
    )
    st.html(
        f"""
        <div class="sidebar-kv">
          <div class="sidebar-kv-row">
            <span class="sidebar-kv-key">样本交易</span>
            <span class="sidebar-kv-val">{s['total_transactions']:,} 笔</span>
          </div>
          <div class="sidebar-kv-row">
            <span class="sidebar-kv-key">观察跨度</span>
            <span class="sidebar-kv-val">{s['relative_time_days']} 天（相对时间）</span>
          </div>
          <div class="sidebar-kv-row">
            <span class="sidebar-kv-key">发现 / 回测</span>
            <span class="sidebar-kv-val">{period_label('discovery')} / {period_label('holdout')}</span>
          </div>
        </div>
        """
    )
    page = st.radio("分析页面", pages, key="page_navigation", label_visibility="collapsed")
    st.html(
        """
        <div class="sidebar-note">
          规则只在发现期筛选，回测期只做时间外检验。<br>
          时间是相对秒数（时区未知）；金额用欺诈交易金额汇总近似敞口，分组结果供排查参考，不单独下因果结论。
        </div>
        <div class="sidebar-note" style="margin-top: 8px; padding-top: 8px; font-size: 11px;">
          <b>工程化扩展</b>：Hive SQL 9/9 实跑 · Power BI 10 表/10 DAX · Linux 批处理
        </div>
        """
    )


@st.fragment
def render_overview():
    peak = anomalies.sort_values("rate").iloc[-1] if not anomalies.empty else None
    monitor = s["monitoring"]
    baseline_rate = monitor["baseline_rate"]
    adjusted, classic = monitor["adjusted"], monitor["classic"]
    rolling_stats = monitor.get("rolling", {})
    baseline_days = monitor["baseline_days"]
    overview_sub, overview_meta = overview_header_text(s, daily)
    header("交易风险总览", overview_sub, meta=overview_meta)
    with st.container(horizontal=True, gap="small"):
        metric(
            "样本交易笔数",
            f"{s['total_transactions']:,}",
            f"观察期 {s['relative_time_days']} 天",
            delta_color="blue",
            chart_data=daily.n.tail(42),
            help="小图取最近 42 天的日交易量。",
        )
        metric(
            "笔数欺诈率",
            f"{s['fraud_rate']:.2%}",
            f"欺诈 {s['fraud_transactions']:,} 笔",
            delta_color="green",
            chart_data=daily.rate.rolling(7, min_periods=1).mean().tail(42),
            help="小图取最近 42 天的 7 日滚动均值。",
        )
        metric(
            "欺诈金额近似",
            f"${s['fraud_amount_approx']:,.0f}",
            f"金额率 {s['fraud_amount_rate_bp']:.1f} bp",
            delta_color="orange",
            chart_data=daily.fraud_amount.tail(42),
            help="欺诈交易金额加总近似，未扣追回款和分摊。",
        )
        metric(
            "过离散校正超限日",
            f"{s['anomaly_days']} / {len(daily)}",
            f"峰值第 {int(peak.rel_day)} 天 · {peak.rate:.2%}" if peak is not None else "无超限日",
            delta_color="red" if peak is not None else "blue",
            chart_data=(daily.rate.lt(daily.lower) | daily.rate.gt(daily.upper))
            .rolling(7, min_periods=1)
            .sum()
            .tail(42),
            help="小图显示最近 42 天里，每天往前数 7 天有几天超限。",
        )

    methods = {
        "过离散校正": ("lower", "upper", "anomaly"),
        "经典二项 3σ": ("classic_lower", "classic_upper", "classic_anomaly"),
        f"前 {baseline_days} 日滑动": ("rolling_lower", "rolling_upper", "rolling_anomaly"),
    }
    lo, hi = int(daily.rel_day.min()), int(daily.rel_day.max())

    with card("overview_main"):
        top_left, top_right = st.columns([1.0, 1.35], vertical_alignment="center")
        with top_left:
            panel_title("日欺诈率与交易量", "按天看欺诈率波动，可换控制限口径或缩放天数")
        with top_right, st.container(horizontal=True, horizontal_alignment="right"):
            method = st.segmented_control(
                "控制限口径",
                list(methods),
                default=next(iter(methods)),
                label_visibility="collapsed",
                key="overview_method",
            )
        q1, q2 = st.columns([1.05, 1.2], vertical_alignment="center")
        with q1:
            window = (
                st.slider("相对日窗口", lo, hi, (lo, hi), key="overview_window")
                if lo < hi
                else (lo, hi)
            )
        with q2, st.container(horizontal=True, horizontal_alignment="right"):
            limits = st.toggle("控制限", True, key="overview_limits")
            rolling = st.toggle("7 日均值", True, key="overview_rolling")
            highlight = st.toggle("仅标异常日", True, key="overview_highlight")

        low_col, high_col, flag_col = methods[method or next(iter(methods))]
        v = daily[daily.rel_day.between(*window)].copy()
        v["lower"], v["upper"], v["异常"] = v[low_col], v[high_col], v[flag_col]
        x_domain = [window[0] - 1, window[1] + 1]
        tip = [
            alt.Tooltip("rel_day:Q", title="相对日", format=".0f"),
            alt.Tooltip("n:Q", title="交易笔数", format=","),
            alt.Tooltip("frauds:Q", title="欺诈笔数", format=","),
            alt.Tooltip("rate:Q", title="欺诈率", format=".2%"),
            alt.Tooltip("fraud_amount:Q", title="欺诈金额近似", format="$,.0f"),
        ]
        base = alt.Chart(v).encode(
            x=alt.X(
                "rel_day:Q",
                title="相对日（时区未知）",
                axis=alt.Axis(format="d", grid=False),
                scale=alt.Scale(domain=x_domain, nice=False),
            ),
            tooltip=tip,
        )
        color_domain = ["每日欺诈率", "7 日滚动均值", "控制限", "超限异常点"]
        color_range = [C_BLUE, C_AMBER, C_SKY_SOFT, C_CORAL]
        if not highlight:
            color_domain.append("常规交易日")
            color_range.append(C_LINE_SOFT)
        legend = alt.Legend(
            orient="top",
            direction="horizontal",
            columns=len(color_domain),
            title=None,
            symbolOpacity=1,
            offset=6,
        )
        colors = alt.Scale(domain=color_domain, range=color_range)
        layers = [
            base.transform_calculate(图层='"每日欺诈率"')
            .mark_line(strokeWidth=1.9)
            .encode(
                y=alt.Y(
                    "rate:Q",
                    title="笔数欺诈率",
                    axis=alt.Axis(format=".1%", tickCount=5),
                ),
                color=alt.Color("图层:N", scale=colors, legend=legend),
            )
        ]
        if limits:
            layers.append(
                base.transform_calculate(图层='"控制限"')
                .mark_area(opacity=0.20)
                .encode(
                    y=alt.Y("lower:Q", title="笔数欺诈率"),
                    y2="upper:Q",
                    color=alt.Color("图层:N", scale=colors, legend=legend),
                )
            )
        if rolling:
            layers.append(
                base.transform_calculate(图层='"7 日滚动均值"')
                .mark_line(strokeDash=[5, 3], strokeWidth=1.75)
                .encode(y="rolling7:Q", color=alt.Color("图层:N", scale=colors, legend=legend))
            )
        point_layers = overview_point_layers(
            base, highlight=highlight, colors=colors, legend=legend, tooltip=tip
        )
        if low_col == "rolling_lower":
            layers.append(
                base.mark_line(color=C_MUTED, strokeDash=[3, 3], strokeWidth=1).encode(
                    y=alt.Y("rolling_baseline_rate:Q", title="笔数欺诈率")
                )
            )
        else:
            layers.append(
                alt.Chart(pd.DataFrame({"rate": [baseline_rate]}))
                .mark_rule(color=C_MUTED, strokeDash=[3, 3], strokeWidth=1)
                .encode(y="rate:Q")
            )
            y_hi = max(float(v.upper.max()) if limits else 0.0, float(v.rate.max()))
            note_x = (
                monitor["baseline_last_day"] + 2
                if window[0] <= monitor["baseline_last_day"] <= window[1]
                else window[0] + 2
            )
            layers.append(
                alt.Chart(
                    pd.DataFrame(
                        {
                            "rel_day": [note_x],
                            "rate": [y_hi * 0.96],
                            "label": [f"前 {baseline_days} 天基线 {baseline_rate:.2%}"],
                        }
                    )
                )
                .mark_text(align="left", baseline="top", fontSize=10.5, color=C_MUTED)
                .encode(x="rel_day:Q", y="rate:Q", text="label:N")
            )
        day_boundary = (
            alt.Chart(pd.DataFrame({"rel_day": [monitor["baseline_last_day"]]}))
            .mark_rule(color=C_LINE_SOFT, strokeDash=[3, 3], strokeWidth=1)
            .encode(x="rel_day:Q")
        )
        top_chart = alt.layer(*layers, *point_layers)
        if window[0] <= monitor["baseline_last_day"] <= window[1]:
            top_chart = top_chart + day_boundary
        top_chart = top_chart.properties(height=255).encode(
            x=alt.X(
                "rel_day:Q",
                title=None,
                axis=alt.Axis(labels=False, ticks=False, domain=True, grid=False),
                scale=alt.Scale(domain=x_domain, nice=False),
            )
        )
        n_days = max(len(v), 1)
        bar_size = max(2.2, min(18.0, 760.0 / n_days))
        corner_radius = 0 if n_days > 45 else 2
        bars = (
            base.mark_bar(
                size=bar_size,
                cornerRadiusTopLeft=corner_radius,
                cornerRadiusTopRight=corner_radius,
            )
            .encode(
                y=alt.Y("n:Q", title="每日交易量", axis=alt.Axis(tickCount=3, format="~s")),
                color=alt.condition("datum.异常", alt.value(C_CORAL), alt.value(C_SKY_SOFT)),
            )
            .properties(height=84)
        )
        if window[0] <= monitor["baseline_last_day"] <= window[1]:
            bars = bars + day_boundary
        chart(alt.vconcat(top_chart, bars, spacing=4).resolve_scale(x="shared"), height="content")
        if low_col == "rolling_lower":
            rolling_latest = (
                float(v["rolling_sigma_z"].dropna().iloc[-1])
                if "rolling_sigma_z" in v.columns and v["rolling_sigma_z"].notna().any()
                else None
            )
            r_min = monitor.get("rolling_sigma_z_min")
            r_max = monitor.get("rolling_sigma_z_max")
            sigma_parts = []
            if rolling_latest is not None:
                sigma_parts.append(f"窗口末日 σz = {rolling_latest:.2f}")
            if r_min is not None and r_max is not None:
                sigma_parts.append(f"全期范围 {r_min:.2f}–{r_max:.2f}")
            sigma_note = f"（{'，'.join(sigma_parts)}）" if sigma_parts else ""
            st.caption(
                f"前 {baseline_days} 日滑动控制限{sigma_note}："
                f"有效评估 {monitor.get('rolling_eligible_days', 0)} 天，"
                f"超限 {rolling_stats.get('days', 0)} 天（其中偏高 {rolling_stats.get('high_days', 0)} 天，"
                f"基线期 {rolling_stats.get('baseline_alerts', 0)} 天）。"
                f"竖虚线标示第 {monitor['baseline_last_day']} 天基线截止，高亮柱为超限日。"
            )
        else:
            st.caption(
                f"基线期内报警：过离散校正 {adjusted['baseline_alerts']} 天，经典 3σ {classic['baseline_alerts']} 天。"
                f"竖虚线标示第 {monitor['baseline_last_day']} 天基线截止，高亮柱为超限日。"
            )

    left, right = st.columns([2.1, 1.0])
    with left, card("overview_anomalies"):
        panel_title("超限日明细", f"窗口内 {int(v['异常'].sum())} 天超限，按欺诈率从高到低排")
        anom_cols = [
            "相对日",
            "交易笔数",
            "欺诈笔数",
            "欺诈金额近似",
            "欺诈率",
            "7日均值",
            "控制限下界",
            "控制限上界",
        ]
        rename_map = {
            "rel_day": "相对日",
            "n": "交易笔数",
            "frauds": "欺诈笔数",
            "fraud_amount": "欺诈金额近似",
            "rate": "欺诈率",
            "rolling7": "7日均值",
            "lower": "控制限下界",
            "upper": "控制限上界",
        }
        col_cfg = {
            k: st.column_config.NumberColumn(format="%.2f%%", width="small")
            for k in ["欺诈率", "7日均值", "控制限下界", "控制限上界"]
        } | {
            "相对日": st.column_config.NumberColumn(format="%d", width="small"),
            "交易笔数": st.column_config.NumberColumn(format="localized", width="small"),
            "欺诈笔数": st.column_config.NumberColumn(format="localized", width="small"),
            "欺诈金额近似": st.column_config.NumberColumn(format="dollar", width=115),
        }
        if low_col == "rolling_lower" and "rolling_sigma_z" in v.columns:
            rename_map["rolling_sigma_z"] = "滚动 σz"
            anom_cols.append("滚动 σz")
            col_cfg["滚动 σz"] = st.column_config.NumberColumn(format="%.2f", width="small")
        shown = v[v.异常].sort_values("rate", ascending=False).rename(columns=rename_map)
        shown = shown[anom_cols].copy()
        for column in ["欺诈率", "7日均值", "控制限下界", "控制限上界"]:
            shown[column] *= 100
        table(shown, 290, col_cfg)
    with right, card("overview_missing"):
        panel_title("原始字段缺失率", "身份和设备列普遍空得多，规则覆盖受限")
        miss = pd.DataFrame(
            [
                {"field": RAW_LABELS.get(k, k), "缺失率": x}
                for k, x in s["field_missing_rates"].items()
                if k in RAW_LABELS
            ]
        ).sort_values("缺失率", ascending=False)
        chart(
            alt.Chart(miss)
            .mark_bar(size=12, cornerRadiusEnd=2)
            .encode(
                y=alt.Y("field:N", sort="-x", title=None, axis=alt.Axis(grid=False)),
                x=alt.X(
                    "缺失率:Q",
                    axis=alt.Axis(format=".0%", tickCount=4),
                    title="缺失占比",
                    scale=alt.Scale(domain=[0, 1]),
                ),
                color=alt.condition(
                    "datum.缺失率 >= 0.5", alt.value(C_BLUE), alt.value(C_SKY_PALE)
                ),
                tooltip=[
                    alt.Tooltip("field:N", title="原始字段"),
                    alt.Tooltip("缺失率:Q", title="缺失率", format=".2%"),
                ],
            )
            .properties(height=288),
            height="content",
        )


@st.fragment
def render_dimensions():
    active_dimension_label = st.session_state.get("dimension_choice", "产品类型")
    active_dimension = next(key for key, value in DIMS.items() if value == active_dimension_label)
    default_min = s["minimum_dimension_n"]
    active_groups = dimensions[
        (dimensions.dimension == active_dimension) & (dimensions.n >= default_min)
    ]
    if not active_groups.empty:
        highest_rate = active_groups.loc[active_groups.rate.idxmax()]
        largest_contribution = active_groups.loc[active_groups.loss_share.idxmax()]
        dimension_summary = (
            f"欺诈率最高为 {display_value(active_dimension, highest_rate.segment)}"
            f"（{highest_rate.rate:.2%}，Lift {highest_rate.lift:.2f}×）；"
            f"欺诈金额贡献最大为 {display_value(active_dimension, largest_contribution.segment)}"
            f"（占全局 {largest_contribution.loss_share:.2%}）。"
        )
    else:
        dimension_summary = "当前维度没有达到最低交易笔数的分组。"
    header(
        "维度风险与损失贡献",
        dimension_summary,
        meta=f"仅列样本 ≥ {default_min:,} 笔的分组 · 已做 BH-FDR",
    )

    with card("dim_filter"):
        a, b, c = st.columns([1.0, 0.95, 1.25], vertical_alignment="bottom")
        with a:
            label = st.selectbox("业务维度", list(DIMS.values()), key="dimension_choice")
        dim = next(k for k, val in DIMS.items() if val == label)
        dim_df = dimensions[dimensions.dimension == dim]
        counts, options = (
            threshold_options(dim_df["n"].unique()) if not dim_df.empty else ([], [default_min])
        )
        dim_min = counts[0] if counts else 0
        dim_max = counts[-1] if counts else 0
        with b:
            if not counts:
                st.caption("当前维度暂无分组")
                minimum = default_min
            elif len(counts) == 1:
                st.caption(f"仅 1 个分组（{counts[0]:,} 笔），无需过滤")
                minimum = counts[0]
            else:
                minimum = st.select_slider(
                    "最小交易笔数",
                    options=options,
                    value=options[0],
                    format_func=lambda value: f"{value:,} 笔",
                    key=f"min_n_sel_{dim}",
                )
        with c:
            order = st.segmented_control(
                "排序方式",
                ["按风险倍数", "按损失占比", "按笔数"],
                default="按风险倍数",
                key="dimension_order",
            )
        g = dimensions[(dimensions.dimension == dim) & (dimensions.n >= minimum)].copy()
        st.caption(f"已保留 {len(g)} / {len(dim_df)} 组（分组规模 {dim_min:,}–{dim_max:,} 笔）")

    sort = {"按风险倍数": "lift", "按损失占比": "loss_share", "按笔数": "n"}[
        order or "按风险倍数"
    ]
    if not g.empty:
        g = g.sort_values(sort, ascending=False)

    left, right = st.columns(2)
    with left, card("dim_rate"):
        panel_title("分组笔数欺诈率", f"突出显示 Lift ≥ 1 的高危组，虚线为均值 {s['fraud_rate']:.2%}")
        if g.empty:
            no_data("分组")
        else:
            z = g.head(15).copy().reset_index(drop=True)
            z["分组"] = z.segment.map(lambda value: display_value(dim, value))
            z["欺诈率标签"] = z.rate.map(lambda value: f"{value:.2%}")
            max_rate = max(float(z.rate.max()), s["fraud_rate"]) * 1.18
            chart_h = max(230, len(z) * 34 + 42)
            base = alt.Chart(z).encode(
                y=alt.Y("分组:N", sort=z["分组"].tolist(), title=None, axis=alt.Axis(grid=False)),
                tooltip=[
                    alt.Tooltip("分组:N"),
                    alt.Tooltip("n:Q", title="交易笔数", format=","),
                    alt.Tooltip("rate:Q", title="欺诈率", format=".2%"),
                    alt.Tooltip("lift:Q", title="Lift", format=".2f"),
                ],
            )
            bars = base.mark_bar(size=18, cornerRadiusEnd=3).encode(
                x=alt.X(
                    "rate:Q",
                    title="分组欺诈率",
                    axis=alt.Axis(format=".1%", tickCount=5),
                    scale=alt.Scale(domain=[0, max_rate]),
                ),
                color=alt.condition(
                    "datum.lift >= 1", alt.value(C_CORAL), alt.value(C_SKY)
                ),
            )
            labels = base.mark_text(align="left", dx=5, fontSize=10.5, color="#334155").encode(
                x="rate:Q", text="欺诈率标签:N"
            )
            ref = (
                alt.Chart(pd.DataFrame({"rate": [s["fraud_rate"]]}))
                .mark_rule(color=C_AMBER, strokeDash=[4, 3], strokeWidth=1.4)
                .encode(x="rate:Q")
            )
            chart((bars + labels + ref).properties(height=chart_h), height="content")

    with right, card("dim_loss"):
        panel_title("欺诈金额贡献占比", "按占全盘欺诈金额排，最多看前 15 组")
        if g.empty:
            no_data("分组")
        else:
            z = g.nlargest(15, "fraud_amount").copy()
            z["分组"] = z.segment.map(lambda value: display_value(dim, value))
            z["金额占比标签"] = z.loss_share.map(lambda value: f"{value:.2%}")
            max_share = max(float(z.loss_share.max()), 0.01) * 1.18
            chart_h = max(230, len(z) * 34 + 42)
            bar = (
                alt.Chart(z)
                .mark_bar(size=18, cornerRadiusEnd=3, color=C_BLUE)
                .encode(
                    y=alt.Y("分组:N", sort="-x", title=None, axis=alt.Axis(grid=False)),
                    x=alt.X(
                        "loss_share:Q",
                        title="全局欺诈金额占比",
                        axis=alt.Axis(format=".0%", tickCount=5),
                        scale=alt.Scale(domain=[0, max_share]),
                    ),
                    tooltip=[
                        alt.Tooltip("分组:N"),
                        alt.Tooltip("fraud_amount:Q", title="欺诈金额近似", format="$,.0f"),
                        alt.Tooltip("loss_share:Q", title="全局损失占比", format=".2%"),
                        alt.Tooltip("n:Q", title="交易笔数", format=","),
                    ],
                )
            )
            labels = (
                alt.Chart(z)
                .mark_text(align="left", dx=5, fontSize=10.5, color="#334155")
                .encode(y=alt.Y("分组:N", sort="-x"), x="loss_share:Q", text="金额占比标签:N")
            )
            chart((bar + labels).properties(height=chart_h), height="content")

    with card("dim_table"):
        test = associations.set_index("dimension").loc[dim]
        detail_sub = (
            f"当前维度 Cramér’s V = {test.cramers_v:.4f}，BH-FDR p 值 {fmt_p(test.p_adj_fdr)}"
            + ("（少数预期频数较低，仅供参考）" if test.sparse_expected else "")
            if pd.notna(test.cramers_v)
            else "分组效应量与置信区间明细"
        )
        panel_title("分组统计明细", detail_sub)
        if not g.empty:
            out = g.assign(
                分析维度=label,
                分组=g.segment.map(lambda value: display_value(dim, value)),
            ).rename(
                columns={
                    "n": "交易笔数",
                    "frauds": "欺诈笔数",
                    "fraud_amount": "欺诈金额近似",
                    "rate": "欺诈率",
                    "lift": "Lift",
                    "loss_share": "损失占比",
                    "p_value": "原始 p 值",
                    "p_adj_fdr": "校正 p 值",
                    "phi": "φ 效应量",
                }
            )
            out["Wilson 95% 区间"] = [
                f"{lo:.2%} – {hi:.2%}" for lo, hi in zip(out.ci95_lower, out.ci95_upper)
            ]
            out = out[
                [
                    "分析维度",
                    "分组",
                    "交易笔数",
                    "欺诈笔数",
                    "欺诈金额近似",
                    "欺诈率",
                    "Lift",
                    "损失占比",
                    "原始 p 值",
                    "校正 p 值",
                    "φ 效应量",
                    "Wilson 95% 区间",
                ]
            ].copy()
            for column in ("原始 p 值", "校正 p 值"):
                out[column] = out[column].map(fmt_p)
            out["欺诈率"] *= 100
            out["损失占比"] *= 100
            table(
                out,
                min(360, max(160, 42 + 35 * len(out))),
                {
                    "分析维度": st.column_config.TextColumn(width=82),
                    "分组": st.column_config.TextColumn(width=76),
                    "交易笔数": st.column_config.NumberColumn(format="localized", width=90),
                    "欺诈笔数": st.column_config.NumberColumn(format="localized", width=84),
                    "欺诈金额近似": st.column_config.NumberColumn(format="dollar", width=116),
                    "欺诈率": st.column_config.NumberColumn(format="%.2f%%", width=78),
                    "Lift": st.column_config.NumberColumn(format="%.2f×", width=68),
                    "损失占比": st.column_config.ProgressColumn(
                        min_value=0, max_value=100, format="%.2f%%", width=155
                    ),
                    "原始 p 值": st.column_config.TextColumn(width=86),
                    "校正 p 值": st.column_config.TextColumn(width=86),
                    "φ 效应量": st.column_config.NumberColumn(format="%.4f", width=82),
                    "Wilson 95% 区间": st.column_config.TextColumn(width=142),
                },
            )
            st.caption("维度整体和单组对余项分别做 BH-FDR。光看 p 值没用，要和效应量、区间以及金额占比一起看。")

    hm_col, assoc_col = st.columns([1.15, 1.0])
    with hm_col, card("dim_heatmap"):
        panel_title("付款邮箱 × 设备交叉欺诈率", "颜色越深风险越高，悬停看笔数")
        hm_df = email_device.copy()
        hm_df["设备类型"] = hm_df.DeviceType.map(lambda value: display_value("DeviceType", value))
        hm_df["欺诈率文本"] = hm_df.fraud_rate.map(lambda value: f"{value:.1%}")
        heat = (
            alt.Chart(hm_df)
            .mark_rect(cornerRadius=2, stroke="#FFFFFF", strokeWidth=1.5)
            .encode(
                x=alt.X("设备类型:N", title=None, axis=alt.Axis(labelAngle=0, grid=False)),
                y=alt.Y("p_email_group:N", title=None, axis=alt.Axis(grid=False)),
                color=alt.Color(
                    "fraud_rate:Q",
                    title="欺诈率",
                    scale=alt.Scale(range=["#EFF6FF", "#BAE6FD", "#60A5FA", "#F43F5E", "#BE123C"]),
                    legend=alt.Legend(format=".0%"),
                ),
                tooltip=[
                    alt.Tooltip("p_email_group:N", title="付款邮箱组"),
                    alt.Tooltip("设备类型:N", title="设备类型"),
                    alt.Tooltip("transactions:Q", title="笔数", format=","),
                    alt.Tooltip("fraud_rate:Q", title="欺诈率", format=".2%"),
                ],
            )
        )
        heat_text = (
            alt.Chart(hm_df)
            .mark_text(fontSize=10)
            .encode(
                x="设备类型:N",
                y="p_email_group:N",
                text="欺诈率文本:N",
                color=alt.condition(
                    alt.datum.fraud_rate > float(hm_df.fraud_rate.quantile(0.65)),
                    alt.value("#FFFFFF"),
                    alt.value("#0F172A"),
                ),
            )
        )
        chart((heat + heat_text).properties(height=320), height="content")

    with assoc_col, card("dim_assoc"):
        panel_title("11 维 Cramér’s V 关联强度", "全样本卡方检验与 BH-FDR 校正汇总")
        assoc_tbl = associations.sort_values("cramers_v", ascending=False).copy()
        assoc_tbl["维度"] = assoc_tbl.dimension.map(lambda k: DIMS.get(k, k))
        assoc_tbl["p_fmt"] = assoc_tbl.p_adj_fdr.map(fmt_p)
        assoc_tbl["备注"] = assoc_tbl.sparse_expected.map(
            lambda flag: "含稀疏预期频数" if flag else "正常"
        )
        table(
            assoc_tbl[["维度", "groups", "cramers_v", "p_fmt", "备注"]].rename(
                columns={
                    "groups": "分组数",
                    "cramers_v": "Cramér’s V",
                    "p_fmt": "BH-FDR p 值",
                }
            ),
            335,
            {
                "维度": st.column_config.TextColumn(width=105),
                "分组数": st.column_config.NumberColumn(format="%d", width=65),
                "Cramér’s V": st.column_config.ProgressColumn(
                    min_value=0.0, max_value=0.20, format="%.4f", width=110
                ),
                "BH-FDR p 值": st.column_config.TextColumn(width=92),
                "备注": st.column_config.TextColumn(width=108),
            },
        )

    with card("dim_strata"):
        sc_left, sc_right = st.columns([1.6, 1.0], vertical_alignment="center")
        structural = s["structure_check"]
        sub_note = (
            f"地址缺失中 C 产品占 {structural['c_share_of_addr_missing']:.2%}，"
            f"C 产品内部地址缺失率 {structural['addr_missing_share_of_c']:.2%}。"
            if structural["c_share_of_addr_missing"] is not None
            and structural["addr_missing_share_of_c"] is not None
            else "对照各层内欺诈率与 Lift，排查产品构成混淆。"
        )
        with sc_left:
            panel_title("W / 非 W 产品结构分层对照", sub_note)
        options = {**DIMS, "identity_fields_missing": "身份字段全缺"}
        with sc_right:
            field = st.selectbox(
                "分层指标",
                ["email_match", "identity_fields_missing", "addr_missing", "dist_missing"],
                format_func=options.get,
                key="stratification_dimension",
                label_visibility="collapsed",
            )
        subset = strata.loc[strata.dimension.eq(field)].copy()
        subset["条件值"] = subset.segment.map(lambda value: display_value(field, value))
        subset["欺诈率区间"] = [
            f"{lo:.2%} – {hi:.2%}" for lo, hi in zip(subset.ci95_lower, subset.ci95_upper)
        ]
        for column in ("segment_share", "stratum_rate", "rate"):
            subset[column] *= 100
        table(
            subset[
                [
                    "product_stratum",
                    "条件值",
                    "n",
                    "segment_share",
                    "stratum_rate",
                    "rate",
                    "lift",
                    "欺诈率区间",
                ]
            ].rename(
                columns={
                    "product_stratum": "产品层",
                    "条件值": "条件",
                    "n": "交易笔数",
                    "segment_share": "层内占比",
                    "stratum_rate": "层内基线",
                    "rate": "分组欺诈率",
                    "lift": "层内 Lift",
                }
            ),
            min(280, max(150, 42 + 35 * len(subset))),
            {
                "产品层": st.column_config.TextColumn(width="small"),
                "条件": st.column_config.TextColumn(width="small"),
                "交易笔数": st.column_config.NumberColumn(format="localized", width="small"),
                "层内占比": st.column_config.NumberColumn(format="%.2f%%", width="small"),
                "层内基线": st.column_config.NumberColumn(format="%.2f%%", width="small"),
                "分组欺诈率": st.column_config.NumberColumn(format="%.2f%%", width="small"),
                "层内 Lift": st.column_config.NumberColumn(format="%.2f×", width="small"),
            },
        )
        st.caption("“身份字段全缺”指设备类型、设备信息、系统和浏览器 4 列都为空。")


@st.fragment
def render_pareto():
    header(
        "欺诈金额组合帕累托",
        "看前多少个“产品 × 卡类型 × 金额段”组合，就能覆盖目标比例的欺诈金额。",
        meta=f"共 {len(pareto):,} 组 · 仅聚合统计",
    )
    target_pct = st.session_state.get("pareto_target_pct", 80)
    ctrl_col, k1, k2, k3 = st.columns([1.2, 1.0, 1.0, 1.0], vertical_alignment="top")
    with ctrl_col, card("pareto_ctrl", height="stretch"):
        target_pct = st.slider(
            "目标欺诈金额覆盖率",
            50,
            95,
            target_pct,
            5,
            format="%d%%",
            key="pareto_target_pct",
        )
    target = target_pct / 100
    cov = pareto_coverage_stats(
        pareto, target, s["total_transactions"], float(s["fraud_amount_approx"] or 0.0)
    )
    needed, tx, share, achieved = cov["needed"], cov["tx"], cov["share"], cov["achieved"]
    with k1:
        metric(
            "目标覆盖组合数", f"{needed:,}", f"实际覆盖 {achieved:.2%}", delta_color="blue", height="stretch"
        )
    with k2:
        metric("对应交易量", f"{tx:,}", f"占全体 {share:.2%}", delta_color="orange", height="stretch")
    with k3:
        metric(
            "观察期组合总数", f"{len(pareto):,}", "产品 × 卡类型 × 金额段", delta_color="green", height="stretch"
        )

    if not pareto.empty:
        p = pareto_view(pareto)
        show_limit = min(len(p), max(1, int(s.get("pareto_display_limit", 35))))
        show = p.head(show_limit).copy()
        show["是否达标内"] = show["rank"] <= needed
        rank_ticks = list(range(1, show_limit + 1, max(1, show_limit // 7)))
        rank_axis = alt.Axis(labelAngle=0, values=[t for t in rank_ticks if t <= len(show)], grid=False)
        with card("pareto_main"):
            panel_title(
                f"高损失组合与 {target_pct}% 覆盖率交点",
                f"深色柱在 {target_pct}% 目标内，浅色柱为长尾；折线为累计占比，圆点为交点",
            )
            bars = (
                alt.Chart(show)
                .mark_bar(
                    width={"band": 0.72},
                    cornerRadiusTopLeft=2,
                    cornerRadiusTopRight=2,
                )
                .encode(
                    x=alt.X("rank:O", title="损失组合排序", axis=rank_axis),
                    y=alt.Y(
                        "loss:Q",
                        title="金额近似 ($)",
                        axis=alt.Axis(format="$,.0f", tickCount=5),
                    ),
                    color=alt.condition(
                        "datum.是否达标内", alt.value(C_BLUE), alt.value(C_SKY_PALE)
                    ),
                    tooltip=[
                        alt.Tooltip("组合:N"),
                        alt.Tooltip("n:Q", title="交易笔数", format=","),
                        alt.Tooltip("loss:Q", title="金额近似", format="$,.0f"),
                    ],
                )
            )
            line = (
                alt.Chart(show)
                .mark_line(
                    color=C_TEAL,
                    strokeWidth=2.2,
                    point=alt.OverlayMarkDef(filled=True, size=28, color=C_TEAL, stroke="#FFFFFF", strokeWidth=0.8),
                )
                .encode(
                    x=alt.X("rank:O", title="损失组合排序", axis=rank_axis),
                    y=alt.Y(
                        "累计近似损失:Q",
                        title="累计占比",
                        axis=alt.Axis(format=".0%", orient="right", grid=False),
                        scale=alt.Scale(domain=[0, 1]),
                    ),
                )
            )
            rule = (
                alt.Chart(pd.DataFrame({"target": [target]}))
                .mark_rule(color=C_AMBER, strokeDash=[5, 4], strokeWidth=1.3)
                .encode(
                    y=alt.Y(
                        "target:Q",
                        axis=alt.Axis(format=".0%", orient="right"),
                        scale=alt.Scale(domain=[0, 1]),
                    )
                )
            )
            cum_layers = [line, rule]
            if 0 < needed <= len(show):
                point = (
                    alt.Chart(show.iloc[[needed - 1]])
                    .mark_point(color=C_CORAL, filled=True, size=98, stroke="#FFFFFF", strokeWidth=1.5)
                    .encode(
                        x=alt.X("rank:O", axis=rank_axis),
                        y=alt.Y(
                            "累计近似损失:Q",
                            axis=alt.Axis(format=".0%", orient="right"),
                            scale=alt.Scale(domain=[0, 1]),
                        ),
                        tooltip=[
                            alt.Tooltip("组合:N"),
                            alt.Tooltip("累计近似损失:Q", format=".2%"),
                        ],
                    )
                )
                cum_layers.append(point)
            cumulative = alt.layer(*cum_layers).resolve_scale(y="shared")
            chart(
                alt.layer(bars, cumulative)
                .resolve_scale(y="independent")
                .properties(height=305),
                height="content",
            )
            if needed > len(show):
                st.caption(
                    f"目标 {target_pct}% 需前 {needed} 个组合（超出当前展示的前 {len(show)} 组），"
                    "图中不强行标注交点；完整排名见下方明细表。"
                )

        l_col, t_col = st.columns([0.95, 1.15])
        with l_col, card("pareto_lorenz"):
            panel_title("累计交易量与欺诈金额集中度", "曲线越往上拱，说明损失越扎堆")
            curve = (
                alt.Chart(p)
                .mark_line(
                    color=C_BLUE,
                    strokeWidth=2.1,
                    point=alt.OverlayMarkDef(filled=True, size=18, color=C_BLUE),
                )
                .encode(
                    x=alt.X(
                        "cum_transaction_share:Q",
                        title="全体交易累计占比",
                        axis=alt.Axis(format=".0%"),
                        scale=alt.Scale(domain=[0, 1]),
                    ),
                    y=alt.Y(
                        "cum_loss_share:Q",
                        title="累计欺诈金额占比",
                        axis=alt.Axis(format=".0%"),
                        scale=alt.Scale(domain=[0, 1]),
                    ),
                    tooltip=[
                        alt.Tooltip("组合:N"),
                        alt.Tooltip("cum_transaction_share:Q", title="累计交易占比", format=".2%"),
                        alt.Tooltip("cum_loss_share:Q", title="累计损失占比", format=".2%"),
                    ],
                )
            )
            diag = (
                alt.Chart(pd.DataFrame({"x": [0, 1], "y": [0, 1]}))
                .mark_line(color=C_LINE_SOFT, strokeDash=[4, 4], strokeWidth=1.2)
                .encode(x="x:Q", y="y:Q")
            )
            chart((curve + diag).properties(height=280), height="content")

        with t_col, card("pareto_table"):
            panel_title("高损失组合明细（前 20 组）", f"全部 {len(p)} 组在下方折叠区")
            out = p.rename(
                columns={
                    "rank": "损失序号",
                    "n": "交易笔数",
                    "loss": "欺诈金额近似",
                    "cum_loss_share": "累计损失占比",
                    "cum_transaction_share": "累计交易占比",
                }
            )
            col_cfg = {
                "损失序号": st.column_config.NumberColumn(format="%d", width=72),
                "交易笔数": st.column_config.NumberColumn(format="localized", width=86),
                "欺诈金额近似": st.column_config.NumberColumn(format="dollar", width=116),
                "累计损失占比": st.column_config.NumberColumn(format="%.2f%%", width=98),
                "累计交易占比": st.column_config.NumberColumn(format="%.2f%%", width=98),
            }
            preview = out[
                ["损失序号", "组合", "交易笔数", "欺诈金额近似", "累计损失占比", "累计交易占比"]
            ].copy()
            preview["累计损失占比"] *= 100
            preview["累计交易占比"] *= 100
            table(preview.head(20), 290, col_cfg)
        with st.expander(f"展开查看全部 {len(preview)} 个组合明细", expanded=False):
            table(preview, 460, col_cfg)


def render_attribution():
    m = s["mix"]
    used_blocks = m.get("used_blocks") or m.get("complete_blocks") or []
    is_fallback = bool(m.get("fallback_to_incomplete", not m.get("complete_blocks")))
    if not used_blocks or "first_block" not in m:
        header("首尾时间分块变化归因", f"当前样本不足以进行 {m['full_block_days']} 天分块归因。")
        return
    first, last = (f"Block {m[key]}" for key in ("first_block", "last_block"))
    a = m["first_rate"] * 10000
    b = m["last_rate"] * 10000
    structure = m["structure_effect"] * 10000
    rate = m["rate_effect"] * 10000
    meta_text = (
        "对称 Kitagawa 分解 · 退化口径（含不完整块）"
        if is_fallback
        else f"对称 Kitagawa 分解 · 完整 {m['full_block_days']} 天块"
    )
    header(
        "首尾时间分块变化归因",
        f"{first} 到 {last} 欺诈率净变 {b - a:+.2f} bp（结构效应 {structure:+.2f} bp，组内费率效应 {rate:+.2f} bp）。",
        meta=meta_text,
    )
    if is_fallback:
        st.info(
            f"当前样本完整 {m['full_block_days']} 天块不足 2 个，已退化为基于可用块 "
            f"{', '.join(f'Block {blk}' for blk in used_blocks)}（含不完整块）的对比。"
        )
    cards(
        [
            (f"{first} 期初欺诈率", f"{m['first_rate']:.2%}", "期初完整块", {"delta_color": "blue"}),
            (f"{last} 期末欺诈率", f"{m['last_rate']:.2%}", "期末完整块", {"delta_color": "blue"}),
            (
                "总变化",
                f"{b - a:+.2f} bp",
                "欺诈率差 × 10,000",
                {
                    "delta_color": "red" if b > a else "green",
                    "delta_arrow": "up" if b > a else "down" if b < a else "off",
                },
            ),
            (
                "结构 / 费率效应",
                f"{structure:+.2f} / {rate:+.2f} bp",
                "两项相加等于总变化",
                {"delta_color": "orange"},
            ),
        ]
    )

    steps = [
        (0, "期初欺诈率", 0, a, "基准期初", f"{a / 100:.2f}%"),
        (1, "结构效应", a, a + structure, "结构改善" if structure < 0 else "结构恶化", f"{structure:+.2f} bp"),
        (2, "费率效应", a + structure, b, "费率恶化" if rate > 0 else "费率改善", f"{rate:+.2f} bp"),
        (3, "期末欺诈率", 0, b, "基准期末", f"{b / 100:.2f}%"),
    ]
    w = pd.DataFrame(steps, columns=["pos", "步骤", "start", "end", "类型", "标签"])
    w["low"] = w[["start", "end"]].min(axis=1)
    w["high"] = w[["start", "end"]].max(axis=1)
    connectors = pd.DataFrame(
        [
            {"from_pos": 0, "to_pos": 1, "y": a},
            {"from_pos": 1, "to_pos": 2, "y": a + structure},
            {"from_pos": 2, "to_pos": 3, "y": b},
        ]
    )
    x_axis = alt.Axis(
        values=[0, 1, 2, 3],
        labelExpr="datum.value === 0 ? '期初欺诈率' : datum.value === 1 ? '结构效应' : datum.value === 2 ? '费率效应' : '期末欺诈率'",
        labelAngle=0,
        grid=False,
        ticks=False,
    )
    with card("attr_waterfall"):
        panel_title(
            f"欺诈率变化桥接：{first} → 结构效应 → 组内费率效应 → {last}",
            "两端为期初/期末基准，向下压降风险，向上推高风险",
        )
        x_scale = alt.Scale(domain=[-0.5, 3.5], nice=False)
        base = alt.Chart(w).encode(
            x=alt.X("pos:Q", scale=x_scale, title=None, axis=x_axis),
            tooltip=[
                alt.Tooltip("步骤:N"),
                alt.Tooltip("类型:N"),
                alt.Tooltip("start:Q", title="桥接起点 bp", format=".2f"),
                alt.Tooltip("end:Q", title="桥接终点 bp", format=".2f"),
                alt.Tooltip("标签:N"),
            ],
        )
        bar = base.mark_bar(size=54, cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
            y=alt.Y(
                "low:Q",
                title="欺诈率（bp）",
                scale=alt.Scale(domain=[0, max(w.high.max() * 1.14, 1)]),
            ),
            y2="high:Q",
            color=alt.Color(
                "类型:N",
                scale=alt.Scale(
                    domain=["基准期初", "基准期末", "结构改善", "结构恶化", "费率恶化", "费率改善"],
                    range=[C_BLUE, C_BLUE, C_TEAL, C_CORAL, C_CORAL, C_TEAL],
                ),
                legend=None,
            ),
        )
        conn = (
            alt.Chart(connectors)
            .mark_rule(color=C_SKY_SOFT, strokeDash=[3, 3], strokeWidth=1.1)
            .encode(
                x=alt.X("from_pos:Q", scale=x_scale, title=None, axis=x_axis),
                x2="to_pos:Q",
                y="y:Q",
            )
        )
        text = base.mark_text(dy=-8, fontSize=11, fontWeight=600, color="#0F172A").encode(
            y="high:Q", text="标签:N"
        )
        chart((conn + bar + text).properties(height=255), height="content")

    d = pd.DataFrame(m["detail"])
    d["结构贡献 bp"] = (d.w1 - d.w0) * (d.r0 + d.r1) / 2 * 10000
    d["费率贡献 bp"] = (d.w0 + d.w1) / 2 * (d.r1 - d.r0) * 10000
    left, right = st.columns([0.95, 1.05])
    with left, card("attr_products"):
        panel_title("各产品结构与费率贡献", "拆看各产品线是份额变了，还是本身变差了")
        long = d.melt(
            id_vars=["product"],
            value_vars=["结构贡献 bp", "费率贡献 bp"],
            var_name="效应",
            value_name="贡献 bp",
        )
        bound = max(float(long["贡献 bp"].abs().max()) * 1.24, 1)
        bars = (
            alt.Chart(long)
            .mark_bar(size=16, cornerRadiusEnd=2)
            .encode(
                y=alt.Y("product:N", title=None, sort="-x", axis=alt.Axis(grid=False)),
                x=alt.X(
                    "贡献 bp:Q",
                    title="欺诈率变化贡献（bp）",
                    scale=alt.Scale(domain=[-bound, bound]),
                ),
                yOffset="效应:N",
                color=alt.Color(
                    "效应:N",
                    scale=alt.Scale(
                        domain=["结构贡献 bp", "费率贡献 bp"],
                        range=[C_TEAL, C_CORAL],
                    ),
                    legend=alt.Legend(orient="top", direction="horizontal", columns=2, title=None),
                ),
                tooltip=[
                    alt.Tooltip("product:N", title="产品"),
                    alt.Tooltip("效应:N"),
                    alt.Tooltip("贡献 bp:Q", format="+.2f"),
                ],
            )
        )
        labels_pos = (
            alt.Chart(long[long["贡献 bp"] >= 0])
            .mark_text(align="left", dx=4, fontSize=10, color="#334155")
            .encode(
                y=alt.Y("product:N", sort="-x"),
                x="贡献 bp:Q",
                yOffset="效应:N",
                text=alt.Text("贡献 bp:Q", format="+.1f"),
            )
        )
        labels_neg = (
            alt.Chart(long[long["贡献 bp"] < 0])
            .mark_text(align="right", dx=-4, fontSize=10, color="#334155")
            .encode(
                y=alt.Y("product:N", sort="-x"),
                x="贡献 bp:Q",
                yOffset="效应:N",
                text=alt.Text("贡献 bp:Q", format="+.1f"),
            )
        )
        zero = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color=C_LINE_SOFT).encode(x="x:Q")
        chart((bars + labels_pos + labels_neg + zero).properties(height=255), height="content")

    with right, card("attr_table"):
        panel_title("各产品线分解明细", f"{first} 与 {last} 占比、欺诈率及效应贡献")
        out = d.rename(
            columns={
                "product": "产品",
                "w0": f"{first} 占比",
                "w1": f"{last} 占比",
                "r0": f"{first} 率",
                "r1": f"{last} 率",
                "结构贡献 bp": "结构 bp",
                "费率贡献 bp": "费率 bp",
            }
        )
        for column in [f"{first} 占比", f"{last} 占比", f"{first} 率", f"{last} 率"]:
            out[column] *= 100
        table(
            out[
                [
                    "产品",
                    f"{first} 占比",
                    f"{last} 占比",
                    f"{first} 率",
                    f"{last} 率",
                    "结构 bp",
                    "费率 bp",
                ]
            ],
            255,
            {
                "产品": st.column_config.TextColumn(width="small"),
                f"{first} 占比": st.column_config.NumberColumn(format="%.2f%%", width="small"),
                f"{last} 占比": st.column_config.NumberColumn(format="%.2f%%", width="small"),
                f"{first} 率": st.column_config.NumberColumn(format="%.2f%%", width="small"),
                f"{last} 率": st.column_config.NumberColumn(format="%.2f%%", width="small"),
                "结构 bp": st.column_config.NumberColumn(format="%+.1f", width="small"),
                "费率 bp": st.column_config.NumberColumn(format="%+.1f", width="small"),
            },
        )

    t_left, t_right = st.columns([1.2, 1.0])
    with t_left, card("attr_trend"):
        trajectory, trend_sub, trend_fallback = attribution_trend_view(month_mix, m)
        trend_title = (
            "可用时间块连续趋势（退化口径）"
            if trend_fallback
            else f"完整 {m['full_block_days']} 天块连续趋势"
        )
        panel_title(trend_title, trend_sub)
        if trajectory.empty:
            no_data("时间块趋势")
        else:
            trajectory["时间块"] = trajectory.block_30d.map(lambda block: f"Block {block}")
            trajectory["欺诈率标签"] = trajectory.block_fraud_rate.map(lambda x: f"{x:.2%}")
            y_max = max(float(trajectory.block_fraud_rate.max()) * 1.18, 0.05)
            holdout_blocks = set(s["periods"]["holdout"]["blocks"])
            trajectory["阶段"] = trajectory.block_30d.map(
                lambda blk: "回测期" if blk in holdout_blocks else "发现期"
            )
            line = (
                alt.Chart(trajectory)
                .mark_line(color=C_BLUE, strokeWidth=2.2)
                .encode(
                    x=alt.X(
                        "时间块:N",
                        sort=trajectory["时间块"].tolist(),
                        title=None,
                        axis=alt.Axis(labelAngle=0, grid=False),
                    ),
                    y=alt.Y(
                        "block_fraud_rate:Q",
                        title="块内欺诈率",
                        axis=alt.Axis(format=".1%"),
                        scale=alt.Scale(domain=[0, y_max]),
                    ),
                )
            )
            pts = (
                alt.Chart(trajectory)
                .mark_point(filled=True, size=68, stroke="#FFFFFF", strokeWidth=1.3)
                .encode(
                    x=alt.X("时间块:N", sort=trajectory["时间块"].tolist()),
                    y="block_fraud_rate:Q",
                    color=alt.Color(
                        "阶段:N",
                        scale=alt.Scale(domain=["发现期", "回测期"], range=[C_BLUE, C_TEAL]),
                        legend=alt.Legend(orient="top", direction="horizontal", title=None),
                    ),
                    tooltip=[
                        alt.Tooltip("时间块:N"),
                        alt.Tooltip("阶段:N"),
                        alt.Tooltip("block_transactions:Q", title="交易笔数", format=","),
                        alt.Tooltip("block_fraud_rate:Q", title="欺诈率", format=".2%"),
                    ],
                )
            )
            lbl = (
                alt.Chart(trajectory)
                .mark_text(dy=-11, fontSize=10.5, color="#334155")
                .encode(
                    x=alt.X("时间块:N", sort=trajectory["时间块"].tolist()),
                    y="block_fraud_rate:Q",
                    text="欺诈率标签:N",
                )
            )
            chart((line + pts + lbl).properties(height=230), height="content")

    with t_right, card("attr_effects"):
        panel_title("相邻时间块效应分解", "逐块对称 Kitagawa 变化（bp）")
        effects = pd.DataFrame(m["trajectory"])
        if not effects.empty:
            effects["区间"] = effects.apply(
                lambda row: f"Block {row.first_block} → {row.last_block}", axis=1
            )
            cols = {
                "structure_effect": "结构 bp",
                "rate_effect": "费率 bp",
                "total_change": "总变化 bp",
            }
            effects[list(cols)] *= 10000
            table(
                effects[["区间", *cols]].rename(columns=cols),
                225,
                {
                    "区间": st.column_config.TextColumn(width="small"),
                    **{
                        label: st.column_config.NumberColumn(format="%+.2f", width="small")
                        for label in cols.values()
                    },
                },
            )
        tails = month_mix.loc[month_mix.is_complete.eq(False)].drop_duplicates("block_30d")
        if not tails.empty:
            detail = "、".join(
                f"Block {row.block_30d}（{int(row.days)} 天，{int(row.block_transactions):,} 笔）"
                for row in tails.itertuples()
            )
            st.caption(f"残块未纳入分解：{detail}。")


@st.fragment
def render_backtest():
    header(
        "规则复核容量与稳定性",
        f"{period_label('discovery')}（{s['periods']['discovery']['days']} 天）挑好规则并冻结，"
        f"{period_label('holdout')}（{s['periods']['holdout']['days']} 天）按天截断回测。",
        meta=f"冻结 {len(frozen_rules)} 条 · 候选 {len(backtests)} 条",
    )
    if capacities.empty:
        no_data("规则回测容量结果")
        return
    capacity_choices = [f"{value:.0%}" for value in capacities.capacity]
    with card("bt_toolbar"):
        c1, c2 = st.columns([0.85, 1.35], vertical_alignment="center")
        with c1:
            cap = st.segmented_control(
                "复核容量",
                capacity_choices,
                default=capacity_choices[0],
                key="backtest_capacity",
            )
        with c2:
            measure = st.segmented_control(
                "对比指标",
                ["精确率", "召回率", "金额覆盖率", "检出欺诈笔数"],
                default="精确率",
                key="backtest_measure",
            )
    cap = cap or capacity_choices[0]
    cv = float(cap.strip("%")) / 100
    r = capacities.iloc[(capacities.capacity - cv).abs().argsort().iloc[0]]
    base_precision = r.random_expected_frauds / r.n_reviewed if r.n_reviewed else 0
    ratio = r.precision / base_precision if base_precision else 0
    cards(
        [
            (
                "入选规则数",
                f"{int(r.rules_selected)}",
                f"复核容量 {cap}",
                {
                    "delta_color": "blue",
                    "help": "发现期优先挑每笔新增复核金额贡献高的规则，回测期沿用冻结顺序。",
                },
            ),
            (
                "回测复核 / 总命中",
                f"{int(r.n_reviewed):,}"
                + (f" / {int(r.n_hit):,}" if "n_hit" in r.index else ""),
                f"每日名额上限 {int(r.capacity_slots):,}",
                {
                    "delta_color": "blue",
                    "help": "n_reviewed 为按每日容量截断后的实际复核笔数；n_hit 为截断前规则总命中笔数。",
                },
            ),
            (
                "回测精确率",
                f"{r.precision:.2%}",
                f"随机基线 {ratio:.2f}×",
                {
                    "delta_color": "green" if ratio > 1 else "blue",
                    "delta_arrow": "up" if ratio > 1 else "off",
                    "help": f"同量随机抽检基线精确率 {base_precision:.2%}",
                },
            ),
            (
                "召回率 / 金额覆盖",
                f"{r.recall:.2%} / {r.amount_coverage:.2%}",
                f"正常交易打扰 {r.normal_interference:.2%}",
                {"delta_color": "orange"},
            ),
        ]
    )

    measure = measure or "精确率"
    specs = {
        "精确率": ("precision", "random_expected_precision", "比例"),
        "召回率": ("recall", "random_recall", "比例"),
        "金额覆盖率": ("amount_coverage", "random_amount", "比例"),
        "检出欺诈笔数": ("fraud_count", "random_expected_frauds", "笔数"),
    }
    col, _, units = specs[measure]
    z = capacities.copy()
    z["random_recall"] = z.random_expected_frauds / z.test_fraud_transactions.replace(0, 1)
    z["复核容量"] = z.capacity.map(lambda x: f"{x:.0%}")
    z["规则组合"] = z[col]
    z["随机抽检"] = (
        z.random_expected_frauds
        if measure == "检出欺诈笔数"
        else z.random_expected_frauds / z.n_reviewed.replace(0, 1)
        if measure == "精确率"
        else z.random_recall
        if measure == "召回率"
        else z.random_expected_amount_share
    )
    long = z.melt(
        id_vars="复核容量", value_vars=["规则组合", "随机抽检"], var_name="策略", value_name="值"
    )
    long["数值标签"] = long["值"].map(
        lambda value: f"{value:.2%}" if units == "比例" else f"{value:,.0f}"
    )

    left, right = st.columns(2)
    with left, card("bt_compare"):
        panel_title("规则组合 vs 等量随机抽检", f"回测期按容量对比（指标：{measure}）")
        y_max = max(float(long["值"].max()) * 1.18, 0.01)
        bar = (
            alt.Chart(long)
            .mark_bar(size=30, cornerRadiusTopLeft=2, cornerRadiusTopRight=2)
            .encode(
                x=alt.X(
                    "复核容量:N",
                    title="回测复核容量",
                    axis=alt.Axis(labelAngle=0, grid=False),
                ),
                xOffset="策略:N",
                y=alt.Y(
                    "值:Q",
                    title=measure,
                    axis=alt.Axis(format=".1%" if units == "比例" else ",.0f", tickCount=5),
                    scale=alt.Scale(domain=[0, y_max]),
                ),
                color=alt.Color(
                    "策略:N",
                    scale=alt.Scale(
                        domain=["规则组合", "随机抽检"], range=[C_BLUE, C_SKY_PALE]
                    ),
                    legend=alt.Legend(orient="top", direction="horizontal", title=None),
                ),
                tooltip=[
                    alt.Tooltip("复核容量:N"),
                    alt.Tooltip("策略:N"),
                    alt.Tooltip("值:Q", title=measure, format=".2%" if units == "比例" else ",.0f"),
                ],
            )
        )
        labels = (
            alt.Chart(long)
            .mark_text(dy=-6, fontSize=10.5, color="#334155")
            .encode(x=alt.X("复核容量:N"), xOffset="策略:N", y="值:Q", text="数值标签:N")
        )
        chart((bar + labels).properties(height=255), height="content")

    with right, card("bt_scatter"):
        if backtests.empty:
            panel_title("发现期与回测期精确率稳定性", "当前发现期没有满足筛选阈值的候选规则")
            no_data("候选规则")
        else:
            v = backtests.copy()
            v["变化"] = v.precision_test - v.precision_discovery
            v["规则"] = [
                format_rule_dimension(dimension, DIMS)
                + " · "
                + " × ".join(
                    display_value(key, val)
                    for key, val in zip(dimension.split("|"), str(value).split("|"), strict=False)
                )
                for dimension, value in zip(v.dimension, v.value, strict=True)
            ]
            stable = int((v.precision_test >= v.precision_discovery).sum())
            largest_drop = float((v.precision_test - v.precision_discovery).min() * 100)
            sub = (
                f"{len(v)} 条规则：{stable} 条持平或上升，{len(v) - stable} 条掉点"
                + (f"（最大降 {-largest_drop:.2f} pp）" if largest_drop < 0 else "")
                + "；气泡越大回测笔数越多"
            )
            panel_title("发现期与回测期精确率稳定性", sub)
            scatter = (
                alt.Chart(v)
                .mark_circle(opacity=0.86, stroke="#FFFFFF", strokeWidth=0.8)
                .encode(
                    x=alt.X(
                        "precision_discovery:Q",
                        title="发现期精确率",
                        axis=alt.Axis(format=".0%"),
                    ),
                    y=alt.Y(
                        "precision_test:Q",
                        title="回测期精确率",
                        axis=alt.Axis(format=".0%"),
                    ),
                    size=alt.Size(
                        "n_test:Q",
                        scale=alt.Scale(range=[30, 520]),
                        legend=None,
                    ),
                    color=alt.Color(
                        "变化:Q",
                        title="变化",
                        scale=alt.Scale(
                            domainMid=0,
                            range=[C_CORAL, "#DBEAFE", C_TEAL],
                        ),
                        legend=alt.Legend(format="+.0%"),
                    ),
                    tooltip=[
                        alt.Tooltip("规则:N"),
                        alt.Tooltip("precision_discovery:Q", title="发现期", format=".2%"),
                        alt.Tooltip("precision_test:Q", title="回测期", format=".2%"),
                        alt.Tooltip("变化:Q", format="+.2%"),
                        alt.Tooltip("n_test:Q", title="回测笔数", format=","),
                    ],
                )
            )
            extent = max(0.01, float(v.precision_discovery.max()), float(v.precision_test.max())) * 1.08
            ref = (
                alt.Chart(pd.DataFrame({"x": [0, extent], "y": [0, extent]}))
                .mark_line(color=C_LINE_SOFT, strokeDash=[4, 4], strokeWidth=1.2)
                .encode(x="x:Q", y="y:Q")
            )
            chart((scatter + ref).properties(height=255), height="content")

    with card("bt_frozen"):
        panel_title(f"冻结复核队列（{len(frozen_rules)} 条）", f"当前展示容量 {cap} 下的增量发现与回测贡献明细")
        if frozen_rules.empty:
            no_data("冻结规则")
        else:
            suffix = f"{int(cap.strip('%'))}pct"
            labels = {
                "priority": "优先级",
                "dimension": "规则维度",
                "value": "条件值",
                "n_discovery": "发现全量命中",
                "precision_discovery": "全量精确率",
                "n_incremental_discovery": "增量发现笔数",
            }
            if "precision_incremental_discovery" in frozen_rules.columns:
                labels["precision_incremental_discovery"] = "增量精确率"
            if "lift_incremental_discovery" in frozen_rules.columns:
                labels["lift_incremental_discovery"] = "增量 Lift"
            labels.update(
                {
                    "fraud_amount_incremental_discovery": "增量欺诈金额",
                    f"n_test_{suffix}": "回测复核笔数",
                    f"precision_test_{suffix}": "回测精确率",
                    f"recall_contribution_{suffix}": "召回贡献",
                    f"amount_coverage_{suffix}": "金额覆盖贡献",
                }
            )
            show = frozen_rules[list(labels)].rename(columns=labels).copy()
            show["条件值"] = [
                " × ".join(
                    display_value(key, val)
                    for key, val in zip(dimension.split("|"), str(value).split("|"), strict=False)
                )
                for dimension, value in zip(frozen_rules.dimension, frozen_rules.value, strict=True)
            ]
            show["规则维度"] = show["规则维度"].map(
                lambda value: format_rule_dimension(value, DIMS)
            )
            pct_cols = ["全量精确率", "回测精确率", "召回贡献", "金额覆盖贡献"]
            if "增量精确率" in show.columns:
                pct_cols.append("增量精确率")
            for column in pct_cols:
                show[column] *= 100
            frozen_cfg = {
                "优先级": st.column_config.NumberColumn(format="%d", width=60),
                "规则维度": st.column_config.TextColumn(width=155),
                "条件值": st.column_config.TextColumn(width=135),
                "发现全量命中": st.column_config.NumberColumn(format="localized", width=96),
                "全量精确率": st.column_config.NumberColumn(format="%.2f%%", width=86),
                "增量发现笔数": st.column_config.NumberColumn(format="localized", width=96),
                "增量欺诈金额": st.column_config.NumberColumn(format="dollar", width=118),
                "回测复核笔数": st.column_config.NumberColumn(format="localized", width=96),
                "回测精确率": st.column_config.NumberColumn(format="%.2f%%", width=86),
                "召回贡献": st.column_config.NumberColumn(format="%.2f%%", width=80),
                "金额覆盖贡献": st.column_config.NumberColumn(format="%.2f%%", width=96),
            }
            if "增量精确率" in show.columns:
                frozen_cfg["增量精确率"] = st.column_config.NumberColumn(format="%.2f%%", width=86)
            if "增量 Lift" in show.columns:
                frozen_cfg["增量 Lift"] = st.column_config.NumberColumn(format="%.2f×", width=82)
            table(show, min(395, 44 + 35 * len(show)), frozen_cfg)

    with card("bt_roi"):
        panel_title("净收益试算与策略导出", "试算 = 命中欺诈金额 × 假设挽回率 − 复核笔数 × 单笔成本")
        cost_col, recovery_col, result_col, dl_col = st.columns(
            [0.95, 1.15, 1.05, 0.9], vertical_alignment="center"
        )
        with cost_col:
            cost = st.number_input("单笔复核成本（$）", min_value=0.0, value=2.0, step=0.5)
        with recovery_col:
            recovery = st.slider("挽回率假设", 0, 100, 30, format="%d%%")
        with result_col:
            net = r.captured_fraud_amount * recovery / 100 - r.n_reviewed * cost
            st.metric(
                "净收益试算（$）",
                f"{net:,.2f}",
                f"容量 {cap} · 复核 {int(r.n_reviewed):,} 笔",
                delta_color="green" if net > 0 else "red" if net < 0 else "off",
            )
        with dl_col:
            st.download_button(
                "下载冻结策略 JSON",
                policy_download,
                "review_rule_policy.json",
                mime="application/json",
                width="stretch",
                on_click="ignore",
            )

    with card("bt_candidates"):
        ch_left, ch_mid, ch_right = st.columns([1.3, 0.95, 0.95], vertical_alignment="center")
        with ch_left:
            panel_title("候选单规则明细", "筛选单规则，对比发现期和回测期的精确率掉点")
        chinese_dims = rule_dimensions(backtests, tuple(DIMS.items()))
        dim_labels = {item: format_rule_dimension(item, DIMS) for item in chinese_dims}
        with ch_mid:
            chosen = st.selectbox(
                "按规则维度筛选",
                ["全部维度", *[dim_labels[item] for item in chinese_dims]],
                key="rule_dimension",
                label_visibility="collapsed",
            )
        with ch_right:
            sortby = st.selectbox(
                "候选排序",
                ["按回测精确率", "按金额覆盖率", "按发现期→回测期衰减"],
                key="rule_sort",
                label_visibility="collapsed",
            )
        selected_dimension = next(
            (item for item in chinese_dims if dim_labels[item] == chosen), None
        )
        v = (
            backtests
            if selected_dimension is None
            else backtests[backtests.dimension == selected_dimension]
        ).copy()
        v["精确率变化"] = v.precision_test - v.precision_discovery
        v = v.sort_values(
            {
                "按回测精确率": "precision_test",
                "按金额覆盖率": "amount_coverage",
                "按发现期→回测期衰减": "精确率变化",
            }[sortby],
            ascending=sortby == "按发现期→回测期衰减",
        )
        out = v.rename(
            columns={
                "dimension": "规则维度",
                "value": "规则条件",
                "n_discovery": "发现笔数",
                "precision_discovery": "发现期率",
                "n_test": "回测笔数",
                "precision_test": "回测率",
                "精确率变化": "率变化",
                "recall_test": "欺诈召回",
                "amount_coverage": "金额覆盖",
                "normal_interference": "正常打扰",
            }
        )
        out["规则维度"] = out["规则维度"].map(
            lambda value: format_rule_dimension(value, DIMS)
        )
        out["规则条件"] = [
            " × ".join(
                display_value(key, val)
                for key, val in zip(dimension.split("|"), str(value).split("|"), strict=False)
            )
            for dimension, value in zip(v.dimension, v.value, strict=True)
        ]
        for column in ["发现期率", "回测率", "率变化", "欺诈召回", "金额覆盖", "正常打扰"]:
            out[column] *= 100
        table(
            out[
                [
                    "规则维度",
                    "规则条件",
                    "发现笔数",
                    "发现期率",
                    "回测笔数",
                    "回测率",
                    "率变化",
                    "欺诈召回",
                    "金额覆盖",
                    "正常打扰",
                ]
            ],
            365,
            {
                "规则维度": st.column_config.TextColumn(width="medium"),
                "规则条件": st.column_config.TextColumn(width="medium"),
                "发现笔数": st.column_config.NumberColumn(format="localized", width="small"),
                "回测笔数": st.column_config.NumberColumn(format="localized", width="small"),
                **{
                    k: st.column_config.NumberColumn(format="%.2f%%", width="small")
                    for k in ["发现期率", "回测率", "欺诈召回", "金额覆盖", "正常打扰"]
                },
                "率变化": st.column_config.NumberColumn(format="%+.2f%%", width="small"),
            },
        )
        st.caption(
            "随机基线只是按同日抽样量算的期望值，不是真做过 A/B 实验。"
        )

    with st.expander("工程化交付：Hive SQL / Iceberg v2 / Power BI / Linux 批处理", expanded=False):
        project_root = Path(__file__).resolve().parent
        hive_dir = project_root / "sql" / "hive"
        iceberg_dir = project_root / "sql" / "iceberg"
        delivery_items: list[tuple[str, Path, str]] = []
        if hive_dir.is_dir():
            hql_files = sorted(hive_dir.glob("*.hql"))
            hql_files.sort(key=lambda p: (0 if p.name == "08_review_rule_scoring.hql" else 1, p.name))
            for p in hql_files:
                delivery_items.append((f"Hive SQL · {p.name}", p, "sql"))
        if iceberg_dir.is_dir():
            for p in sorted(iceberg_dir.glob("*.sql")):
                delivery_items.append((f"Iceberg v2 · {p.name}", p, "sql"))
        for label, rel_path, lang in [
            ("Power BI · measures.dax", "powerbi/measures.dax", "text"),
            ("Power BI · power_query_m.pq", "powerbi/power_query_m.pq", "text"),
            ("Linux 批处理 · run_daily_rules.sh", "scripts/run_daily_rules.sh", "bash"),
        ]:
            target = project_root / rel_path
            if target.is_file():
                delivery_items.append((label, target, lang))

        st.caption(
            "离线回测口径说明：Hive SQL 9 份脚本已在本地 Docker `hive-metastore` + `spark-thrift` "
            "通过 Beeline 实跑验证（9/9 PASS）；Iceberg v2 脚本已在 Spark 4.3.0 + REST Catalog "
            "完成 Schema 演化、MoR UPDATE/MERGE 与 Time Travel 实跑（3 个快照），均非线上实时拦截。"
        )
        if not delivery_items:
            st.info("未检测到可预览的工程化交付脚本文件。")
        else:
            label_map = {label: (path, lang) for label, path, lang in delivery_items}
            sel_col, dl_col = st.columns([3.2, 1.0], vertical_alignment="bottom")
            with sel_col:
                selected_label = st.selectbox(
                    "选择交付脚本",
                    list(label_map.keys()),
                    key="engineering_artifact_select",
                )
            selected_path, selected_lang = label_map[selected_label]
            content = selected_path.read_text(encoding="utf-8")
            with dl_col:
                st.download_button(
                    f"下载 {selected_path.name}",
                    data=content.encode("utf-8"),
                    file_name=selected_path.name,
                    mime="text/plain",
                    width="stretch",
                    on_click="ignore",
                )
            st.code(content, language=selected_lang, line_numbers=True)


@st.fragment
def render_ai():
    status = public_status()
    online = bool(status["configured"])
    dot_color = C_TEAL if online else C_SKY
    mode_label = "在线引擎" if online else "本地离线摘要"
    meta_text = f"{mode_label} · {status['model']}" if online else "本地离线模式"
    header(
        "AI 风险解读",
        "只把脱敏后的汇总数字发给模型。点预设问题只填到输入框里，不会自动发请求。",
        meta=meta_text,
    )
    st.html(
        f'<div class="ai-status-line">'
        f'<span class="ai-status-dot" style="background:{dot_color};"></span>'
        f'当前状态：{escape(mode_label)}'
        f' · 模型 {escape(str(status["model"]))}'
        f' · 服务域名 {escape(str(status["domain"]))}'
        f' · 配置来源 {escape(str(status["source"]))}'
        f'</div>'
    )

    report = build_ai_report(
        s, pareto, capacities, backtests, anomalies, frozen_rules=frozen_rules
    )

    prompts = [
        "为什么观察期后半段异常日明显增多？核心诱因是什么？",
        "哪些产品与卡类型组合贡献了 80% 的欺诈金额？",
        "2% 复核容量下的规则回测表现如何？哪些规则跨期衰减最严重？",
        "高缺失率字段和相对时间口径对业务落地有什么限制？",
    ]
    with card("ai_prompts"):
        panel_title("常用分析问题", "点一下只会回填到输入框，需要自己点按钮生成")
        selected_prompt = st.session_state.get("ai_selected_prompt")
        button_columns = st.columns(2)
        for index, prompt in enumerate(prompts):
            selected = selected_prompt == prompt
            button_columns[index % 2].button(
                prompt,
                key=f"ai_prompt_{index}",
                width="stretch",
                type="primary" if selected else "secondary",
                on_click=queue_ai_prompt,
                args=(prompt,),
            )
        if st.session_state.get("ai_selected_prompt"):
            st.caption(f"当前已选问题：{st.session_state['ai_selected_prompt']}")
        in_col, btn_col = st.columns([4.4, 1.0], vertical_alignment="bottom")
        with in_col:
            question = st.text_input(
                "自定义提问",
                key="ai_question",
                placeholder="想问哪项指标、规则衰减或数据口径？",
            )
        with btn_col:
            submitted = st.button("生成 AI 解读", type="primary", key="generate_ai", width="stretch")

    if submitted and question.strip():
        with st.spinner("正在生成风控解读..."):
            answer, mode = analyze(question.strip(), report)
        st.session_state["ai_answer"] = answer
        st.session_state["ai_answer_mode"] = mode

    if st.session_state.get("ai_answer"):
        answer_html = escape(st.session_state["ai_answer"]).replace("\n", "<br>")
        with card("ai_result"):
            panel_title("解读结果", st.session_state.get("ai_answer_mode", "本地离线摘要"))
            st.html(f'<div class="ai-answer-body">{answer_html}</div>')

    with st.expander("查看发送给 AI 的脱敏报告摘要"):
        report_rows = [
            {"汇总指标": key, "数值": str(value)}
            for key, value in report["summary"].items()
            if key != "field_missing_rates"
        ]
        report_rows.extend(
            {"汇总指标": f"字段缺失率 · {key}", "数值": f"{value}%"}
            for key, value in report["summary"]["field_missing_rates"].items()
        )
        st.dataframe(pd.DataFrame(report_rows), hide_index=True, width="stretch", height=250)
        st.caption(
            "同时附带脱敏聚合明细：帕累托 Top 组合、冻结规则队列（含边际增量口径）、规则容量（n_hit / n_reviewed）与跨期衰减、Kitagawa 拆解、高关联维度及高危异常日（不含 TransactionID）。"
        )
        st.json(
            {k: v for k, v in report.items() if k != "summary"},
            expanded=False,
        )


if page == "总览":
    render_overview()
elif page == "维度拆解":
    render_dimensions()
elif page == "损失帕累托":
    render_pareto()
elif page == "变化归因":
    render_attribution()
elif page == "规则回测":
    render_backtest()
elif page == "AI 风险解读":
    render_ai()
