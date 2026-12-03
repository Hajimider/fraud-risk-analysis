import json

import altair as alt
import pandas as pd
import streamlit as st

from fraud_da.config import OUTPUTS

st.set_page_config(page_title="交易风险分析", layout="wide")


@st.cache_data
def data(name):
    return pd.read_csv(OUTPUTS / name)


if not OUTPUTS.exists() or not (OUTPUTS / "summary.json").exists():
    st.info("请先运行 python run_analysis.py 生成分析结果。")
    st.stop()
s = json.loads((OUTPUTS / "summary.json").read_text(encoding="utf-8"))
page = st.sidebar.selectbox(
    "分析页面", ["总览", "维度拆解", "损失帕累托", "变化归因", "规则回测", "ULB 对照"]
)
st.title(page)
if page == "总览":
    a, b, c = st.columns(3)
    a.metric("交易笔数", f"{s['total_transactions']:,}")
    b.metric("欺诈率", f"{s['fraud_rate']:.2%}")
    c.metric("近似欺诈金额", f"{s['fraud_amount_approx']:,.2f}")
    d = data("daily_trend.csv")
    st.altair_chart(
        alt.Chart(d)
        .mark_line()
        .encode(x="rel_day:Q", y="rate:Q", tooltip=["rel_day", "n", "rate"]),
        width="stretch",
    )
    st.dataframe(data("anomaly_days.csv"), hide_index=True)
elif page == "维度拆解":
    d = data("dimension_breakdown.csv")
    dim = st.selectbox("维度", sorted(d.dimension.unique()))
    g = d[d.dimension == dim]
    category = g.columns[1]
    st.altair_chart(
        alt.Chart(g)
        .mark_bar()
        .encode(x=alt.X(f"{category}:N"), y="rate:Q", tooltip=list(g.columns)),
        width="stretch",
    )
    st.dataframe(g, hide_index=True)
elif page == "损失帕累托":
    d = data("loss_pareto.csv")
    st.altair_chart(
        alt.Chart(d)
        .mark_line(point=True)
        .encode(
            x=alt.X("cum_transaction_share:Q", title="累计交易占比"),
            y=alt.Y("cum_loss_share:Q", title="累计近似损失占比"),
        ),
        width="stretch",
    )
    st.dataframe(d, hide_index=True)
elif page == "变化归因":
    m = s["mix"]
    d = pd.DataFrame(
        {"效应": ["结构效应", "费率效应"], "变化": [m["structure_effect"], m["rate_effect"]]}
    )
    st.altair_chart(
        alt.Chart(d).mark_bar().encode(x="效应:N", y="变化:Q", color="效应:N"), width="stretch"
    )
    st.dataframe(pd.DataFrame(m["detail"]), hide_index=True)
elif page == "规则回测":
    cap = st.selectbox("复核容量", [0.02, 0.03, 0.05], format_func=lambda x: f"{x:.0%}")
    st.dataframe(
        data("rule_set_backtest.csv").sort_values("precision_test", ascending=False),
        hide_index=True,
    )
    st.dataframe(data("rule_capacity_comparison.csv").query("capacity == @cap"), hide_index=True)
else:
    d = data("ulb_amount_hour.csv")
    st.altair_chart(
        alt.Chart(d)
        .mark_rect()
        .encode(x="rel_hour:O", y="amount_band:O", color="frauds:Q", tooltip=["n", "frauds"]),
        width="stretch",
    )
    st.dataframe(d, hide_index=True)
