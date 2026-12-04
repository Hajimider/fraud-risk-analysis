<div align="center">

# IEEE-CIS 交易风险监控与规则回测

面向支付风控日常巡检的 Laney p′ 控制图、结构/费率拆解与受限人工复核队列回测

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.58%2B-FF4B4B?logo=streamlit&logoColor=white)](dashboard.py)
[![SQLite / MySQL](https://img.shields.io/badge/SQL-SQLite%20%7C%20MySQL%208.0%2B-4479A1?logo=mysql&logoColor=white)](sql/01_kpi_overview.sql)
[![Pytest](https://img.shields.io/badge/Pytest-16%20passed-0A9EDC?logo=pytest&logoColor=white)](tests/test_dashboard.py)
[![Ruff](https://img.shields.io/badge/Ruff-checked-261230?logo=ruff&logoColor=white)](pyproject.toml)

[结果速览](#结果速览) · [快速运行](#快速运行) · [看板页面](#看板页面) · [风控分析流程与防泄漏](#风控分析流程与防泄漏) · [核心发现与数据明细](#核心发现与数据明细) · [目录结构](#目录结构) · [边界与局限](#边界与局限)

</div>

---

支付风控团队每天能够人工复核的订单名额有硬上限。如果只按单一高欺诈率切规则，很容易把大批低客单价订单塞进审核队列，占满人力却挡不住高额损失；如果直接套用上线初期的二项 3σ 控制图，只要大盘中枢抬升或日间样本波动稍大，就会出现半数以上交易日同时报警的虚警困局。

这个项目围绕 **590,540** 笔 IEEE-CIS 公开交易流水，构建了从 15 列严格裁剪加载、跨引擎兼容 SQL 聚合、**Laney p′ 过离散控制图**、11 维风险与 Holm 校正拆解、首尾 30 天时间块结构/费率分解到 **Block 0–3 发现 / Block 4–5 独立回测**的完整风控分析工作台，并以 284,807 笔 ULB 匿名信用卡交易作为金额右偏特征的独立对照。

![IEEE-CIS 交易风险分析看板总览：核心 KPI Sparkline、p 控制图超限监控与每日交易量](docs/dashboard_overview.png)

总览页汇总整体交易量、笔数欺诈率（附 Wilson 95% 区间）、近似欺诈敞口与控制图超限天数，下方交互图可在“标准二项 3σ”与“Laney p′ 校准”限之间切换并缩放 182 天窗口。

## 结果速览

| 核心监控与策略指标 | 观测结果 | 口径与时间边界 |
| :--- | ---: | :--- |
| 总交易笔数 / 欺诈笔数 | **590,540 / 20,663** | IEEE-CIS 原始主分析集（单列裁剪仅 15 字段） |
| 整体笔数欺诈率 | **3.50%** | Wilson 95% 置信区间 **3.45%–3.55%** |
| 近似欺诈金额 / 金额率 | **$3,083,844.86 / 386.74 bp** | 欺诈交易 `TransactionAmt` 求和，仅作风险敞口近似 |
| 控制图超限日（标准 3σ vs Laney p′） | **104 天 → 25 天** | 相对 182 天内存在过离散（σz = 2.51） |
| 80% 近似欺诈金额帕累托 | **前 16 个组合** | 交叉维度覆盖全量 **57.65%** 交易笔数 |
| 首尾 30 天欺诈率拆解（Block 0 → 5） | **2.53% → 4.39%（+185.57 bp）** | 结构效应 -14.81 bp + 产品内费率效应 +200.39 bp |
| 回测精确率（2% / 3% / 5% 容量） | **8.89% / 7.55% / 6.13%** | 严禁 Block 4–5 参与选规则；随机抽检基线为 3.41% |

- 从标准二项 3σ 的 104 天收敛到 Laney p′ 的 25 天：由于 Block 0 到 Block 5 大盘欺诈率累计抬升 185.57 bp 且日间存在过离散（σz = 2.51），改用 Laney p′ 限过滤了日常随机振幅，使巡检集中在真正的尖峰异常日（如相对第 59 天的 6.99%）。
- 大盘欺诈率上升并不是渠道结构变坏导致的：按 `ProductCD` 分解，高风险产品占比反而在期末小幅回落（结构效应 -14.81 bp），真正推高风险的是各产品线内部发生率普遍走高（+200.39 bp）。
- 受限队列稳定跑赢随机抽检：发现期筛得 35 条候选规则并按边际新增欺诈金额排定唯一优先级；在独立回测期（Block 4–5），2% 容量下复核 3,410 笔命中 303 笔欺诈，金额覆盖 **10.07%**，单规则跨时间窗最大精确率衰减为 **5.99%**。

> [!NOTE]
> 数据中 `TransactionDT` 为相对秒数，观察跨度 182 天且时区未知，相对日和相对小时不能直接对应日历自然日或当地时间；`TransactionAmt` 求和只是风险敞口近似，不等同财务净赔付。全部拆解与回测结论属于历史观察性统计，不构成因果结论，也不直接等于线上净拦截收益。

## 快速运行

仓库已内置脱敏后的聚合 CSV 与 `summary.json`（每行均保证不少于 30 笔聚合交易，无任何 `TransactionID`），安装依赖后即可直接启动中文风控看板：

```powershell
python -m pip install -r requirements.txt
python -m streamlit run dashboard.py
```

<details>
<summary>展开查看：配置 Kaggle 数据重跑全量流水线、文档渲染与测试验证</summary>

<br>

**1. 准备数据与配置 `.env`**

由于 Kaggle 比赛合规约束，仓库不存放任何原始交易文件（`data/` 与 `.env` 已加入 `.gitignore`）。如需从原始文件复现完整计算：

1. 在 [Kaggle IEEE-CIS Fraud Detection](https://www.kaggle.com/c/ieee-fraud-detection) 接受规则后下载数据集（支持 `transactions.parquet` 或 `train_transaction.csv` + `train_identity.csv`），并在独立对照需要时准备 [Credit Card Fraud Detection (ULB)](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud)。
2. 复制 [`.env.example`](.env.example) 为 `.env`，填入本地路径 `IEEE_DATA_DIR` 与 `ULB_DATA_PATH`。
3. 运行分析入口重生成 `outputs/` 全部 CSV、`summary.json` 及文档：

```powershell
python run_analysis.py
```

**2. 静态检查与自动化测试**

```powershell
python -m ruff check .
python -m pytest -q
```

16 项自动化测试覆盖字段派生边界、SQLite 查询与 Python 统计逐字段对齐、首尾拆解加和恒等式、Laney p′ 与 Wilson 计算、规则回测防泄漏（禁止回测期参与候选筛选与队列排序）、输出最小 30 笔聚合检查、无 `TransactionID` 校验以及全部 6 个 Streamlit 分页 AppTest 渲染。

</details>

## 看板页面

除总览页外，看板其余 5 页分别承担维度下钻、损失帕累托、结构/费率瀑布归因、时间外容量回测与 ULB 独立对照：

<table>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/dashboard_dimensions.png" alt="维度拆解：11 个业务维度自由排序与 Wilson 区间" width="100%" style="height: auto;" />
      <p align="center"><b>维度风险与损失贡献</b><br>支持在 11 个业务维度间切换排序方式（按 Lift、损失占比或交易笔数）与最小样本阈值（默认 N ≥ 500），左侧展示分组欺诈率与 Wilson 95% 区间，右侧对照全体损失占比并输出 Holm 校正 p 值。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/dashboard_pareto.png" alt="损失帕累托：产品 × 卡类型 × 金额段集中度曲线" width="100%" style="height: auto;" />
      <p align="center"><b>欺诈金额组合帕累托</b><br>基于“产品类型 × 卡类型 × 金额段”共计 65 个合规组合，通过交互式覆盖率滑块定位达到 80% 风险敞口的最少组合数（16 个，占 57.65% 交易量），下方附带累计集中度对照线。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/dashboard_attribution.png" alt="变化归因：首尾 30 天时间块瀑布图与产品拆解" width="100%" style="height: auto;" />
      <p align="center"><b>首尾时间分块变化归因</b><br>用瀑布图呈现 Block 0（2.53%）到 Block 5（4.39%）累计 +185.57 bp 的构成，把结构变动贡献（-14.81 bp）与产品内费率恶化（+200.39 bp）落到每一个 <code>ProductCD</code> 上。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/dashboard_backtest.png" alt="规则回测：Block 4-5 时间外容量对比与衰减分布" width="100%" style="height: auto;" />
      <p align="center"><b>规则复核容量与稳定性</b><br>在发现期冻结优先队列，回到 Block 4–5 切换 2% / 3% / 5% 容量并对照随机抽检基线（3.41%）；右侧散点图对比每条候选规则从发现期到回测期的精确率稳定与衰减幅度。</p>
    </td>
  </tr>
</table>

<details>
<summary>展开查看：第 6 页 ULB 匿名数据集独立对照截图</summary>

<br>

![ULB 对照：金额均值高于正常而中位数更低的偏态特征](docs/dashboard_ulb.png)

ULB（284,807 笔交易，492 笔欺诈）主特征已做匿名化处理，只作金额偏态与相对小时形态对照，不进入 IEEE-CIS 主规则筛选或合并计算。

</details>

## 风控分析流程与防泄漏

风控分析最常出现的问题，是先用全期数据挑选高危组合再在同一时间段报告高精确率，导致上线后规则大幅衰减。项目严格冻结了时间切分和优先级排序口径：

```text
IEEE-CIS 原始表（590,540 笔，严格裁剪读取 15 列）
├── 字段归并与派生（fraud_da/transform.py）
│   └── 邮箱域名归组、系统/设备清洗与卡号映射仅使用 Block 0–3 高频词表，防止测试集类别泄漏
├── 时间分块切分（30 天一块，共 Block 0–5）
│   ├── Block 0–3（发现期）──> 筛选 n ≥ 500 且 Lift ≥ 2 的 35 条规则，按边际新增欺诈金额排成唯一优先队列
│   └── Block 4–5（回测期）──> 严禁参与选规则；按 2% / 3% / 5% 容量截断评估真实精确率与单规则衰减
├── 统计监控与拆解（sql/01–07 + monitoring.py + breakdown.py）
│   └── Block 0 前 30 天估算基准 p 与移动极差 σz ──> Laney p′ 限 / 11 维 Holm 校正 / 帕累托 / Mix-Rate 拆解
└── 合规导出门禁（run_analysis.py）──> 校验全部 outputs/*.csv 无 TransactionID，且每行聚合至少 30 笔交易
```

### SQL 跨引擎汇总示例

`sql/01_kpi_overview.sql` 至 `sql/07_month_mix.sql` 仅使用 SQLite 3.25+ 与 MySQL 8.0 通用标准写法，并通过自动化测试逐列对齐。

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

## 核心发现与数据明细

### 1. 日风险趋势与 Laney p′ 过离散监控

取 Block 0 前 30 天估计基线发生率，标准化残差移动极差测得过离散因子 **σz = 2.51**。沿用标准二项 3σ 限会把 182 天里的 **104** 天标为超限（超限日欺诈率 1.10%–6.99%），失去预警意义；引入 Laney p′ 校准后超限日收窄到 **25** 天。峰值异常日集中在相对中后期：

| 峰值相对日（时区未知） | 当日交易笔数 | 欺诈笔数 | 欺诈率 | Wilson 95% 置信区间 |
| ---: | ---: | ---: | ---: | :--- |
| 第 59 天 | 2,402 | 168 | 6.99% | 6.04%–8.08% |
| 第 117 天 | 3,042 | 194 | 6.38% | 5.56%–7.30% |
| 第 73 天 | 2,304 | 135 | 5.86% | 4.97%–6.89% |


### 2. 11 个业务维度的高风险分群排行（N ≥ 500）

在全部 11 个单维拆解结果中，Lift 居前且样本充足的代表高危分群如下：

| 维度 · 分组 | 交易笔数 | 笔数欺诈率（Wilson 95% 区间） | 相对大盘 Lift | 占总欺诈金额 | Holm 校正 p 值 |
| :--- | ---: | :--- | ---: | ---: | ---: |
| `addr_missing=1` | 65,706 | 11.78%（11.54%–12.03%） | 3.37× | 12.34% | 0.00e+00 |
| `ProductCD=C` | 68,519 | 11.69%（11.45%–11.93%） | 3.34× | 12.69% | 0.00e+00 |
| `rel_hour=7` | 3,704 | 10.61%（9.66%–11.64%） | 3.03× | 1.28% | 3.95e-80 |
| `DeviceType=mobile` | 55,645 | 10.17%（9.92%–10.42%） | 2.91× | 17.72% | 0.00e+00 |
| `email_match=一致` | 102,504 | 9.65%（9.47%–9.83%） | 2.76× | 26.32% | 0.00e+00 |


高 Lift 组（如 `addr_missing=1` 与 `ProductCD=C`）有助于快速收紧人工复核优先级，而低费率高体量的分组（如 `ProductCD=W`）则占据全局绝大部分交易底盘，两者回答的是不同的风控切入问题。

### 3. 首尾 30 天分块结构 / 费率分解明细

对比 Block 0 与 Block 5，大盘笔数欺诈率从 **2.53%** 升至 **4.39%**（净增 **+185.57 bp**）。按 `ProductCD` 做 Exact Mix–Rate 恒等分解（结构效应 = Σ(w₁−w₀)r₀，费率效应 = Σw₁(r₁−r₀)）：

| 产品线 (`ProductCD`) | 期初量占比 w₀ | 期末量占比 w₁ | 期初欺诈率 r₀ | 期末欺诈率 r₁ | 结构贡献（bp） | 费率贡献（bp） |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `C` | 12.15% | 8.28% | 8.23% | 18.24% | -31.8 | +82.9 |
| `H` | 15.56% | 3.00% | 1.84% | 7.27% | -23.1 | +16.3 |
| `R` | 14.97% | 4.84% | 0.98% | 7.89% | -10.0 | +33.5 |
| `S` | 2.24% | 2.26% | 2.56% | 13.71% | +0.0 | +25.2 |
| `W` | 55.08% | 81.61% | 1.89% | 2.41% | +50.1 | +42.5 |
| **合计** | **100.00%** | **100.00%** | **2.53%** | **4.39%** | **-14.81** | **+200.39** |

虽然高风险产品 `C` 与 `H` 的期末交易占比有所下降、低风险产品 `W` 占比从 55.08% 升至 81.61%，但所有 5 条产品线自身欺诈率在期末全线上行（其中 `C` 从 8.23% 翻倍至 18.24%，`S` 从 2.56% 升至 13.71%），从而主导了整段风险抬升。

### 4. 时间外规则回测表现与跨期衰减

在发现期（Block 0–3）按边际新增欺诈金额生成唯一嵌套优先级队列后，直接迁移至 Block 4–5 按不同复核容量截断，并与同等复核笔数下的随机抽检对照：

| 复核容量上限 | 实际复核笔数 | 命中欺诈笔数 | 回测精确率（Wilson 95% 区间） | 欺诈召回率 | 近似金额覆盖率 | 同量随机抽检精确率 |
| :--- | ---: | ---: | :--- | ---: | ---: | ---: |
| 2% | 3,410 | 303 | **8.89%**（7.98%–9.89%） | 5.20% | 10.07% | 3.41% |
| 3% | 5,115 | 386 | **7.55%**（6.85%–8.30%） | 6.63% | 12.86% | 3.41% |
| 5% | 7,575 | 464 | **6.13%**（5.61%–6.69%） | 7.97% | 15.57% | 3.41% |


同时追踪发现期 35 条单规则在 Block 4–5 的精确率漂移，可见部分细分规则跨期衰减较明显（最大衰减 **5.99%**），这正是上线必须经历“影子模式 → 灰度 → 精确率腰斩熔断”的原因：

| 衰减居前单规则 | 发现期精确率 | 回测期精确率 | 跨期精确率变化 |
| :--- | ---: | ---: | ---: |
| `ProductCD|amount_band = S|100-200` | 7.36% | 1.37% | -5.99 pp |
| `ProductCD|amount_band = H|200-500` | 25.67% | 20.34% | -5.33 pp |
| `rel_hour = 10` | 7.47% | 2.66% | -4.81 pp |
| `p_email_group|ProductCD = yahoo.com|C` | 9.47% | 5.25% | -4.22 pp |
| `os_group = 其他` | 8.87% | 5.61% | -3.25 pp |


### 5. ULB 独立对照摘要

作为独立参照，284,807 笔 ULB 数据（492 笔欺诈）也表现出“均值被极少数大额盗刷拉高，中位数反而低于正常小额消费”的典型右偏结构：欺诈金额均值 **122.21** 高于正常交易 **88.29**，但欺诈中位数 **9.25** 低于正常中位数 **22.00**。因为 ULB 字段匿名化严重，不参与主策略归因，仅在独立附录展示。

更多指标边界详见 [`docs/指标口径.md`](docs/指标口径.md)，完整书面分析见 [`docs/业务分析报告.md`](docs/业务分析报告.md)，线上发布与熔断流程见 [`docs/规则上线与监控方案.md`](docs/规则上线与监控方案.md)，口头陈述与问答要点见 [`docs/面试讲稿.md`](docs/面试讲稿.md)。

## 目录结构

```text
fraud-risk-analysis/
├── .streamlit/               # 亮色企业风控看板主题配置
├── fraud_da/
│   ├── config.py             # 只读 15 列白名单、数据路径与最小 30 笔聚合阈值
│   ├── load.py               # Parquet / CSV 按列裁剪加载
│   ├── transform.py          # 相对时间拆解与 Block 0–3 词表隔离归并
│   ├── db.py                 # SQLite 建表与 SQL 执行器
│   ├── monitoring.py         # 基准 3σ 与 Laney p′ 过离散控制限计算
│   ├── breakdown.py          # 11 维 Holm 检验、损失帕累托与 Mix-Rate 恒等分解
│   ├── rules.py              # Block 0–3 选规则、贪心边际队列与 Block 4–5 回测
│   ├── ulb_appendix.py       # ULB 独立偏态分布与相对小时聚合
│   ├── report.py             # Jinja2 文档渲染工具
│   └── templates/            # 业务分析报告 Jinja2 模板
├── sql/                      # 01–07 SQLite / MySQL 兼容聚合脚本
├── outputs/                  # summary.json 及全部满足 ≥30 笔约束的聚合 CSV
├── docs/                     # 口径、报告、上线监控方案、面试讲稿及 6 页看板截图
├── tests/                    # 转换、SQL 逐字段对齐、归因恒等式、防泄漏与看板 AppTest
├── dashboard.py              # 6 页 Streamlit + Altair 交互式风控看板
└── run_analysis.py           # 端到端风控分析、合规校验与文档生成入口
```

<details>
<summary>展开查看：sql/ 查询脚本与 outputs/ 聚合产物清单</summary>

<br>

| 文件 | 用途 |
| :--- | :--- |
| [`sql/01_kpi_overview.sql`](sql/01_kpi_overview.sql) – [`07_month_mix.sql`](sql/07_month_mix.sql) | 全局概览、日监控、产品/维度聚合、金额段、邮箱设备组合、帕累托累计、首尾分块矩阵 |
| [`outputs/summary.json`](outputs/summary.json) | 全部看板指标卡片与文档自动渲染基准 |
| `outputs/daily_trend.csv` / `anomaly_days.csv` | 相对 182 天逐日笔数、欺诈率、标准 3σ 限、Laney p′ 限与超限日清单 |
| `outputs/dimension_breakdown.csv` / `loss_pareto.csv` | 11 维分组明细（附 Wilson 区间与 Holm p）及 65 个组合累计帕累托表 |
| `outputs/rule_candidates.csv` / `rule_set_backtest.csv` / `rule_capacity_comparison.csv` | 发现期 35 条候选规则、跨期衰减明细以及 2%/3%/5% 容量回测对比 |
| `outputs/ulb_amount_hour.csv` | ULB 金额段 × 相对小时聚合表（同样过滤不足 30 笔的格子） |

</details>

## 边界与局限

- `TransactionAmt` 仅近似潜在欺诈敞口，未扣除追回款或发卡行分摊；`TransactionDT` 是相对起点秒数且时区未知，相对小时规律不可直接换算为本地作息时段。
- 规则发现与回测只依赖历史静态标签，现实业务中拒付回传通常存在数天至数周延迟，欺诈手法也会对抗迁移，线上投放前必须经过两周影子模式观测。
- 11 维分组、结构/费率拆解和回测结果只反映样本观察统计，不能推导出因果机制；原始字段缺失率较高（如 `id_30` 缺失 86.87%、`DeviceInfo` 缺失 79.91%、`R_emaildomain` 缺失 76.75%），解释高缺失字段时须配合缺失标志本身一并阅读。

## 参考与数据来源

- 主数据集：[IEEE-CIS Fraud Detection (Kaggle)](https://www.kaggle.com/c/ieee-fraud-detection)
- 独立对照：[Credit Card Fraud Detection — ULB (Kaggle)](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud)
- 方法参照：Laney (2002) *Improved Control Charts for Attributes* (`p′` 过离散校准)；Wilson (1927) 二项区间；Holm (1979) 多重比较校正