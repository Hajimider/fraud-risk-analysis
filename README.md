<div align="center">

# IEEE-CIS 交易风险监控与规则回测

面向支付风控日常巡检的 3σ 控制限、结构与费率拆解及人工复核队列回测

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.58%2B-FF4B4B?logo=streamlit&logoColor=white)](dashboard.py)
[![SQLite](https://img.shields.io/badge/SQL-SQLite-4479A1?logo=sqlite&logoColor=white)](sql/01_kpi_overview.sql)
[![Pytest](https://img.shields.io/badge/Pytest-16%20passed-0A9EDC?logo=pytest&logoColor=white)](tests/test_dashboard.py)
[![Ruff](https://img.shields.io/badge/Ruff-checked-261230?logo=ruff&logoColor=white)](pyproject.toml)

[结果速览](#结果速览) · [快速运行](#快速运行) · [看板页面](#看板页面) · [风控分析流程与防泄漏](#风控分析流程与防泄漏) · [核心发现与数据明细](#核心发现与数据明细) · [目录结构](#目录结构) · [边界与局限](#边界与局限)

</div>

---

支付风控团队每天能人工复核的订单名额有硬上限。只按单一高欺诈率切规则，很容易把大批低客单价订单塞进审核队列，占满人力却挡不住高额损失；如果不在时间上把规则筛选和回测分开，规则在历史样本里看着很准，上线后往往大幅掉点。

这个项目围绕 **590,540** 笔 IEEE-CIS 公开交易流水，串起了从 15 列裁剪加载、SQLite 聚合查询、基线 3σ 异常日监控、11 维卡方拆解、首尾 30 天时间块结构与费率分解，到 **Block 0–3 发现 / Block 4–5 时间外回测** 的分析流程。

![IEEE-CIS 交易风险分析看板总览：每日欺诈率走势、滚动均值与三倍标准误异常日](docs/dashboard_overview.png)

总览页汇总样本交易笔数、笔数欺诈率、近似欺诈金额和 3σ 超限天数；下方折线图并排呈现每日欺诈率、7 日滚动均值、前 30 天加权基线（2.53%）及每日交易量，支持滑动缩放 182 天窗口。

## 结果速览

| 核心监控与策略指标 | 观测结果 | 口径与时间边界 |
| :--- | ---: | :--- |
| 总交易笔数 / 欺诈笔数 | **590,540 / 20,663** | IEEE-CIS 原始主分析集（单列裁剪仅 15 字段） |
| 整体笔数欺诈率 | **3.50%** | 全量 182 个相对日汇总 |
| 近似欺诈金额 / 金额率 | **$3,083,844.86 / 386.74 bp** | 欺诈交易 `TransactionAmt` 求和，作风险敞口近似 |
| 3σ 控制限超限日 | **104 天** | 最初 30 天为基线，按每日样本量计算 3σ 控制限 |
| 80% 近似欺诈金额帕累托 | **前 16 个组合** | `ProductCD × card6 × amount_band` 覆盖全量 **57.65%** 交易笔数 |
| 首尾 30 天欺诈率拆解（Block 0 → 5） | **2.53% → 4.39%（+185.57 bp）** | 结构效应 -14.81 bp + 产品内费率效应 +200.39 bp |
| 回测精确率（2% / 3% / 5% 容量） | **8.89% / 7.55% / 6.13%** | Block 4–5 不参与选规则；同量随机抽检基线为 3.41% |

- 观察期中后期风险中枢整体抬升：以前 30 天加权欺诈率（2.53%）为基线，182 天里有 104 天超出 3σ 控制限（其中 100 天高于上限、96 天落在第 30 天之后），峰值出现在相对第 59 天（6.99%）。
- 风险走高不是渠道结构变差引起的：按 `ProductCD` 分解，高风险产品在期末的占比反而下降（结构效应 -14.81 bp），拉高大盘的是各产品线内部欺诈率普遍上行（费率效应 +200.39 bp）。
- 受限队列稳定高于随机抽检：发现期筛出 35 条候选规则并按边际新增欺诈金额排定唯一顺序；放到 Block 4–5 上，2% 容量复核 3,410 笔命中 303 笔欺诈，金额覆盖 **10.07%**，单规则跨期最大精确率衰减为 **5.99 个百分点**。

> [!NOTE]
> `TransactionDT` 是相对秒数，跨度 182 天且时区未知，相对日和相对小时不能直接当成自然日或当地时间；`TransactionAmt` 求和只是风险敞口近似，不等同财务净赔付。全部拆解和回测都属于历史观察统计，不能直接推出因果关系或线上净收益。

## 快速运行

仓库已附带脱敏聚合 CSV 和 `summary.json`（不含 `TransactionID`），装完依赖就能直接打开看板：

```powershell
python -m pip install -r requirements.txt
python -m streamlit run dashboard.py
```

可选配置 AI 解读时，将 `.env.example` 复制为 `.env` 并填写 `AI_API_KEY`；也可按需设置 `AI_BASE_URL`、`AI_MODEL` 和 `AI_TIMEOUT_SECONDS`，留空时使用离线摘要。

<details>
<summary>展开查看：配置 Kaggle 原始数据重跑分析、Notebook 与测试</summary>

<br>

**1. 准备数据与重跑主流程**

从 [Kaggle IEEE-CIS Fraud Detection](https://www.kaggle.com/c/ieee-fraud-detection) 下载数据集放进 `data/ieee/`（支持 `transactions.parquet` 或 `train_transaction.csv` + `train_identity.csv`）。如需调整目录，可把 `.env.example` 复制为 `.env` 并设置 `IEEE_DATA_DIR`：

```powershell
python run_analysis.py
```

**2. Notebook、静态检查与自动化测试**

```powershell
python -m jupyter nbconvert --to notebook --execute --inplace notebooks/01_ieee_fraud_eda_and_rules.ipynb
python -m ruff check .
python -m pytest -q
```

16 项自动化测试覆盖字段派生边界、SQLite 查询与 Python 统计逐列对齐、首尾拆解加和恒等式、3σ 控制限、规则回测防泄漏、AI 配置降级以及 6 页 Streamlit 看板无异常渲染。

</details>

## 看板页面

除总览页外，看板其余 5 页分别对应维度下钻、损失帕累托、结构与费率瀑布归因、时间外规则回测与 AI 风险解读：

<table>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/dashboard_dimensions.png" alt="维度拆解：11 个业务维度欺诈率与全局损失贡献对照" width="100%" style="height: auto;" />
      <p align="center"><b>维度风险与损失贡献</b><br>在 11 个业务维度间切换排序方式（按风险倍数、损失占比或交易笔数）与离散最小样本阈值（默认 N ≥ 500），左侧看分组欺诈率与全局基线，右侧看欺诈金额贡献，并给出卡方检验 p 值。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/dashboard_pareto.png" alt="损失帕累托：产品 × 卡类型 × 金额段集中度曲线" width="100%" style="height: auto;" />
      <p align="center"><b>欺诈金额组合帕累托</b><br>基于“产品类型 × 卡类型 × 金额段”组合，通过覆盖率滑块定位达到 80% 近似损失的最少组合数（16 个，占 57.65% 交易量），下方附带全体交易与累计损失的集中度对照线。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/dashboard_attribution.png" alt="变化归因：首尾 30 天时间块瀑布图与产品拆解" width="100%" style="height: auto;" />
      <p align="center"><b>首尾时间分块变化归因</b><br>用瀑布图拆开 Block 0（2.53%）到 Block 5（4.39%）累计 +185.57 bp 的来源，把结构变动（-14.81 bp）与产品内费率抬升（+200.39 bp）落到每条产品线上。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/dashboard_backtest.png" alt="规则回测：Block 4-5 时间外容量对比与衰减分布" width="100%" style="height: auto;" />
      <p align="center"><b>规则复核容量与稳定性</b><br>在发现期冻结规则优先级，移到 Block 4–5 切换 2% / 3% / 5% 容量并与随机抽检（3.41%）对照；右侧散点图对比 35 条规则从发现期到回测期的精确率变化。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/dashboard_ai.png" alt="AI 风险解读页面与离线摘要卡片" width="100%" style="height: auto;" />
      <p align="center"><b>AI 风险解读</b><br>基于当前脱敏汇总指标提供预设问答与自定义提问；未配置在线模型时自动回退到本地结构化摘要。</p>
    </td>
  </tr>
</table>

## 风控分析流程与防泄漏

风控分析最容易踩的坑，是用全期数据挑出高危组合，再在同一时段汇报高精确率。代码把时间切分和优先级边界直接钉死：

```text
IEEE-CIS 原始表（590,540 笔，裁剪读取 15 列）
├── 字段归并与派生（fraud_da/transform.py）
│   └── 邮箱域名归组、系统/设备清洗仅使用 Block 0–3 高频词表，防止回测期泄漏
├── SQLite 聚合层（sql/01–07 + fraud_da/db.py）
│   └── 交易明细写入临时 SQLite 库，顺序执行 7 条 SQL 产出总体、趋势、维度与帕累托汇总
├── 时间分块切分（30 天一块，共 Block 0–5）
│   ├── Block 0–3（发现期）──> 筛选 n ≥ 500 且 Lift ≥ 2 的 35 条规则，按边际新增欺诈金额排序
│   └── Block 4–5（回测期）──> 不参与选规则；按 2% / 3% / 5% 容量截断评估精确率与跨期衰减
└── 统计监控与拆解（monitoring.py + breakdown.py）
    └── 前 30 天估算基线 p ──> 每日 3σ 异常日 / 11 维卡方检验 / 帕累托 / 结构-费率拆解
```

### SQL 汇总示例

`sql/01_kpi_overview.sql` 至 `sql/07_month_mix.sql` 使用标准 SQLite CTE 和窗口函数，测试里逐列核对它和 Python 统计的一致性。

按产品线聚合笔数欺诈率与近似损失（摘自 [`sql/03_dimension_breakdown.sql`](sql/03_dimension_breakdown.sql)）：

```sql
WITH product_totals AS (
    SELECT
        ProductCD,
        COUNT(*) AS transactions,
        SUM(isFraud) AS frauds,
        SUM(fraud_amount) AS fraud_amount
    FROM transactions
    GROUP BY ProductCD
)
SELECT
    ProductCD,
    transactions,
    frauds,
    1.0 * frauds / NULLIF(transactions, 0) AS fraud_rate,
    fraud_amount
FROM product_totals
ORDER BY fraud_amount DESC;
```

按“产品 × 卡类型 × 金额段”窗口累计计算损失帕累托占比（摘自 [`sql/06_loss_pareto.sql`](sql/06_loss_pareto.sql)）：

```sql
WITH grouped AS (
    SELECT ProductCD, card6, amount_band, COUNT(*) AS n, SUM(fraud_amount) AS loss
    FROM transactions
    GROUP BY ProductCD, card6, amount_band
),
ranked AS (
    SELECT
        *,
        SUM(loss) OVER (
            ORDER BY loss DESC, ProductCD, card6, amount_band
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS cumulative_loss
    FROM grouped
)
SELECT
    ProductCD, card6, amount_band, n, loss,
    1.0 * cumulative_loss / NULLIF(SUM(loss) OVER (), 0) AS cumulative_loss_share,
    1.0 * SUM(n) OVER (
        ORDER BY loss DESC, ProductCD, card6, amount_band
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) / NULLIF(SUM(n) OVER (), 0) AS cumulative_transaction_share
FROM ranked
ORDER BY loss DESC, ProductCD, card6, amount_band;
```

## 核心发现与数据明细

### 1. 日风险趋势与 3σ 监控

取 Block 0 前 30 天估计基线发生率，按每日样本量计算 3σ 控制限。182 天里有 **104** 天超出控制限，峰值异常日集中在中后期：

| 峰值相对日（时区未知） | 当日交易笔数 | 欺诈笔数 | 欺诈率 |
| ---: | ---: | ---: | ---: |
| 第 59 天 | 2,402 | 168 | 6.99% |
| 第 117 天 | 3,042 | 194 | 6.38% |
| 第 73 天 | 2,304 | 135 | 5.86% |

### 2. 11 个业务维度的高风险分群排行（N ≥ 500）

在全部 11 个单维卡方检验结果里，Lift 靠前且样本充足的代表分群如下：

| 维度 · 分组 | 交易笔数 | 笔数欺诈率 | 相对大盘 Lift | 占总欺诈金额 | 卡方 p 值 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| 地址字段缺失 · 缺失 | 65,706 | 11.78% | 3.37× | 12.34% | <0.0001 |
| 产品类型 · C | 68,519 | 11.69% | 3.34× | 12.69% | <0.0001 |
| 相对小时 · 07时 | 3,704 | 10.61% | 3.03× | 1.28% | <0.0001 |
| 设备类型 · 移动端 | 55,645 | 10.17% | 2.91× | 17.72% | <0.0001 |
| 邮箱是否一致 · 一致 | 102,504 | 9.65% | 2.76× | 26.32% | <0.0001 |

### 3. 首尾 30 天分块结构 / 费率分解明细

对比 Block 0 与 Block 5，大盘笔数欺诈率从 **2.53%** 升到 **4.39%**（净增 **+185.57 bp**，1 bp = 0.01%）。按 `ProductCD` 拆解（结构效应 = Σ(w₁−w₀)r₀，费率效应 = Σw₁(r₁−r₀)）：

| 产品线 (`ProductCD`) | 期初量占比 w₀ | 期末量占比 w₁ | 期初欺诈率 r₀ | 期末欺诈率 r₁ | 结构贡献（bp） | 费率贡献（bp） |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `C` | 12.15% | 8.28% | 8.23% | 18.24% | -31.8 | +82.9 |
| `H` | 15.56% | 3.00% | 1.84% | 7.27% | -23.1 | +16.3 |
| `R` | 14.97% | 4.84% | 0.98% | 7.89% | -10.0 | +33.5 |
| `S` | 2.24% | 2.26% | 2.56% | 13.71% | +0.0 | +25.2 |
| `W` | 55.08% | 81.61% | 1.89% | 2.41% | +50.1 | +42.5 |
| **合计** | **100.00%** | **100.00%** | **2.53%** | **4.39%** | **-14.81** | **+200.39** |

虽然高风险产品 `C` 与 `H` 的期末占比下降、低风险产品 `W` 占比从 55.08% 升到 81.61%，但 5 条产品线自身欺诈率全线上涨（`C` 从 8.23% 翻倍到 18.24%，`S` 从 2.56% 升到 13.71%），主导了这轮风险抬升。

### 4. 时间外规则回测表现与跨期衰减

发现期（Block 0–3）按边际新增欺诈金额排定唯一队列后，直接迁移到 Block 4–5 按不同复核容量截断，并与等量随机抽检对照：

| 复核容量上限 | 实际复核笔数 | 命中欺诈笔数 | 回测精确率 | 欺诈召回率 | 近似金额覆盖率 | 同量随机抽检精确率 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2% | 3,410 | 303 | **8.89%** | 5.20% | 10.07% | 3.41% |
| 3% | 5,115 | 386 | **7.55%** | 6.63% | 12.86% | 3.41% |
| 5% | 7,575 | 464 | **6.13%** | 7.97% | 15.57% | 3.41% |

35 条候选规则里，23 条在回测期精确率持平或上升，12 条出现衰减（最大下降 **5.99 个百分点**），上线后需要按窗口持续重算并替换掉点规则：

| 衰减居前单规则 | 发现期精确率 | 回测期精确率 | 跨期精确率变化 |
| :--- | ---: | ---: | ---: |
| `ProductCD|amount_band = S|100-200` | 7.36% | 1.37% | -5.99 pp |
| `ProductCD|amount_band = H|200-500` | 25.67% | 20.34% | -5.33 pp |
| `rel_hour = 10` | 7.47% | 2.66% | -4.81 pp |
| `p_email_group|ProductCD = yahoo.com|C` | 9.47% | 5.25% | -4.22 pp |
| `os_group = 其他` | 8.87% | 5.61% | -3.25 pp |

更多口径说明见 [`docs/指标口径.md`](docs/指标口径.md)，书面分析见 [`docs/业务分析报告.md`](docs/业务分析报告.md)。

## 目录结构

```text
fraud-risk-analysis/
├── .streamlit/               # 亮色风控看板主题配置
├── fraud_da/
│   ├── config.py             # 15 列白名单与数据路径
│   ├── load.py               # Parquet / CSV 按列裁剪加载
│   ├── transform.py          # 相对时间拆解与 Block 0–3 词表隔离归并
│   ├── db.py                 # SQLite 建表与 SQL 执行器
│   ├── monitoring.py         # 基线 3σ 控制限与 7 日滚动均值
│   ├── breakdown.py          # 11 维卡方检验、损失帕累托与结构-费率拆解
│   ├── rules.py              # Block 0–3 选规则、边际金额排序与 Block 4–5 回测
│   └── stats.py              # 卡方检验、帕累托辅助统计与 3σ 控制限
├── sql/                      # 01–07 多行规范 SQLite 聚合脚本
├── notebooks/                # 探索分析与规则回测 Notebook（含运行输出）
├── outputs/                  # summary.json 与各类聚合 CSV
├── docs/                     # 口径说明、业务分析报告及 6 页看板截图
├── tests/                    # 转换、SQL 对齐、拆解恒等式、防泄漏与看板测试
│   ├── ai_assistant.py      # 受约束的 AI 解读与离线摘要
├── dashboard.py              # 6 页 Streamlit + Altair 交互式风控看板
└── run_analysis.py           # 全链路分析与导出入口
```

## 边界与局限

- `TransactionAmt` 只近似欺诈交易敞口，没有扣除追回款或发卡行分摊；`TransactionDT` 是相对秒数且时区未知，相对小时规律不能直接换算成当地作息时段。
- 规则筛选与回测依赖历史静态标签，现实里拒付回传存在延迟，欺诈手法也会变化，需要在最新时间窗上定期重算。
- 部分原始字段缺失率很高（`id_30` 缺失 86.87%、`DeviceInfo` 缺失 79.91%、`R_emaildomain` 缺失 76.75%），解读相关规则时要把缺失标志本身一并算进去。

## 参考与数据来源

- 主数据集：[IEEE-CIS Fraud Detection (Kaggle)](https://www.kaggle.com/c/ieee-fraud-detection)
- 工具栈：[Pandas](https://pandas.pydata.org/) · [SciPy](https://scipy.org/) · [Streamlit](https://streamlit.io/) · [Altair](https://altair-viz.github.io/)
