import json
from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from fraud_da.ai_assistant import analyze, public_status
from fraud_da.config import OUTPUTS
from fraud_da.dashboard_utils import pareto_view, rule_dimensions, threshold_options

st.set_page_config(
    page_title="交易风险分析｜风控指挥台", page_icon=":material/shield:", layout="wide"
)
st.components.v1.html(
        """<script>
        try {
          const root = window.parent.document.documentElement;
          root.lang = 'zh-CN';
          root.translate = false;
          root.setAttribute('translate', 'no');
          root.classList.add('notranslate');
          if (!window.parent.document.querySelector('meta[name="google"][content="notranslate"]')) {
            const meta = window.parent.document.createElement('meta');
            meta.name = 'google';
            meta.content = 'notranslate';
            window.parent.document.head.appendChild(meta);
          }
        } catch (error) {}
        </script>""",
    height=0,
    width=0,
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
        )
    except FileNotFoundError as exc:
        st.error(f"缺少分析结果文件：{exc.filename}。请先运行 `python run_analysis.py`。")
        st.stop()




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


def badges():
    st.markdown(":blue-badge[IEEE-CIS 主分析] :green-badge[回测期严格隔离]")


def header(k, title, summary):
    st.caption(f":material/monitoring:  {k}")
    st.title(title)
    badges()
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
    st.info(f"当前筛选下没有可展示的{name}。")


s, daily, anomalies, dimensions, pareto, candidates, backtests, capacities = data()
pages = ["总览", "维度拆解", "损失帕累托", "变化归因", "规则回测", "AI 风险解读"]
with st.sidebar:
    st.markdown("### :material/shield: IEEE-CIS｜交易风控")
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
    st.caption(
        "金额为 `TransactionAmt` 损失近似；分组结果用于风险筛查，不能单独证明因果或认定事故。"
    )
@st.fragment
def render_overview():
    peak = anomalies.sort_values("rate").iloc[-1] if not anomalies.empty else None
    header(
        "01 / 风险态势",
        "交易风险总览",
        "以前 30 天加权欺诈率（2.53%）为基线，182 天中有 104 天超出 3σ 控制限（100 天高于上限、96 天落在第 30 天之后），观察期中后期风险中枢明显抬升，成因见「变化归因」页。",
    )
    with st.container(horizontal=True, gap="small"):
        metric(
            "样本交易笔数",
            f"{s['total_transactions']:,}",
            "样本内记录",
            delta_color="blue",
            chart_data=daily.n.tail(42),
        )
        metric(
            "笔数欺诈率",
            f"{s['fraud_rate']:.2%}",
            f"欺诈笔数 {s['fraud_transactions']:,}",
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
            "3σ 控制限超限日",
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
        limits = st.toggle("显示 3σ 控制限", True, key="overview_limits")
        rolling = st.toggle("显示 7 日均值", True, key="overview_rolling")
        highlight = st.toggle("仅突出异常日", True, key="overview_highlight")
    v = daily[daily.rel_day.between(*window)].copy()
    v["异常"] = v.rate.lt(v.lower) | v.rate.gt(v.upper)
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
            axis=alt.Axis(format="d"),
            scale=alt.Scale(domain=[lo, hi], nice=False),
        ),
        tooltip=tip,
    )
    legend = alt.Legend(
        orient="top", direction="horizontal", columns=4, title=None, symbolOpacity=1
    )
    colors = alt.Scale(
        domain=["每日欺诈率", "7 日滚动均值", "3σ 控制限", "超限异常点"],
        range=["#2563EB", "#F59E0B", "#6366F1", "#E11D48"],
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
            .encode(y="rolling7:Q", color=alt.Color("图层:N", scale=colors, legend=legend))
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
    baseline = (
        alt.Chart(pd.DataFrame({"rate": [0.0253]}))
        .mark_rule(color="#64748B", strokeDash=[3, 4])
        .encode(y="rate:Q")
    )
    baseline_label = (
        alt.Chart(pd.DataFrame({"rel_day": [lo], "rate": [0.0253], "label": ["前30天基线 2.53%"]}))
        .mark_text(align="left", dx=4, dy=-6, color="#475569")
        .encode(x="rel_day:Q", y="rate:Q", text="label:N")
    )
    top = alt.layer(*layers, points, baseline, baseline_label).properties(
        height=310, title="欺诈率、7 日滚动均值与 3σ 控制限"
    )
    n_days = max(len(v), 1)
    bar_size = max(2.5, min(20.0, 520.0 / n_days))
    corner_radius = 0 if n_days > 45 else 4
    bars = (
        base.mark_bar(
            size=bar_size,
            cornerRadiusTopLeft=corner_radius,
            cornerRadiusTopRight=corner_radius,
        )
        .encode(
            y=alt.Y("n:Q", title="每日交易笔数"),
            color=alt.condition("datum.异常", alt.value("#E11D48"), alt.value("#0EA5E9")),
        )
        .properties(height=105, title="每日交易量")
    )
    day_boundary = (
        alt.Chart(pd.DataFrame({"rel_day": [30]}))
        .mark_rule(color="#64748B", strokeDash=[3, 4])
        .encode(x="rel_day:Q")
    )
    chart(
        alt.vconcat(top, bars + day_boundary, spacing=8).resolve_scale(x="shared"), height="content"
    )
    left, right = st.columns([2.3, 1.0])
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
        shown = shown[
            [
                "相对日",
                "交易笔数",
                "欺诈笔数",
                "欺诈金额近似",
                "欺诈率",
                "7日均值",
                "控制限下界",
                "控制限上界",
            ]
        ]
        for column in ["欺诈率", "7日均值", "控制限下界", "控制限上界"]:
            shown[column] *= 100
        table(
            shown,
            280,
            {
                k: st.column_config.NumberColumn(format="%.2f%%", width="small")
                for k in ["欺诈率", "7日均值", "控制限下界", "控制限上界"]
            }
            | {
                "相对日": st.column_config.NumberColumn(width="small"),
                "交易笔数": st.column_config.NumberColumn(width="small"),
                "欺诈笔数": st.column_config.NumberColumn(width="small"),
                "欺诈金额近似": st.column_config.NumberColumn(format="$%.0f", width="small"),
            },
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
            .mark_bar(size=11, cornerRadiusEnd=2, color="#0EA5E9")
            .encode(
                y=alt.Y("field:N", sort="-x", title=None),
                x=alt.X("缺失率:Q", axis=alt.Axis(format=".0%"), title="原始值缺失占比"),
                tooltip=[
                    alt.Tooltip("field:N", title="原始字段"),
                    alt.Tooltip("缺失率:Q", title="缺失率", format=".2%"),
                ],
            )
            .properties(height=300, width=240),
            280,
        )

@st.fragment
def render_dimensions():
    active_dimension_label = st.session_state.get("dimension_choice", "产品类型")
    active_dimension = next(key for key, value in DIMS.items() if value == active_dimension_label)
    active_groups = dimensions[(dimensions.dimension == active_dimension) & (dimensions.n >= 500)]
    if not active_groups.empty:
        highest_rate = active_groups.loc[active_groups.rate.idxmax()]
        largest_contribution = active_groups.loc[active_groups.loss_share.idxmax()]
        dimension_summary = (
            f"欺诈率最高为 {display_value(active_dimension, highest_rate.segment)} "
            f"（{highest_rate.rate:.2%}，Lift {highest_rate.lift:.2f}×），"
            f"欺诈金额贡献最大为 {display_value(active_dimension, largest_contribution.segment)} "
            f"（占比 {largest_contribution.loss_share:.2%}）。"
        )
    else:
        dimension_summary = "当前维度没有达到最低交易笔数的分组。"
    header(
        "02 / 风险分层",
        "维度风险与损失贡献",
        dimension_summary,
    )
    a, b, c = st.columns([1.0, 0.9, 1.35])
    with a:
        label = st.selectbox("业务维度", list(DIMS.values()), key="dimension_choice")
    dim = next(k for k, val in DIMS.items() if val == label)
    dim_df = dimensions[dimensions.dimension == dim]
    counts, options = threshold_options(dim_df["n"].unique()) if not dim_df.empty else ([], [500])
    dim_min = counts[0] if counts else 0
    dim_max = counts[-1] if counts else 0
    with b:
        if not counts:
            st.caption("当前维度暂无分组")
            minimum = 500
        elif len(counts) == 1:
            st.caption(f"当前维度仅 1 个分组（{counts[0]:,} 笔），无需阈值过滤")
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
    st.caption(
        f"已保留 {len(g)} / {len(dim_df)} 组（本维度分组规模 {dim_min:,}–{dim_max:,} 笔）"
    )
    sort = {"按风险倍数": "lift", "按损失占比": "loss_share", "按笔数": "n"}[
        order or "按风险倍数"
    ]
    if not g.empty:
        g = g.sort_values(sort, ascending=False)
    left, right = st.columns(2)
    with left, st.container(border=True):
        st.markdown("**分组笔数欺诈率**")
        if g.empty:
            no_data("分组")
        else:
            z = g.head(15).copy().reset_index(drop=True)
            z["分组"] = z.segment.map(lambda value: display_value(dim, value))
            base = alt.Chart(z).encode(
                y=alt.Y("分组:N", sort=z["分组"].tolist(), title=None),
                tooltip=[
                    alt.Tooltip("分组:N"),
                    alt.Tooltip("n:Q", title="交易笔数", format=","),
                    alt.Tooltip("rate:Q", title="欺诈率", format=".2%"),
                    alt.Tooltip("lift:Q", title="Lift", format=".2f"),
                ],
            )
            bars = base.mark_bar(size=18, cornerRadiusEnd=4).encode(
                x=alt.X("rate:Q", title="分组欺诈率", axis=alt.Axis(format=".1%")),
                color=alt.condition("datum.lift >= 1", alt.value("#E11D48"), alt.value("#0EA5E9")),
            )
            z["欺诈率标签"] = z.rate.map(lambda value: f"{value:.2%}")
            labels = base.mark_text(align="left", dx=4, fontSize=10).encode(
                x="rate:Q", text="欺诈率标签:N"
            )
            ref = (
                alt.Chart(pd.DataFrame({"rate": [s["fraud_rate"]]}))
                .mark_rule(color="#F59E0B", strokeDash=[5, 4])
                .encode(x="rate:Q")
            )
            chart(
                (bars + labels + ref).properties(height=max(240, len(z) * 36 + 50)),
                max(240, len(z) * 36 + 50),
            )
            st.caption(f"橙虚线为全局欺诈率 {s['fraud_rate']:.2%}；展示最多 15 组。")
    with right, st.container(border=True):
        st.markdown("**欺诈金额贡献 · 全体交易为分母**")
        if g.empty:
            no_data("分组")
        else:
            z = g.nlargest(15, "fraud_amount").copy()
            z["分组"] = z.segment.map(lambda value: display_value(dim, value))
            z["金额占比标签"] = z.loss_share.map(lambda value: f"{value:.2%}")
            bar = (
                alt.Chart(z)
                .mark_bar(size=18, cornerRadiusEnd=4, color="#4F46E5")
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
            )
            labels = (
                alt.Chart(z)
                .mark_text(align="left", dx=4, fontSize=10)
                .encode(y=alt.Y("分组:N", sort="-x"), x="loss_share:Q", text="金额占比标签:N")
            )
            chart(
                (bar + labels).properties(height=max(240, len(z) * 36 + 50)),
                390,
            )
    st.subheader("分组统计明细")
    if not g.empty:
        out = g.assign(
            分析维度=label,
            分组=g.segment.astype(str),
        ).rename(
            columns={
                "n": "交易笔数",
                "frauds": "欺诈笔数",
                "fraud_amount": "欺诈金额近似",
                "rate": "欺诈率",
                "lift": "Lift",
                "loss_share": "损失占比",
                "p_value": "原始 p 值",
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
                "Lift",
                "损失占比",
                "原始 p 值",
            ]
        ]
        out["原始 p 值"] = out["原始 p 值"].map(
            lambda value: "<0.0001" if value < 1e-4 else f"{value:.2e}"
        )
        out["欺诈率"] *= 100
        out["损失占比"] *= 100
        table(
            out,
            380,
            {
                "欺诈金额近似": st.column_config.NumberColumn(format="$%.2f"),
                "欺诈率": st.column_config.NumberColumn(format="%.2f%%"),
                "损失占比": st.column_config.ProgressColumn(
                    min_value=0, max_value=100, format="%.2f%%"
                ),
                "原始 p 值": st.column_config.TextColumn(),
            },
        )
        st.caption("样本量约 59 万，卡方检验极易显著，业务筛选应结合 Lift 与全局欺诈金额占比。")

@st.fragment
def render_pareto():
    header(
        "03 / 损失集中",
        "欺诈金额组合帕累托",
        "欺诈金额累计覆盖率与对应交易占比共同刻画高损失组合的集中程度。",
    )
    st.markdown(":orange-badge[仅聚合统计]")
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
            (
                "观察期组合总数",
                f"{len(pareto):,}",
                "ProductCD × card6 × 金额段",
                {"delta_color": "blue"},
            ),
        ]
    )
    if not pareto.empty:
        p = pareto_view(pareto)
        show = p.head(35)
        rank_ticks = [1, 5, 10, 15, 20, 25, 30, 35]
        rank_axis = alt.Axis(labelAngle=0, values=[t for t in rank_ticks if t <= len(show)])
        bars = (
            alt.Chart(show)
            .mark_bar(
                width={"band": 0.72},
                cornerRadiusTopLeft=3,
                cornerRadiusTopRight=3,
                color="#2563EB",
                opacity=0.78,
            )
            .encode(
                x=alt.X("rank:O", title="损失组合排序", axis=rank_axis),
                y=alt.Y("loss:Q", title="单组合欺诈金额近似", axis=alt.Axis(format="$,.0f")),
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
                color="#0EA5E9", strokeWidth=2, point=alt.OverlayMarkDef(filled=True, size=25)
            )
            .encode(
                x=alt.X("rank:O", title="损失组合排序", axis=rank_axis),
                y=alt.Y(
                    "累计近似损失:Q",
                    title="全局累计金额占比",
                    axis=alt.Axis(format=".0%", orient="right"),
                ),
            )
        )
        rule = (
            alt.Chart(pd.DataFrame({"target": [target]}))
            .mark_rule(color="#F59E0B", strokeDash=[6, 4])
            .encode(y=alt.Y("target:Q", axis=alt.Axis(format=".0%", orient="right")))
        )
        point = (
            alt.Chart(show.iloc[[min(needed - 1, len(show) - 1)]])
            .mark_point(color="#E11D48", filled=True, size=100)
            .encode(
                x=alt.X("rank:O", axis=rank_axis),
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
            f"蓝柱对应左轴金额，浅蓝线对应右轴累计占比，橙虚线为 {target:.0%} 目标，红点为交点；展示前 35 组。"
        )
        l = (
            alt.Chart(p)
            .mark_line(
                color="#4F46E5", strokeWidth=2.5, point=alt.OverlayMarkDef(filled=True, size=20)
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
            .mark_line(color="#F59E0B", strokeDash=[5, 4])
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
        preview = out[
            ["损失序号", "组合", "交易笔数", "欺诈金额近似", "累计损失占比", "累计交易占比"]
        ]
        preview = preview.copy()
        preview["累计损失占比"] *= 100
        preview["累计交易占比"] *= 100
        table(
            preview.head(20),
            350,
            {
                "欺诈金额近似": st.column_config.NumberColumn(format="$%.2f"),
                "累计损失占比": st.column_config.NumberColumn(format="%.2f%%"),
                "累计交易占比": st.column_config.NumberColumn(format="%.2f%%"),
            },
        )
        with st.expander(f"展开查看全部 {len(preview)} 个组合明细", expanded=False):
            full = out[
                ["损失序号", "组合", "交易笔数", "欺诈金额近似", "累计损失占比", "累计交易占比"]
            ].copy()
            full["累计损失占比"] *= 100
            full["累计交易占比"] *= 100
            table(
                full,
                500,
                {
                    "欺诈金额近似": st.column_config.NumberColumn(format="$%.2f"),
                    "累计损失占比": st.column_config.NumberColumn(format="%.2f%%"),
                    "累计交易占比": st.column_config.NumberColumn(format="%.2f%%"),
                },
            )

def render_attribution():
    m = s["mix"]
    a = m["first_rate"] * 10000
    b = m["last_rate"] * 10000
    structure = m["structure_effect"] * 10000
    rate = m["rate_effect"] * 10000
    header(
        "04 / 率变化桥接",
        "首尾时间分块变化归因",
        f"Block 0 至 Block 5 欺诈率变化 {b - a:+.2f} bp（1 bp = 0.01%）；结构效应 {structure:+.2f} bp、组内费率效应 {rate:+.2f} bp。",
    )
    cards(
        [
            ("Block 0 期初欺诈率", f"{m['first_rate']:.2%}", "分块 0", {"delta_color": "blue"}),
            ("Block 5 期末欺诈率", f"{m['last_rate']:.2%}", "分块 5", {"delta_color": "red"}),
            (
                "总变化",
                f"{b - a:+.2f} bp",
                "欺诈率差 × 10,000",
                {
                    "delta_color": "red",
                    "delta_arrow": "up" if b > a else "down" if b < a else "off",
                },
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
        x=alt.X("步骤:N", sort=[t[0] for t in steps], title=None, axis=alt.Axis(labelAngle=0)),
        tooltip=[
            alt.Tooltip("步骤:N"),
            alt.Tooltip("类型:N"),
            alt.Tooltip("start:Q", title="桥接起点 bp", format=".2f"),
            alt.Tooltip("end:Q", title="桥接终点 bp", format=".2f"),
            alt.Tooltip("标签:N"),
        ],
    )
    bar = base.mark_bar(size=32, cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
        y=alt.Y("low:Q", title="欺诈率（bp）", scale=alt.Scale(domain=[0, b + 30])),
        y2="high:Q",
        color=alt.Color(
            "类型:N",
            scale=alt.Scale(
                domain=["基准", "结构", "费率"], range=["#2563EB", "#0EA5E9", "#E11D48"]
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
        bars = (
            alt.Chart(long)
            .mark_bar(size=18, cornerRadiusEnd=4)
            .encode(
                y=alt.Y("product:N", title="产品", sort="-x"),
                x=alt.X("贡献 bp:Q", title="欺诈率变化贡献（bp）"),
                yOffset="效应:N",
                color=alt.Color(
                    "效应:N",
                    scale=alt.Scale(
                        domain=["结构贡献 bp", "费率贡献 bp"], range=["#0EA5E9", "#E11D48"]
                    ),
                    legend=alt.Legend(orient="top", direction="horizontal", columns=2, title=None),
                ),
                tooltip=[
                    alt.Tooltip("product:N"),
                    alt.Tooltip("效应:N"),
                    alt.Tooltip("贡献 bp:Q", format="+.2f"),
                ],
            )
        )
        labels_positive = (
            alt.Chart(long[long["贡献 bp"] >= 0])
            .mark_text(align="left", dx=4, fontSize=10)
            .encode(
                y=alt.Y("product:N", sort="-x"),
                x="贡献 bp:Q",
                yOffset="效应:N",
                text=alt.Text("贡献 bp:Q", format="+.1f"),
            )
        )
        labels_negative = (
            alt.Chart(long[long["贡献 bp"] < 0])
            .mark_text(align="right", dx=-4, fontSize=10)
            .encode(
                y=alt.Y("product:N", sort="-x"),
                x="贡献 bp:Q",
                yOffset="效应:N",
                text=alt.Text("贡献 bp:Q", format="+.1f"),
            )
        )
        zero = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color="#94A3B8").encode(x="x:Q")
        bound = float(long["贡献 bp"].abs().max()) * 1.2
        bars = bars.encode(
            x=alt.X(
                "贡献 bp:Q", title="欺诈率变化贡献（bp）", scale=alt.Scale(domain=[-bound, bound])
            )
        )
        chart((bars + labels_positive + labels_negative + zero).properties(height=255), 295)
    with right, st.container(border=True):
        st.markdown("**各产品线分解明细**")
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
        for column in ["Block 0 占比", "Block 5 占比", "Block 0 率", "Block 5 率"]:
            out[column] *= 100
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
                "Block 0 占比": st.column_config.NumberColumn(format="%.2f%%", width="small"),
                "Block 5 占比": st.column_config.NumberColumn(format="%.2f%%", width="small"),
                "Block 0 率": st.column_config.NumberColumn(format="%.2f%%", width="small"),
                "Block 5 率": st.column_config.NumberColumn(format="%.2f%%", width="small"),
                "结构 bp": st.column_config.NumberColumn(format="%+.1f", width="small"),
                "费率 bp": st.column_config.NumberColumn(format="%+.1f", width="small"),
            },
        )

@st.fragment
def render_backtest():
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
            (
                "入选规则数",
                f"{int(r.rules_selected)}",
                f"容量 {cap}",
                {
                    "delta_color": "blue",
                    "help": "发现期按 5% 名额上限贪心选出并冻结 3 条规则，回测期按该固定优先级截断至对应复核容量。",
                },
            ),
            ("回测复核笔数", f"{int(r.n_reviewed):,}", "Block 4–5", {"delta_color": "violet"}),
            (
                "回测精确率",
                f"{r.precision:.2%}",
                f"随机基线 {ratio:.2f}×",
                {
                    "delta_color": "blue",
                    "delta_arrow": "up" if ratio > 1 else "off",
                    "help": f"同量随机抽检基线精确率 {base_precision:.2%}",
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
    col, _, units = specs[measure]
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
    long["数值标签"] = long["值"].map(
        lambda value: f"{value:.2%}" if units == "比例" else f"{value:,.0f}"
    )
    left, right = st.columns(2)
    with left, st.container(border=True):
        st.markdown("**边际金额优先规则组合与等量随机抽检**")
        bar = (
            alt.Chart(long)
            .mark_bar(size=32, cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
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
                    scale=alt.Scale(domain=["规则组合", "随机抽检"], range=["#2563EB", "#94A3B8"]),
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
            .mark_text(dy=-5, fontSize=10)
            .encode(x=alt.X("复核容量:N"), xOffset="策略:N", y="值:Q", text="数值标签:N")
        )
        chart(
            (bar + labels).properties(height=255),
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
                    scale=alt.Scale(domainMid=0, range=["#E11D48", "#F59E0B", "#0EA5E9"]),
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
        extent = max(float(v.precision_discovery.max()), float(v.precision_test.max()), 0.01) * 1.08
        ref = (
            alt.Chart(pd.DataFrame({"x": [0, extent], "y": [0, extent]}))
            .mark_line(color="#4F46E5", strokeDash=[6, 4])
            .encode(x="x:Q", y="y:Q")
        )
        chart((scatter + ref).properties(height=255), 295)
        stable = int((v.precision_test >= v.precision_discovery).sum())
        largest_drop = float((v.precision_test - v.precision_discovery).min() * 100)
        st.caption(
            f"35 条规则中 {stable} 条持平或上升、{len(v) - stable} 条衰减，最大下降 {largest_drop:.2f} pp；紫虚线表示 y = x。"
        )
    chinese_dims = rule_dimensions(backtests, tuple(DIMS.items()))
    chosen = st.selectbox(
        "按规则维度筛选",
        ["全部维度", *[DIMS.get(item, item) for item in chinese_dims]],
        key="rule_dimension",
    )
    with st.container():
        sortby = st.selectbox(
            "候选排序", ["按回测精确率", "按金额覆盖率", "按发现期→回测期衰减"], key="rule_sort"
        )
    selected_dimension = next(
        (item for item in chinese_dims if DIMS.get(item, item) == chosen), None
    )
    v = (
        backtests
        if selected_dimension is None
        else backtests[backtests.dimension == selected_dimension]
    )
    v = v.copy()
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
            "recall_test": "欺诈召回",
            "amount_coverage": "金额覆盖",
            "normal_interference": "正常打扰",
        }
    )
    out = out.rename(columns={"精确率变化": "率变化"})
    out["规则维度"] = out["规则维度"].map(
        lambda value: " × ".join(DIMS.get(part, part) for part in value.split("|"))
    )
    out["规则条件"] = [
        " × ".join(
            display_value(key, value)
            for key, value in zip(dimension.split("|"), str(value).split("|"), strict=False)
        )
        for dimension, value in zip(v.dimension, v.value, strict=True)
    ]
    for column in [
        "发现期率",
        "回测率",
        "率变化",
        "欺诈召回",
        "金额覆盖",
        "正常打扰",
    ]:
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
            ]
        ],
        365,
        {
            "规则维度": st.column_config.TextColumn(width="medium"),
            "规则条件": st.column_config.TextColumn(width="medium"),
            "发现笔数": st.column_config.NumberColumn(width="small"),
            "回测笔数": st.column_config.NumberColumn(width="small"),
            **{
                k: st.column_config.NumberColumn(format="%.2f%%", width="small")
                for k in [
                    "发现期率",
                    "回测率",
                    "率变化",
                    "欺诈召回",
                    "金额覆盖",
                ]
            },
        },
    )
    st.caption(
        "随机欺诈笔数为等量抽样期望；金额覆盖的随机基线按抽样比例近似。两者并非随机实验结论。"
    )

@st.fragment
def render_ai():
    header("06 / 风险解读", "AI 风险解读", "基于脱敏汇总结果生成精炼说明；未配置服务时使用本地离线摘要。")
    status = public_status()
    st.markdown(
        f":blue-badge[运行模式：{'在线' if status['configured'] else '离线'}] "
        f":violet-badge[模型：{status['model']}] "
        f":gray-badge[服务域名：{status['domain']}] :blue-badge[来源：{status['source']}]"
    )
    report = {"summary": {
        "total_transactions": s["total_transactions"],
        "fraud_rate_pct": round(s["fraud_rate"] * 100, 2),
        "anomaly_days": s["anomaly_days"],
        "baseline_rate_pct": 2.53,
        "pareto_combinations_80pct": s["pareto_combinations_80pct"],
        "pareto_80pct_tx_share_pct": round(s["pareto_80pct_tx_share"] * 100, 2),
        "capacity_2pct_precision_pct": round(float(capacities.loc[(capacities.capacity - 0.02).abs().idxmin(), "precision"]) * 100, 2),
        "largest_rule_drop_pp": round(float((backtests.precision_test - backtests.precision_discovery).min()) * 100, 2),
        "field_missing_rates": {key: round(float(value) * 100, 2) for key, value in s["field_missing_rates"].items()},
        "time_basis": "TransactionDT 为相对秒数，时区与自然日期未知",
        "amount_basis": "欺诈交易 TransactionAmt 加总，仅为损失近似",
    }}
    with st.expander("查看发送给 AI 的脱敏报告摘要"):
        report_rows = [
            {"汇总指标": key, "数值": value}
            for key, value in report["summary"].items()
            if key != "field_missing_rates"
        ]
        report_rows.extend(
            {"汇总指标": f"字段缺失率 · {key}", "数值": value}
            for key, value in report["summary"]["field_missing_rates"].items()
        )
        st.dataframe(pd.DataFrame(report_rows), hide_index=True, width="stretch", height=240)
    prompts = [
        "为什么观察期后半段异常日明显增多？核心诱因是什么？",
        "哪些产品与卡类型组合贡献了 80% 的欺诈金额？",
        "2% 复核容量下的规则回测表现如何？哪些规则跨期衰减最严重？",
        "高缺失率字段和相对时间口径对业务落地有什么限制？",
    ]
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
    question = st.text_input("自定义提问", key="ai_question")
    if st.button("生成 AI 解读", type="primary", key="generate_ai") and question.strip():
        with st.spinner("正在生成精炼风险解读..."):
            answer, mode = analyze(question.strip(), report)
        st.session_state["ai_answer"] = answer
        st.session_state["ai_answer_mode"] = mode
    if st.session_state.get("ai_answer"):
        answer_html = escape(st.session_state["ai_answer"]).replace("\n", "<br>")
        st.markdown(
            """
            <style>
            .ai-answer { font-size: .94rem; line-height: 1.65; }
            .ai-answer h1, .ai-answer h2, .ai-answer h3 { font-size: 1rem; }
            </style>
            """,
            unsafe_allow_html=True,
        )
        with st.container(border=True):
            st.caption(st.session_state.get("ai_answer_mode", "本地离线摘要"))
            st.markdown(f'<div class="ai-answer">{answer_html}</div>', unsafe_allow_html=True)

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
