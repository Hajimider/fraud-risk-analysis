# IEEE-CIS 交易风险监控与规则回测

风控团队每天能人工复核的订单量有硬上限。如果只盯着单一欺诈率切规则，很容易把低客单价的高风险渠道塞进队列，占满人力却挡不住大额损失；而拿上线初期的平稳基线直接套用二项 3σ 控制图，遇到大盘发生率抬升或日间波动稍大，就会出现半数交易日都在报警的失效局面。

这个项目以 590,540 笔 IEEE-CIS 交易为主数据，从指标口径、趋势异常校准（对比标准 3σ 与 Laney p′）、多维风险拆解、首尾分块结构/费率归因到 2%–5% 复核容量下的时间外规则回测，做了一套可独立复现的风控分析工作台，另附 284,807 笔 ULB 匿名信用卡数据对照金额分布偏态。

[核心结论](#核心结论) · [看板与运行](#看板与运行) · [指标口径与分析链路](#指标口径与分析链路) · [SQL 实现亮点](#sql-实现亮点) · [边界与隐私约束](#边界与隐私约束) · [目录结构](#目录结构)

## 核心结论

主样本 590,540 笔交易中共记录 20,663 笔欺诈，笔数欺诈率 3.50%（Wilson 95% 区间 3.45%–3.55%），近似欺诈金额合计 $3,083,844.86（金额欺诈率 386.74 bp）。在“产品 × 卡类型 × 金额段”组合上，前 16 个高损失组合覆盖了约 80% 的近似欺诈金额，对应全量 57.65% 的交易笔数。

观察首尾两个 30 天时间分块，整体欺诈率从 Block 0 的 2.53% 升至 Block 5 的 4.39%，总变化 +185.57 bp。拆解结果显示结构效应为 -14.81 bp（高风险产品占比反而略降），费率效应高达 +200.39 bp，说明风险上升主要来自各产品线内部发生率走高。也正因发生率中枢上移及日间过离散（σz = 2.51），按 Block 0 基准算出的标准 3σ 控制图在 182 天里触发了 104 次超限，校准为 Laney p′ 限后则收敛为 25 个真实异常日。

将 Block 0–3 固定为发现期、Block 4–5 留作时间外回测期（回测期标签严禁参与任何规则筛选和排序），在发现期筛出 35 条候选规则，按边际新增欺诈金额构建嵌套优先队列。回到 Block 4–5 测试，2% 容量下复核 3,410 笔、命中 303 笔欺诈（精确率 8.89%，金额覆盖 10.07%）；3% 容量下复核 5,115 笔、命中 386 笔欺诈（精确率 7.55%，金额覆盖 12.86%）；5% 容量下复核 7,575 笔、命中 464 笔欺诈（精确率 6.13%，金额覆盖 15.57%），均稳定高于同等复核量随机抽检的期望精确率 3.41%。

## 看板与运行

![IEEE-CIS 交易风险分析看板总览](docs/dashboard_overview.png)

看板包含总览监控、维度拆解（11 个业务维度自由排序与 Wilson 区间）、损失帕累托、首尾变化归因瀑布图、规则容量回测以及 ULB 独立对照六页。原始数据受 Kaggle 比赛规则约束不随仓库分发，复现前需在 [Kaggle IEEE-CIS Fraud Detection](https://www.kaggle.com/c/ieee-fraud-detection) 接受规则后下载数据，将 `.env.example` 复制为 `.env` 并配置 `IEEE_DATA_DIR`（支持 `transactions.parquet` 或 `train_transaction.csv` + `train_identity.csv`）与 `ULB_DATA_PATH`。

```powershell
python -m pip install -r requirements.txt
python run_analysis.py
python -m streamlit run dashboard.py
```

## 指标口径与分析链路

各指标定义详见 [指标口径](docs/指标口径.md)，完整结论见 [业务分析报告](docs/业务分析报告.md)，线上灰度与监控纪律见 [规则上线与监控方案](docs/规则上线与监控方案.md)，面试陈述参考 [面试讲稿](docs/面试讲稿.md)。

```mermaid
flowchart LR
    A[IEEE-CIS Parquet / CSV<br/>只读 15 个分析列] --> B[DWD 相对时间与字段归并<br/>类别仅在 Block 0–3 拟合]
    B --> C[SQLite 7 组 SQL 聚合]
    C --> D[Laney p′ 监控 · 多维 Holm 检验<br/>帕累托 · 结构/费率拆解]
    D --> E[Block 0–3 规则发现<br/>Block 4–5 独立回测]
    E --> F[outputs/ 聚合 CSV 与 summary.json<br/>禁止逐笔明细与 TransactionID]
    F --> G[Streamlit 看板与 Jinja2 报告]
```

## SQL 实现亮点

所有查询只用 SQLite 3.25+ 与 MySQL 8.0 共同支持的语法子集，并用 16 项自动化测试逐字段校验 SQL 与 Python 计算一致。

按产品线聚合笔数欺诈率与近似损失（摘自 [`sql/03_dimension_breakdown.sql`](sql/03_dimension_breakdown.sql)）：

```sql
SELECT ProductCD, COUNT(*) transactions, SUM(isFraud) frauds,
       1.0 * SUM(isFraud) / COUNT(*) fraud_rate, SUM(fraud_amount) fraud_amount
FROM transactions GROUP BY ProductCD;
```

按“产品 × 卡类型 × 金额段”窗口累计计算损失帕累托占比（摘自 [`sql/06_loss_pareto.sql`](sql/06_loss_pareto.sql)）：

```sql
WITH g AS (
  SELECT ProductCD, card6, amount_band, COUNT(*) n, SUM(fraud_amount) loss
  FROM transactions GROUP BY ProductCD, card6, amount_band
)
SELECT *, 1.0 * SUM(loss) OVER (ORDER BY loss DESC ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
          / SUM(loss) OVER () cumulative_loss_share
FROM g ORDER BY loss DESC;
```

## 边界与隐私约束

数据中 `TransactionAmt` 求和仅作潜在损失近似，不能等同于实际拒付赔付；`TransactionDT` 为相对秒数，观察跨度 182 天且时区未知，相对小时不能直接对应自然日或当地营业时间。所有趋势、分组与回测结论都是观察性样本结果，受延迟标签和业务结构变化影响，不能推论因果，也不直接等价于规则上线后的实际拦截收益。

合规方面，`data/` 与 `.env` 已加入 `.gitignore`，仓库不存放任何原始交易文件；`outputs/` 中每行至少聚合 30 笔以上交易，自动化测试会强制检查全量输出不含 `TransactionID` 列。

## 目录结构

```text
fraud-risk-analysis/
├── .streamlit/               # 亮色企业风控主题配置
├── fraud_da/                 # 列裁剪加载、转换、SQL 执行、Laney p′ 监控、拆解、回测与报告
├── sql/                      # 01–07 跨引擎兼容聚合查询
├── outputs/                  # summary.json 及仅含 ≥30 笔聚合行的输出 CSV
├── docs/                     # 口径、报告、监控方案、面试讲稿及看板截图
├── tests/                    # 转换、SQL 逐字段对齐、归因恒等式、防泄漏与看板 AppTest
├── dashboard.py              # 6 页 Streamlit + Altair 风控看板
└── run_analysis.py           # 端到端分析与文档渲染入口
```