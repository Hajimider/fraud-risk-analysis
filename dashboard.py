import json
from functools import lru_cache

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from fraud_da.config import OUTPUTS

st.set_page_config(
    page_title="交易风险分析｜风控指挥台", page_icon=":material/shield:", layout="wide"
)
THEME = {
    "view": {"stroke": None, "fill": "transparent"},
    "background": "transparent",
    "font": "sans-serif",
    "axis": {
        "labelColor": "#475569",
        "titleColor": "#0F172A",
        "gridColor": "#E2E8F0",
        "domainColor": "#CBD5E1",
        "tickColor": "#CBD5E1",
    },
    "legend": {"labelColor": "#334155", "titleColor": "#0F172A"},
    "title": {"color": "#0F172A", "fontSize": 15, "anchor": "start"},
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


@lru_cache(maxsize=1)
def data():
    read = lambda name: pd.read_csv(OUTPUTS / name)
    return (
        json.loads((OUTPUTS / "summary.json").read_text(encoding="utf-8")),
        read("daily_trend.csv"),
        read("anomaly_days.csv"),
        read("dimension_breakdown.csv"),
        read("loss_pareto.csv"),
        read("rule_candidates.csv"),
        read("rule_set_backtest.csv"),
        read("rule_capacity_comparison.csv"),
        read("ulb_amount_hour.csv"),
    )


def style_chart(c):
    return (
        c.configure(**THEME)
        .configure_axis(labelFontSize=11, titleFontSize=11, labelLimit=160)
        .configure_legend(labelFontSize=11, titleFontSize=11)
        .configure_view(stroke=None)
        .configure_title(fontSize=15, anchor="start", color="#0F172A")
    )


def chart(c, height=300):
    st.altair_chart(style_chart(c), width="stretch", height=height, theme=None)


def badges(appendix=False):
    st.markdown(
        ":blue-badge[IEEE-CIS 主分析] :red-badge[仅聚合≥30笔] :green-badge[回测期严格隔离]"
        + (" :orange-badge[ULB 独立附录]" if appendix else "")
    )


def header(k, title, summary, appendix=False):
    st.caption(f":material/monitoring:  {k}")
    st.title(title)
    badges(appendix)
    with st.container(border=True):
        st.markdown(f"**本页结论**　{summary}")


def metric(label, value, delta, *, delta_color, delta_arrow="off", chart_data=None, help=None):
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
        **opts,
    )


def cards(items):
    with st.container(horizontal=True, gap="small"):
        for label, value, delta, options in items:
            metric(label, value, delta, **options)


def table(frame, height=350, column_config=None):
    st.dataframe(
        frame, hide_index=True, width="stretch", height=height, column_config=column_config or {}
    )


def no_data(name):
    st.info(f"当前筛选下没有满足最小聚合样本要求的{name}。")


s, daily, anomalies, dimensions, pareto, candidates, backtests, capacities, ulb = data()
pages = ["总览", "维度拆解", "损失帕累托", "变化归因", "规则回测", "ULB 对照"]
with st.sidebar:
    st.markdown("### :material/shield: 澄明｜交易风控")
    st.caption("风险分析与复核决策 · IEEE-CIS")
    with st.container(border=True):
        st.markdown("**数据口径与时间边界**")
        st.metric("交易笔数", f"{s['total_transactions']:,}")
        st.markdown(
            f"观察期 **{s['relative_time_days']} 天** · `TransactionDT` 相对时间 · **时区未知**"
        )
        st.markdown("发现期分块 **0–3**　·　时间外回测 **4–5**")
    st.caption("规则筛选仅用发现期；回测期仅用于时间外检验。")
    page = st.radio("分析页面", pages, key="page_navigation")
    st.caption("金额为 `TransactionAmt` 损失近似；相关性非因果。")
if page == "总览":
    peak = anomalies.sort_values("rate").iloc[-1] if not anomalies.empty else None
    header(
        "01 / 风险态势",
        "交易风险总览",
        f"观察到 {s['anomaly_days']} 个相对日超出发现期基准 p 控制限；异常不是业务事故认定。欺诈金额按 TransactionAmt 求和，仅为损失近似。",
    )
    with st.container(horizontal=True, gap="small"):
        metric(
            "交易笔数",
            f"{s['total_transactions']:,}",
            "样本内记录",
            delta_color="blue",
            chart_data=daily.n.tail(42),
        )
        metric(
            "笔数欺诈率",
            f"{s['fraud_rate']:.2%}",
            f"Wilson 95% {s['fraud_rate_wilson_low']:.2%}–{s['fraud_rate_wilson_high']:.2%}",
            delta_color="violet",
            chart_data=daily.rate.rolling(7, min_periods=1).mean().tail(42),
            help="Sparkline 为最近 42 个有效观察日的 7 日滚动欺诈率均值。",
        )
        metric(
            "欺诈金额近似",
            f"${s['fraud_amount_approx']:,.0f}",
            f"金额欺诈率 {s['fraud_amount_rate_bp']:.1f} bp",
            delta_color="orange",
            chart_data=daily.fraud_amount.tail(42),
            help="欺诈交易 TransactionAmt 加总，不代表实际损失或赔付。",
        )
        metric(
            "p 控制图超限日",
            f"{s['anomaly_days']} / {len(daily)}",
            f"峰值相对日 {int(peak.rel_day)} · {peak.rate:.2%}" if peak is not None else "无超限日",
            delta_color="red",
            chart_data=(daily.rate.lt(daily.lower) | daily.rate.gt(daily.upper))
            .rolling(7, min_periods=1)
            .sum()
            .tail(42),
            help="Sparkline 为最近 42 个有效观察日中，每日向前 7 日窗口内超出 p 控制限的天数（1–7 天）。",
        )
    st.subheader(":material/show_chart: 相对日风险与交易量")
    lo, hi = int(daily.rel_day.min()), int(daily.rel_day.max())
    q1, q2 = st.columns([0.75, 1.25])
    with q1:
        window = st.slider("相对日窗口", lo, hi, (lo, hi), key="overview_window")
    with q2, st.container(horizontal=True):
        limit_mode = st.segmented_control("控制限口径", ["标准二项 3σ", "Laney p′ 校准"], default="标准二项 3σ", key="overview_limit_mode")
        limits = st.toggle("显示控制限", True, key="overview_limits")
        rolling = st.toggle("显示 7 日均值", True, key="overview_rolling")
        highlight = st.toggle("仅突出异常日", True, key="overview_highlight")
    v = daily[daily.rel_day.between(*window)].copy()
    lower_col, upper_col = ("lower_laney", "upper_laney") if limit_mode == "Laney p′ 校准" else ("lower", "upper")
    v["异常"] = v.rate.lt(v[lower_col]) | v.rate.gt(v[upper_col])
    tip = [
        alt.Tooltip("rel_day:Q", title="相对日", format=".0f"),
        alt.Tooltip("n:Q", title="交易笔数", format=","),
        alt.Tooltip("frauds:Q", title="欺诈笔数", format=","),
        alt.Tooltip("rate:Q", title="欺诈率", format=".2%"),
        alt.Tooltip("fraud_amount:Q", title="欺诈金额近似", format="$,.0f"),
    ]
    base = alt.Chart(v).encode(
        x=alt.X("rel_day:Q", title="相对日（时区未知）", axis=alt.Axis(format="d")), tooltip=tip
    )
    legend = alt.Legend(orient="top", direction="horizontal", columns=4, title=None)
    colors = alt.Scale(
        domain=["每日欺诈率", "7 日滚动均值", "控制限", "超限异常点"],
        range=["#1D4ED8", "#D97706", "#3B82F6", "#DC2626"],
    )
    layers = [
        base.transform_calculate(图层='"每日欺诈率"')
        .mark_line(strokeWidth=2)
        .encode(
            y=alt.Y("rate:Q", title="笔数欺诈率", axis=alt.Axis(format=".1%")),
            color=alt.Color("图层:N", scale=colors, legend=legend),
        )
    ]
    if limits:
        layers.append(
            base.transform_calculate(图层='"3σ 控制限"')
            .mark_area(opacity=0.12)
            .encode(
                y=alt.Y("lower:Q", title="笔数欺诈率"),
                y2="upper:Q",
                color=alt.Color("图层:N", scale=colors, legend=legend),
            )
        )
    if rolling:
        layers.append(
            base.transform_calculate(图层='"7 日滚动均值"')
            .mark_line(strokeDash=[6, 4], strokeWidth=2)
            .encode(
                y="rolling7:Q", color=alt.Color("图层:N", scale=colors, legend=legend)
            )
        )
    points = (
        base.transform_filter("datum.异常 === true" if highlight else "datum.n >= 30")
        .transform_calculate(图层='"超限异常点"')
        .mark_point(filled=True, size=70)
        .encode(
            y="rate:Q",
            color=alt.Color("图层:N", scale=colors, legend=legend),
            tooltip=tip[:4],
        )
    )
    top = alt.layer(*layers, points).properties(height=245, title="欺诈率、7 日滚动均值与 p 控制限")
    bars = (
        base.mark_bar()
        .encode(
            y=alt.Y("n:Q", title="每日交易笔数"),
            color=alt.condition("datum.异常", alt.value("#DC2626"), alt.value("#93C5FD")),
        )
        .properties(height=105, title="每日交易量")
    )
    chart(alt.vconcat(top, bars, spacing=8).resolve_scale(x="shared"), height=410)
    left, right = st.columns([1.15, 0.85])
    with left, st.container(border=True):
        st.markdown("**:material/warning: 控制限超限日明细**")
        shown = (
            v[v.异常]
            .sort_values("rate", ascending=False)
            .rename(
                columns={
                    "rel_day": "相对日",
                    "n": "交易笔数",
                    "frauds": "欺诈笔数",
                    "fraud_amount": "欺诈金额近似",
                    "rate": "欺诈率",
                    "rolling7": "7日均值",
                    "lower": "控制限下界",
                    "upper": "控制限上界",
                }
            )
        )
        table(
            shown,
            280,
            {
                k: st.column_config.NumberColumn(format="percent")
                for k in ["欺诈率", "7日均值", "控制限下界", "控制限上界"]
            }
            | {"欺诈金额近似": st.column_config.NumberColumn(format="$%.2f")},
        )
    with right, st.container(border=True):
        st.markdown("**:material/database: 原始字段缺失率**")
        miss = pd.DataFrame(
            [
                {"field": RAW_LABELS.get(k, k), "缺失率": x}
                for k, x in s["field_missing_rates"].items()
                if k in RAW_LABELS
            ]
        ).sort_values("缺失率", ascending=False)
        chart(
            alt.Chart(miss)
            .mark_bar(cornerRadiusEnd=3, color="#0284C7")
            .encode(
                y=alt.Y("field:N", sort="-x", title=None),
                x=alt.X("缺失率:Q", axis=alt.Axis(format=".0%"), title="原始值缺失占比"),
                tooltip=[
                    alt.Tooltip("field:N", title="原始字段"),
                    alt.Tooltip("缺失率:Q", title="缺失率", format=".2%"),
                ],
            )
            .properties(height=245),
            280,
        )
    st.caption("标准二项 3σ 与 Laney p′ 校准超限日数见上方指标；两者均以 Block 0 前 30 个有效相对日估计，Block 0 后欺诈率结构性抬升需另行监控。")
elif page == "维度拆解":
    header(
        "02 / 风险分层",
        "维度风险与损失贡献",
        "欺诈率与欺诈金额占比回答不同问题；Wilson 区间体现估计不确定性，Holm 校正处理多重检验，相关性不能解释为因果。",
    )
    a, b, c = st.columns([1.0, 0.9, 1.35])
    with a:
        label = st.selectbox("业务维度", list(DIMS.values()), key="dimension_choice")
    with b:
        minimum = st.slider("最小交易笔数", 500, 5000, 500, 100, key="dimension_minimum")
    with c:
        order = st.segmented_control(
            "排序方式",
            ["按 Lift", "按损失占比", "按笔数"],
            default="按 Lift",
            key="dimension_order",
        )
    dim = next(k for k, val in DIMS.items() if val == label)
    g = dimensions[(dimensions.dimension == dim) & (dimensions.n >= minimum)].copy()
    sort = {"按 Lift": "lift", "按损失占比": "loss_share", "按笔数": "n"}[order or "按 Lift"]
    if not g.empty:
        g = g.sort_values(sort, ascending=False)
    left, right = st.columns(2)
    with left, st.container(border=True):
        st.markdown("**分组笔数欺诈率 · Wilson 95%**")
        if g.empty:
            no_data("分组")
        else:
            z = g.head(15).copy().reset_index(drop=True)
            z["分组"] = z.segment.astype(str)
            base = alt.Chart(z).encode(
                y=alt.Y("分组:N", sort=z["分组"].tolist(), title=None),
                tooltip=[
                    alt.Tooltip("分组:N"),
                    alt.Tooltip("n:Q", title="交易笔数", format=","),
                    alt.Tooltip("rate:Q", title="欺诈率", format=".2%"),
                    alt.Tooltip("lift:Q", title="Lift", format=".2f"),
                    alt.Tooltip("wilson_low:Q", title="Wilson 下界", format=".2%"),
                    alt.Tooltip("wilson_high:Q", title="Wilson 上界", format=".2%"),
                ],
            )
            bars = base.mark_bar(cornerRadiusEnd=3).encode(
                x=alt.X("rate:Q", title="分组欺诈率", axis=alt.Axis(format=".1%")),
                color=alt.condition("datum.lift >= 1", alt.value("#DC2626"), alt.value("#059669")),
            )
            err = base.mark_errorbar(color="#334155", ticks=True).encode(
                x=alt.X("wilson_low:Q", title="分组欺诈率", axis=alt.Axis(format=".1%")),
                x2="wilson_high:Q",
            )
            ref = (
                alt.Chart(pd.DataFrame({"rate": [s["fraud_rate"]]}))
                .mark_rule(color="#D97706", strokeDash=[5, 4])
                .encode(x="rate:Q")
            )
            chart((bars + err + ref).properties(height=350), 390)
            st.caption(f"橙虚线为全局欺诈率 {s['fraud_rate']:.2%}；展示最多 15 组。")
    with right, st.container(border=True):
        st.markdown("**欺诈金额贡献 · 全体交易为分母**")
        if g.empty:
            no_data("分组")
        else:
            z = g.nlargest(15, "fraud_amount").copy()
            z["分组"] = z.segment.astype(str)
            chart(
                alt.Chart(z)
                .mark_bar(cornerRadiusEnd=3, color="#6D28D9")
                .encode(
                    y=alt.Y("分组:N", sort="-x", title=None),
                    x=alt.X("loss_share:Q", title="全局欺诈金额占比", axis=alt.Axis(format=".0%")),
                    tooltip=[
                        alt.Tooltip("分组:N"),
                        alt.Tooltip("fraud_amount:Q", title="欺诈金额近似", format="$,.0f"),
                        alt.Tooltip("loss_share:Q", title="全局损失占比", format=".2%"),
                        alt.Tooltip("n:Q", title="交易笔数", format=","),
                    ],
                )
                .properties(height=350),
                390,
            )
    st.subheader("分组统计明细")
    if not g.empty:
        out = g.assign(
            分析维度=label,
            分组=g.segment.astype(str),
            Wilson区间=g.apply(lambda r: f"{r.wilson_low:.2%}–{r.wilson_high:.2%}", axis=1),
        ).rename(
            columns={
                "n": "交易笔数",
                "frauds": "欺诈笔数",
                "fraud_amount": "欺诈金额近似",
                "rate": "欺诈率",
                "lift": "Lift",
                "loss_share": "损失占比",
                "p_value": "原始 p 值",
                "p_holm": "Holm 校正 p 值",
            }
        )
        out = out[
            [
                "分析维度",
                "分组",
                "交易笔数",
                "欺诈笔数",
                "欺诈金额近似",
                "欺诈率",
                "Wilson区间",
                "Lift",
                "损失占比",
                "原始 p 值",
                "Holm 校正 p 值",
            ]
        ].rename(columns={"Wilson区间": "Wilson 95% 区间"})
        table(
            out,
            380,
            {
                "欺诈金额近似": st.column_config.NumberColumn(format="$%.2f"),
                "欺诈率": st.column_config.NumberColumn(format="percent"),
                "损失占比": st.column_config.ProgressColumn(
                    min_value=0, max_value=1, format="percent"
                ),
                "原始 p 值": st.column_config.NumberColumn(format="scientific"),
                "Holm 校正 p 值": st.column_config.NumberColumn(format="scientific"),
            },
        )
elif page == "损失帕累托":
    header(
        "03 / 损失集中",
        "欺诈金额组合帕累托",
        "展示欺诈金额在产品、卡类型与金额组合中的集中程度；TransactionAmt 为损失近似，不代表实际赔付。",
    )
    target_pct = st.session_state.get("pareto_target_pct", 80)
    target_pct = st.slider(
        "目标欺诈金额覆盖率", 50, 95, target_pct, 5, format="%d%%", key="pareto_target_pct"
    )
    target = target_pct / 100
    needed = int((pareto.cum_loss_share < target).sum() + 1) if not pareto.empty else 0
    selected = pareto.head(needed)
    tx = int(selected.n.sum())
    share = tx / s["total_transactions"]
    achieved = (
        float(selected.loss.sum() / s["fraud_amount_approx"]) if s["fraud_amount_approx"] else 0
    )
    cards(
        [
            ("目标覆盖组合数", f"{needed:,}", f"实际覆盖 {achieved:.2%}", {"delta_color": "blue"}),
            ("组合对应交易量", f"{tx:,}", f"占全体 {share:.2%}", {"delta_color": "orange"}),
            ("观察期组合总数", f"{len(pareto):,}", "每组合至少 30 笔", {"delta_color": "green"}),
        ]
    )
    if not pareto.empty:
        p = pareto.copy()
        p["组合"] = (
            p.ProductCD.astype(str)
            + " × "
            + p.card6.astype(str)
            + " × "
            + p.amount_band.astype(str)
        )
        p["rank"] = np.arange(1, len(p) + 1)
        p["累计近似损失"] = p.cum_loss_share
        show = p.head(45)
        bars = (
            alt.Chart(show)
            .mark_bar(color="#1D4ED8", opacity=0.78)
            .encode(
                x=alt.X("rank:Q", title="损失组合排序", axis=alt.Axis(format="d")),
                y=alt.Y("loss:Q", title="单组合欺诈金额近似", axis=alt.Axis(format="$,.0f")),
                tooltip=[
                    alt.Tooltip("组合:N"),
                    alt.Tooltip("n:Q", title="交易笔数", format=","),
                    alt.Tooltip("loss:Q", title="金额近似", format="$,.0f"),
                ],
            )
        )
        line = (
            alt.Chart(p)
            .mark_line(
                color="#059669", strokeWidth=2, point=alt.OverlayMarkDef(filled=True, size=25)
            )
            .encode(
                x=alt.X("rank:Q", title="损失组合排序"),
                y=alt.Y(
                    "累计近似损失:Q",
                    title="全局累计金额占比",
                    axis=alt.Axis(format=".0%", orient="right"),
                ),
            )
        )
        rule = (
            alt.Chart(pd.DataFrame({"target": [target]}))
            .mark_rule(color="#D97706", strokeDash=[6, 4])
            .encode(y=alt.Y("target:Q", axis=alt.Axis(format=".0%", orient="right")))
        )
        point = (
            alt.Chart(p.iloc[[min(needed - 1, len(p) - 1)]])
            .mark_point(color="#DC2626", filled=True, size=100)
            .encode(
                x="rank:Q",
                y=alt.Y("累计近似损失:Q", axis=alt.Axis(format=".0%", orient="right")),
                tooltip=[alt.Tooltip("组合:N"), alt.Tooltip("累计近似损失:Q", format=".2%")],
            )
        )
        cumulative = alt.layer(line, rule, point).resolve_scale(y="shared")
        chart(
            alt.layer(bars, cumulative)
            .resolve_scale(y="independent")
            .properties(height=285, title="高损失组合与覆盖率交点"),
            325,
        )
        st.caption(
            f"橙虚线为动态目标 {target:.0%}，红点为达到目标的最少组合数 {needed}；双轴单位不同。"
        )
        l = (
            alt.Chart(p)
            .mark_line(
                color="#6D28D9", strokeWidth=2.5, point=alt.OverlayMarkDef(filled=True, size=20)
            )
            .encode(
                x=alt.X(
                    "cum_transaction_share:Q", title="全体交易累计占比", axis=alt.Axis(format=".0%")
                ),
                y=alt.Y("cum_loss_share:Q", title="全局近似损失占比", axis=alt.Axis(format=".0%")),
                tooltip=[
                    alt.Tooltip("组合:N"),
                    alt.Tooltip("cum_transaction_share:Q", title="累计交易占比", format=".2%"),
                    alt.Tooltip("cum_loss_share:Q", title="累计损失占比", format=".2%"),
                ],
            )
        )
        diag = (
            alt.Chart(pd.DataFrame({"x": [0, 1], "y": [0, 1]}))
            .mark_line(color="#D97706", strokeDash=[5, 4])
            .encode(x="x:Q", y="y:Q")
        )
        chart((l + diag).properties(height=225, title="累计交易量与累计欺诈金额集中度"), 265)
        st.subheader("组合明细")
        out = p.rename(
            columns={
                "rank": "损失序号",
                "n": "交易笔数",
                "loss": "欺诈金额近似",
                "cum_loss_share": "累计损失占比",
                "cum_transaction_share": "累计交易占比",
            }
        )
        table(
            out[["损失序号", "组合", "交易笔数", "欺诈金额近似", "累计损失占比", "累计交易占比"]],
            350,
            {
                "欺诈金额近似": st.column_config.NumberColumn(format="$%.2f"),
                "累计损失占比": st.column_config.NumberColumn(format="percent"),
                "累计交易占比": st.column_config.NumberColumn(format="percent"),
            },
        )
elif page == "变化归因":
    m = s["mix"]
    a = m["first_rate"] * 10000
    b = m["last_rate"] * 10000
    structure = m["structure_effect"] * 10000
    rate = m["rate_effect"] * 10000
    header(
        "04 / 率变化桥接",
        "首尾时间分块变化归因",
        f"Block 0 至 Block 5 欺诈率变化 {b - a:+.2f} bp；结构效应 {structure:+.2f} bp、组内费率效应 {rate:+.2f} bp。这是率差分解而非因果结论。",
    )
    cards(
        [
            ("Block 0 期初欺诈率", f"{m['first_rate']:.2%}", "分块 0", {"delta_color": "blue"}),
            ("Block 5 期末欺诈率", f"{m['last_rate']:.2%}", "分块 5", {"delta_color": "red"}),
            (
                "总变化",
                f"{b - a:+.2f} bp",
                "欺诈率差 × 10,000",
                {"delta_color": "red", "delta_arrow": "up" if b > a else "down" if b < a else "off"},
            ),
            (
                "结构 / 费率效应",
                f"{structure:+.2f} / {rate:+.2f} bp",
                "两项之和为总变化",
                {"delta_color": "orange"},
            ),
        ]
    )
    steps = [
        ("期初欺诈率", 0, a, "基准", f"{a / 100:.2f}%"),
        ("结构效应", a, a + structure, "结构", f"{structure:+.2f} bp"),
        ("费率效应", a + structure, b, "费率", f"{rate:+.2f} bp"),
        ("期末欺诈率", 0, b, "基准", f"{b / 100:.2f}%"),
    ]
    w = pd.DataFrame(steps, columns=["步骤", "start", "end", "类型", "标签"])
    w["low"] = w[["start", "end"]].min(axis=1)
    w["high"] = w[["start", "end"]].max(axis=1)
    base = alt.Chart(w).encode(
        x=alt.X("步骤:N", sort=[t[0] for t in steps], title=None),
        tooltip=[
            alt.Tooltip("步骤:N"),
            alt.Tooltip("类型:N"),
            alt.Tooltip("start:Q", title="桥接起点 bp", format=".2f"),
            alt.Tooltip("end:Q", title="桥接终点 bp", format=".2f"),
            alt.Tooltip("标签:N"),
        ],
    )
    bar = base.mark_bar(size=75, cornerRadius=3).encode(
        y=alt.Y("low:Q", title="欺诈率（bp）", scale=alt.Scale(domain=[0, b + 30])),
        y2="high:Q",
        color=alt.Color(
            "类型:N",
            scale=alt.Scale(
                domain=["基准", "结构", "费率"], range=["#1D4ED8", "#059669", "#DC2626"]
            ),
            legend=None,
        ),
    )
    text = base.mark_text(dy=-8, color="#0F172A").encode(y="high:Q", text="标签:N")
    chart((bar + text).properties(height=260, title="期初 → 结构效应 → 组内费率效应 → 期末"), 300)
    d = pd.DataFrame(m["detail"])
    d["结构贡献 bp"] = (d.w1 - d.w0) * d.r0 * 10000
    d["费率贡献 bp"] = d.w1 * (d.r1 - d.r0) * 10000
    left, right = st.columns([0.75, 1.25])
    with left, st.container(border=True):
        st.markdown("**各产品结构与费率贡献**")
        long = d.melt(
            id_vars=["product"],
            value_vars=["结构贡献 bp", "费率贡献 bp"],
            var_name="效应",
            value_name="贡献 bp",
        )
        bars = alt.Chart(long).mark_bar().encode(
            y=alt.Y("product:N", title="产品", sort="-x"),
            x=alt.X("贡献 bp:Q", title="欺诈率变化贡献（bp）"),
            yOffset="效应:N",
            color=alt.Color(
                "效应:N",
                scale=alt.Scale(
                    domain=["结构贡献 bp", "费率贡献 bp"], range=["#059669", "#DC2626"]
                ),
                legend=alt.Legend(orient="top", direction="horizontal", columns=2, title=None),
            ),
            tooltip=[
                alt.Tooltip("product:N"),
                alt.Tooltip("效应:N"),
                alt.Tooltip("贡献 bp:Q", format="+.2f"),
            ],
        )
        labels = alt.Chart(long).mark_text(align="left", dx=4, fontSize=10).encode(
            y=alt.Y("product:N", sort="-x"),
            x="贡献 bp:Q",
            yOffset="效应:N",
            text=alt.Text("贡献 bp:Q", format="+.1f"),
        )
        chart((bars + labels).properties(height=255), 295)
    with right, st.container(border=True):
        st.markdown("**ProductCD 分解明细**")
        out = d.rename(
            columns={
                "product": "产品",
                "w0": "Block 0 占比",
                "w1": "Block 5 占比",
                "r0": "Block 0 率",
                "r1": "Block 5 率",
                "结构贡献 bp": "结构 bp",
                "费率贡献 bp": "费率 bp",
            }
        )
        table(
            out[
                [
                    "产品",
                    "Block 0 占比",
                    "Block 5 占比",
                    "Block 0 率",
                    "Block 5 率",
                    "结构 bp",
                    "费率 bp",
                ]
            ],
            260,
            {
                "产品": st.column_config.TextColumn(width="small"),
                "Block 0 占比": st.column_config.NumberColumn(format="percent", width="small"),
                "Block 5 占比": st.column_config.NumberColumn(format="percent", width="small"),
                "Block 0 率": st.column_config.NumberColumn(format="percent", width="small"),
                "Block 5 率": st.column_config.NumberColumn(format="percent", width="small"),
                "结构 bp": st.column_config.NumberColumn(format="%+.1f", width="small"),
                "费率 bp": st.column_config.NumberColumn(format="%+.1f", width="small"),
            },
        )
elif page == "规则回测":
    header(
        "05 / 时间外检验",
        "规则复核容量与稳定性",
        "规则候选仅用 Block 0–3 发现，Block 4–5 独立回测；回测期不参与筛选。随机抽检按相同复核量估算，仅是基线，不能解释为上线收益或因果效果。",
    )
    c1, c2 = st.columns(2)
    with c1:
        cap = st.segmented_control(
            "复核容量", ["2%", "3%", "5%"], default="2%", key="backtest_capacity"
        )
    with c2:
        measure = st.segmented_control(
            "对比指标",
            ["精确率", "召回率", "金额覆盖率", "检出欺诈笔数"],
            default="精确率",
            key="backtest_measure",
        )
    cv = float((cap or "2%").strip("%")) / 100
    r = capacities.iloc[(capacities.capacity - cv).abs().argsort().iloc[0]]
    base_precision = r.random_expected_frauds / r.n_reviewed if r.n_reviewed else 0
    ratio = r.precision / base_precision if base_precision else 0
    cards(
        [
            ("选中规则数", f"{int(r.rules_selected)}", f"容量 {cap}", {"delta_color": "blue"}),
            ("回测复核笔数", f"{int(r.n_reviewed):,}", "Block 4–5", {"delta_color": "violet"}),
            (
                "回测精确率",
                f"{r.precision:.2%}",
                f"随机基线 {ratio:.2f}×",
                {
                    "delta_color": "green",
                    "delta_arrow": "up" if ratio > 1 else "off",
                    "help": f"Wilson 95% {r.precision_wilson_low:.2%}–{r.precision_wilson_high:.2%}；随机基线精确率 {base_precision:.2%}",
                },
            ),
            (
                "召回率 / 金额覆盖",
                f"{r.recall:.2%} / {r.amount_coverage:.2%}",
                "回测期",
                {"delta_color": "blue"},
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
    col, rand, units = specs[measure]
    z = capacities.copy()
    z["random_recall"] = z.random_expected_frauds / z.test_fraud_transactions.replace(0, 1)
    z["复核容量"] = z.capacity.map(lambda x: f"{x:.0%}")
    z["规则组合"] = z[col]
    z["随机抽检"] = (
        z.random_expected_frauds
        if measure == "检出欺诈笔数"
        else z.random_expected_frauds / z.n_reviewed
        if measure == "精确率"
        else z.random_recall
        if measure == "召回率"
        else z.random_expected_amount_share
    )
    long = z.melt(
        id_vars="复核容量", value_vars=["规则组合", "随机抽检"], var_name="策略", value_name="值"
    )
    left, right = st.columns(2)
    with left, st.container(border=True):
        st.markdown("**Greedy 规则组合 vs 等量随机抽检**")
        chart(
            alt.Chart(long)
            .mark_bar()
            .encode(
                x=alt.X("复核容量:N", title="回测复核容量", axis=alt.Axis(labelAngle=0)),
                xOffset="策略:N",
                y=alt.Y(
                    "值:Q",
                    title=measure,
                    axis=alt.Axis(format=".1%" if units == "比例" else ",.0f"),
                ),
                color=alt.Color(
                    "策略:N",
                    scale=alt.Scale(domain=["规则组合", "随机抽检"], range=["#1D4ED8", "#94A3B8"]),
                    title=None,
                ),
                tooltip=[
                    alt.Tooltip("复核容量:N"),
                    alt.Tooltip("策略:N"),
                    alt.Tooltip("值:Q", title=measure, format=".2%" if units == "比例" else ",.0f"),
                ],
            )
            .properties(height=255),
            295,
        )
    with right, st.container(border=True):
        st.markdown("**发现期与回测期精确率稳定性**")
        v = backtests.copy()
        v["变化"] = v.precision_test - v.precision_discovery
        v["规则"] = v.dimension + " · " + v.value
        scatter = (
            alt.Chart(v)
            .mark_circle(opacity=0.85, stroke="#FFFFFF")
            .encode(
                x=alt.X("precision_discovery:Q", title="发现期精确率", axis=alt.Axis(format=".0%")),
                y=alt.Y("precision_test:Q", title="回测期精确率", axis=alt.Axis(format=".0%")),
                size=alt.Size("n_test:Q", title="回测笔数", scale=alt.Scale(range=[30, 600])),
                color=alt.Color(
                    "变化:Q",
                    title="精确率变化",
                    scale=alt.Scale(domainMid=0, range=["#DC2626", "#D97706", "#059669"]),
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
        extent = max(float(v.precision_discovery.max()), float(v.precision_test.max()), 0.01) * 1.08
        ref = (
            alt.Chart(pd.DataFrame({"x": [0, extent], "y": [0, extent]}))
            .mark_line(color="#6D28D9", strokeDash=[6, 4])
            .encode(x="x:Q", y="y:Q")
        )
        chart((scatter + ref).properties(height=255), 295)
    a, b = st.columns(2)
    with a:
        chosen = st.multiselect(
            "候选规则维度",
            sorted(backtests.dimension.unique()),
            default=sorted(backtests.dimension.unique()),
            key="rule_dimensions",
        )
    with b:
        sortby = st.selectbox(
            "候选排序", ["按回测精确率", "按金额覆盖率", "按发现期→回测期衰减"], key="rule_sort"
        )
    v = backtests[backtests.dimension.isin(chosen)].copy()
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
            "n_discovery": "发现期笔数",
            "precision_discovery": "发现期精确率",
            "n_test": "回测命中笔数",
            "precision_test": "回测精确率",
            "recall_test": "欺诈召回率",
            "amount_coverage": "欺诈金额覆盖率",
            "normal_interference": "正常交易打扰率",
        }
    )
    table(
        out[
            [
                "规则维度",
                "规则条件",
                "发现期笔数",
                "发现期精确率",
                "回测命中笔数",
                "回测精确率",
                "精确率变化",
                "欺诈召回率",
                "欺诈金额覆盖率",
                "正常交易打扰率",
            ]
        ],
        365,
        {
            k: st.column_config.NumberColumn(format="percent")
            for k in [
                "发现期精确率",
                "回测精确率",
                "精确率变化",
                "欺诈召回率",
                "欺诈金额覆盖率",
                "正常交易打扰率",
            ]
        },
    )
    st.caption(
        "随机欺诈笔数为等量抽样期望；金额覆盖的随机基线按抽样比例近似。两者并非随机实验结论。"
    )
else:
    u = ulb.copy()
    u["fraud_rate"] = u.frauds / u.n
    u["amount_band"] = pd.Categorical(
        u.amount_band,
        categories=["<25", "25-50", "50-100", "100-200", "200-500", "500-1000", ">=1000"],
        ordered=True,
    )
    us = s["ulb"]
    header(
        "06 / 独立附录",
        "ULB 数据对照",
        "以下结果来自独立 ULB 匿名信用卡数据集，只作金额与相对小时模式对照，不进入 IEEE-CIS 主结论或规则筛选；相对小时无时区信息。",
        True,
    )
    cards(
        [
            (
                "欺诈均值",
                f"{us['fraud_mean']:.2f}",
                f"正常均值 {us['normal_mean']:.2f}",
                {"delta_color": "red"},
            ),
            (
                "正常均值",
                f"{us['normal_mean']:.2f}",
                f"欺诈均值 {us['fraud_mean']:.2f}",
                {"delta_color": "green"},
            ),
            (
                "欺诈中位数",
                f"{us['fraud_median']:.2f}",
                f"正常中位数 {us['normal_median']:.2f}",
                {"delta_color": "orange"},
            ),
            (
                "正常中位数",
                f"{us['normal_median']:.2f}",
                f"欺诈中位数 {us['fraud_median']:.2f}",
                {"delta_color": "blue"},
            ),
        ]
    )
    left, right = st.columns([1.3, 0.7])
    with left, st.container(border=True):
        st.markdown("**金额分段 × 相对小时欺诈率**")
        heat = (
            alt.Chart(u)
            .mark_rect(stroke="#FFFFFF", strokeWidth=1)
            .encode(
                x=alt.X(
                    "rel_hour:O",
                    sort=list(range(24)),
                    title="相对小时（时区未知）",
                    axis=alt.Axis(labelAngle=0),
                ),
                y=alt.Y(
                    "amount_band:N",
                    sort=["<25", "25-50", "50-100", "100-200", "200-500", "500-1000", ">=1000"],
                    title="金额分段",
                ),
                color=alt.Color(
                    "fraud_rate:Q",
                    title="欺诈率",
                    scale=alt.Scale(scheme="redyellowblue", reverse=True),
                    legend=alt.Legend(format=".1%"),
                ),
                tooltip=[
                    alt.Tooltip("amount_band:N", title="金额分段"),
                    alt.Tooltip("rel_hour:O", title="相对小时"),
                    alt.Tooltip("n:Q", title="交易笔数", format=","),
                    alt.Tooltip("frauds:Q", title="欺诈笔数", format=","),
                    alt.Tooltip("fraud_rate:Q", title="欺诈率", format=".2%"),
                ],
            )
            .properties(height=285)
        )
        chart(heat, 315)
    with right, st.container(border=True):
        st.markdown("**相对小时欺诈率**")
        hour = u.groupby("rel_hour", as_index=False).agg(n=("n", "sum"), frauds=("frauds", "sum"))
        hour["欺诈率"] = hour.frauds / hour.n
        chart(
            alt.Chart(hour)
            .mark_line(color="#1D4ED8", point=alt.OverlayMarkDef(filled=True, size=32))
            .encode(
                x=alt.X(
                    "rel_hour:Q",
                    title="相对小时（时区未知）",
                    axis=alt.Axis(tickMinStep=1, format="d"),
                ),
                y=alt.Y("欺诈率:Q", title="笔数欺诈率", axis=alt.Axis(format=".2%")),
                tooltip=[
                    alt.Tooltip("rel_hour:Q", title="相对小时", format=".0f"),
                    alt.Tooltip("n:Q", title="交易笔数", format=","),
                    alt.Tooltip("欺诈率:Q", format=".3%"),
                ],
            )
            .properties(height=285),
            315,
        )
    st.caption(
        f"ULB 对照 {us['total_transactions']:,} 笔交易；金额分段×小时输出格均至少 30 笔；>=1000 部分小时格子因交易不足 30 笔而留白。均值易受极端金额影响。"
    )
