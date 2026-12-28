<div align="center">

# IEEE-CIS 交易风险监控与规则回测

用 59 万笔公开交易做日监控、结构拆解和按日复核队列回测

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Live Portal](https://img.shields.io/badge/Live%20Portal-GitHub%20Pages-222222?logo=githubpages&logoColor=white)](https://hajimider.github.io/fraud-risk-analysis/)
[![Hive SQL](https://img.shields.io/badge/Hive%20SQL-9%2F9%20PASS-FDEE21?logo=apachehive&logoColor=111827)](sql/hive/README.md)
[![Apache Iceberg](https://img.shields.io/badge/Apache%20Iceberg-v2%20Lakehouse-38BDF8?logo=apache&logoColor=white)](sql/iceberg/README.md)
[![Power BI](https://img.shields.io/badge/Power%20BI-Dual--Page%20PBIP-F2C811?logo=powerbi&logoColor=111827)](powerbi/README.md)
[![Linux](https://img.shields.io/badge/Linux-Batch%20Schedule-FCC624?logo=linux&logoColor=111827)](scripts/run_daily_rules.sh)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2F%20COPY%20%2B%20TEMP%20TABLE-4169E1?logo=postgresql&logoColor=white)](sql/01_kpi_overview.sql)
[![Pytest](https://img.shields.io/badge/Pytest-45%20passed-0A9EDC?logo=pytest&logoColor=white)](tests/)
[![Ruff](https://img.shields.io/badge/Ruff-checked-261230?logo=ruff&logoColor=white)](pyproject.toml)

[在线静态门户](https://hajimider.github.io/fraud-risk-analysis/) · [结果速览](#结果速览) · [快速运行](#快速运行) · [静态门户与看板视图](#静态门户与看板视图) · [分析流程与防泄漏](#分析流程与防泄漏) · [核心发现与数据明细](#核心发现与数据明细) · [目录结构](#目录结构) · [边界与局限](#边界与局限)

</div>

---

风控审核团队每天能处理的单量有限。单纯按欺诈率挑选规则，队列里会混入大量小额异常，占用人力却难以覆盖高额损失；如果筛选和评估共用同一段时间的数据，纸面效果又往往高于后续真实时段。

本项目使用 590,540 笔 IEEE-CIS 公开交易搭建离线监控、多维拆解与按日容量回测流程。对外展示统一采用零后端 Apache ECharts 静态交互门户（[`portal/index.html`](portal/index.html)，由 [`scripts/build_portal.py`](scripts/build_portal.py) 编译，已发布至 GitHub Pages）与 **Power BI 双页成品看板（[`fraud_risk.pbip`](powerbi/fraud_risk.pbip)）**，两者均直读脱敏 ADS 汇总表，浏览静态结果无需连接数据库。关系型分析与策略导出引擎基于 PostgreSQL，明细经分块 `COPY FROM STDIN` 写入会话级 `TEMP TABLE`（会话结束后自动回收），用于执行 7 条聚合查询与口径核对。数仓与工程侧配套的 **Hive SQL（9/9 Beeline 实跑）**、**Spark 4.3.0 + Apache Iceberg REST Catalog（v2 建表 / Schema 演化 / MoR 更新 / Time Travel 实跑）** 与 **Linux 定时批处理脚本**均为本地 Docker 环境下的离线工程验证，非线上生产数仓运营或实时风控拦截。读取时仅裁剪 15 个原始字段，通过 Schema 和 SHA-256 血缘校验后执行聚合：日监控以前 30 天作基线计算过离散校正 p-控制图；11 个业务维度补齐 Cramér's V、BH-FDR 与 Wilson 95% 区间，并按产品层排查缺失混杂；时序变化只比较 6 个完整 30 天块（Block 0–5），规则回测按日复核名额截断，2 天尾块（Block 6）并入回测末段评估。

![IEEE-CIS 交易风险静态交互门户总览（Apache ECharts）：每日欺诈率走势、过离散校正控制限与核心审计指标](docs/portal_overview.png)

静态门户（[`portal/index.html`](portal/index.html)）首屏展示每日欺诈率控制图（可切换「过离散校正 / 经典二项 3σ / 前 30 日滑动」）、核心审计指标与异常日解读；其余视图覆盖维度拆解与结构分解、金额帕累托与邮箱设备、规则回测与容量决策。下面展示静态门户其余 3 个视图及 Power BI 双页成品截图，完整交互门户可通过顶部 GitHub Pages 徽章或 [在线静态门户](https://hajimider.github.io/fraud-risk-analysis/) 直接访问。

## 结果速览

| 指标 | 观测结果 | 口径与时间边界 |
| :--- | ---: | :--- |
| 总交易笔数 / 欺诈笔数 | **590,540 / 20,663** | IEEE-CIS 训练集，裁剪读取 15 个原始字段 |
| 整体笔数欺诈率 | **3.50%** | 全量 182 个相对日汇总 |
| 近似欺诈金额 / 金额率 | **$3,083,844.86 / 386.74 bp** | 欺诈交易 `TransactionAmt` 求和，作敞口近似 |
| 过离散校正超限日 | **25 天**（σz = 2.51） | 基线期 1 天、后期 24 天；经典 3σ 为 104 天，滚动 σz 滑动基线为 6 天 |
| 80% 近似欺诈金额帕累托 | **前 16 个组合** | `ProductCD × card6 × amount_band` 覆盖 81.28% 损失、**57.65%** 交易 |
| 完整首尾块拆解（Block 0 → 5） | **2.53% → 3.42%（+88.70 bp）** | 对称 Kitagawa：结构 -50.59 bp + 组内费率 +139.29 bp |
| 按日回测精确率（2% / 3% / 5%） | **13.29% / 13.14% / 12.87%** | Block 4–6（62 天）按日截断；随机抽检基线 3.44%–3.45% |

- 经典二项 3σ 没考虑日间过离散，光基线期就误报 8 天，全期 104 天报警。做过离散校正（σz = 2.51）后收敛到 **25 天**（基线期 1 天、后期 24 天），最高点仍在第 59 天（6.99%）。
- 182 天里有 6 个完整 30 天块（Block 0–5，585,047 笔）和 1 个 2 天尾块（Block 6，5,493 笔）。只拿完整块拆首尾，欺诈率净增 +88.70 bp：低风险产品份额变大压降了 -50.59 bp，但各产品内部费率涨了 +139.29 bp。
- 发现期（Block 0–3，120 天）筛出 36 条候选，每次贪心迭代扣除已入选样本后要求边际样本 ≥ 500 且边际 Lift ≥ 2.0，冻结 **11 条**优先级规则并导出 `outputs/review_rule_policy.json`。在含尾块的回测期（Block 4–6，62 天）按天截断后（不限容总命中 `n_hit = 21,457`），2% 容量复核 `3,551` 笔，精确率 **13.29%**、召回率 **7.78%**、金额覆盖 **11.53%**、正常交易打扰 **1.81%**。

> [!NOTE]
> `TransactionDT` 是相对秒数，跨度 182 天，时区未知，相对日和相对小时不能直接对应自然日或当地时间；约 2 个月（62 天）的回测期仅为公开数据上的**离线历史回测**，不代表线上实时风控效果或真实机构盈利。`TransactionAmt` 求和仅作未扣拒付回款与发卡行/通道成本分摊的**毛风险敞口近似**（gross risk-exposure proxy）。2% 按日复核容量下冻结规则精确率为 **13.29%**，这意味着队列中仍有约 86.7% 误报需要人工排查。所有拆解和回测都是历史观察统计，不能单独证明因果或线上净收益。

## 快速运行

在线查看可直接访问 [GitHub Pages 静态交互门户](https://hajimider.github.io/fraud-risk-analysis/)，或下载后用 Power BI Desktop 打开 [`powerbi/fraud_risk.pbip`](powerbi/fraud_risk.pbip)。仓库已附带脱敏聚合 CSV、`summary.json`、`run_metadata.json` 和 `review_rule_policy.json`（均不含 `TransactionID`），安装依赖后即可在本地编译并打开静态交互门户，**浏览静态 `outputs/` 结果无需连接 PostgreSQL**（`requirements.txt` 末尾的 `matplotlib`、`jupyter`、`nbconvert` 仅用于执行 Notebook，已在 `pyproject.toml` 声明为可选依赖 `[project.optional-dependencies].notebook`）：

```powershell
python -m pip install -r requirements.txt

# 编译零后端 Apache ECharts 静态交互门户（完成后在浏览器打开 portal/index.html）
python scripts/build_portal.py
Start-Process portal/index.html
```

如需本地重跑分析流程（含 `--demo` 与 `pytest`），请先准备 PostgreSQL 实例，复制 `.env.example` 为 `.env` 并配置 `DATABASE_URL`（示例：`DATABASE_URL=postgresql://postgres:your_password@127.0.0.1:5432/fraud_risk`）。没有 Kaggle 原始数据时，可使用 `--demo` 参数生成可复现的合成交易流并执行完整分析链路（默认输出至 `outputs_demo/`，不覆盖真实结果）：

```powershell
python run_analysis.py --demo
```

如需使用在线 AI 解读，可复制 `.env.example` 为 `.env` 并填写 `AI_API_KEY`（可选 `AI_BASE_URL`、`AI_MODEL`、`AI_TIMEOUT_SECONDS`，兼容 `OPENAI_*`）；留空时默认返回本地离线摘要。

<details>
<summary>展开查看：使用真实 IEEE-CIS 数据重跑、Notebook 与测试</summary>

<br>

**1. 准备数据与重跑主流程**

从 [Kaggle IEEE-CIS Fraud Detection](https://www.kaggle.com/c/ieee-fraud-detection) 下载数据集放进 `data/ieee/`（支持 `train_transaction.csv` + `train_identity.csv` 或预合并 `transactions.parquet`）。路径与数据库连接可通过 `--data-dir` 或 `.env` 中的 `IEEE_DATA_DIR`、`DATABASE_URL` 指定（`DATABASE_URL` 也可直接通过环境变量传入，如 `DATABASE_URL=postgresql://postgres:your_password@127.0.0.1:5432/fraud_risk`）：

```powershell
python run_analysis.py
```

运行日志会输出 Schema 校验、身份表匹配率与耗时，结果血缘（输入文件 SHA-256、字节数、参数、DQ 检查与各阶段耗时）写入 `outputs/run_metadata.json`。本次全量运行耗时约 60.85 秒。

**2. Notebook、静态检查与自动化测试**

```powershell
python -m jupyter nbconvert --to notebook --execute --inplace notebooks/01_ieee_fraud_eda_and_rules.ipynb
python -m ruff check .
python -m pytest -q
```

45 项 Pytest 测试（含 `tests/test_hive_powerbi_ops.py` 5 项校验，CI 通过 `postgres:16-alpine` service 容器运行）覆盖字段派生、Schema 校验与 `--demo` 合成流、PostgreSQL 与 Python 逐列对齐（含帕累托 `NULLS LAST` 与累计交易占比对齐）、`DATABASE_URL` 配置校验、`COPY FROM STDIN` 空值/引号/数值类型边界、过离散 `p_prime_sigma`、Wilson 95% 区间、BH-FDR 校正、维度关联与产品分层、Kitagawa 拆解恒等式与零完整块退化保护、无当日自泄漏的滚动基线与滚动 `rolling_sigma_z`、规则边际去重冻结（含边际 Lift ≥ 2.0）/ 按日 `ceil(n × cap)` 截断 / 导出 PostgreSQL 策略逐笔对齐、回测期标签防泄漏、总览页“常规交易日 / 超限异常点”双图层规范、规则双维中文下拉框、帕累托边界防假交点、AI 脱敏聚合报告（含空回测容错与中文禁词）、离线降级及 Qwen 兼容参数、6 页看板回归渲染，以及 Hive SQL / Power BI / Linux 批处理脚本一致性校验。

</details>

## 静态门户与看板视图

零后端 Apache ECharts 静态交互门户（[`portal/index.html`](portal/index.html)）采用浅色审计风格，除首屏交易监控总览外，其余 3 个视图如下，对外展示与 Power BI 双页成品看板（[`powerbi/fraud_risk.pbip`](powerbi/fraud_risk.pbip)）保持一致口径。仓库内另保留受约束的 AI 风险解读模块（`fraud_da/ai_assistant.py`），未配置密钥时自动降级为本地离线摘要。

<table width="100%">
  <tr>
    <td width="100%" valign="top">
      <img src="docs/portal_dimensions.png" alt="静态门户视图 02：维度拆解与结构分解（Apache ECharts）" width="100%" style="height: auto;" />
      <p align="center"><b>02 维度拆解与结构分解</b><br>展示 11 个业务维度的 Cramér's V 关联强度排行（BH-FDR 显著性标注），点击柱体可联动切换右侧分组欺诈率与 95% Wilson 置信区间（或样本量与损失占比）；下方衔接 Block 0–5 对称 Kitagawa 分解及 30 日块产品结构占比与总体欺诈率走势（可开关是否含 2 天尾块 Block 6）。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/portal_pareto.png" alt="静态门户视图 03：金额帕累托与邮箱设备（Apache ECharts）" width="100%" style="height: auto;" />
      <p align="center"><b>03 金额帕累托与邮箱设备</b><br>按 <code>ProductCD × card6 × amount_band</code> 绘制 Top 20 组合的近似欺诈损失帕累托图与 80% 覆盖线，标出前 16 个核心组合（覆盖 81.28% 损失、57.65% 交易）；右侧汇总损失集中度指标与 Top 5 核心组合，下方附交易金额区间欺诈率/损失双轴图及付款邮箱组 × 设备类型交叉风险热力图。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/portal_rules.png" alt="静态门户视图 04：规则回测与容量决策（Apache ECharts）" width="100%" style="height: auto;" />
      <p align="center"><b>04 规则回测与容量决策</b><br>对比留出期（Block 4–6，62 天）在 2% / 3% / 5% 按日复核容量下的精确率、召回率、金额覆盖率、正常交易打扰率与随机基线；右侧列示留出期参考指标与 <code>review_rule_policy.json</code> 冻结参数，下方提供命中欺诈笔数/覆盖近似欺诈金额对照图与容量档位决策矩阵。</p>
    </td>
  </tr>
</table>

## 分析流程与防泄漏

```text
IEEE-CIS 原始表（590,540 笔，裁剪读取 15 列；或 --demo 合成流）
├── 加载与校验（fraud_da/load.py）
│   └── 交易/身份表按 TransactionID 一对一左连接（匹配 144,233 笔，24.42%，孤立行 0）；Schema 校验 + SHA-256 血缘
├── 字段归并与派生（fraud_da/transform.py）
│   └── 付款/收款邮箱 Top 10 词表仅在 Block 0–3 拟合，防止回测期信息泄漏
├── PostgreSQL 聚合层（sql/01–07 + fraud_da/db.py）
│   └── 明细经分块 COPY FROM STDIN 写入会话级 TEMP TABLE，执行 7 条聚合 SQL，与 Python 统计逐列校验对齐
├── 时间块切分（30 天一块：Block 0–5 完整块 + Block 6 尾块 2 天）
│   ├── 归因拆解 ──> 仅用完整块 Block 0–5 做对称 Kitagawa 拆解与连续轨迹，尾块单独披露
│   ├── Block 0–3（发现期，120 天）──> 筛选 n ≥ 500 且 Lift ≥ 2 的 36 条规则，向量化贪心冻结 11 条队列（边际 n ≥ 500 且边际 Lift ≥ 2.0）
│   └── Block 4–6（回测期，62 天）──> 按日 ceil(n × 容量) 排队截断，评估精确率、打扰率与规则衰减
└── 监控与统计检验（monitoring.py + breakdown.py + stats.py）
    └── 过离散 p'/经典 3σ/滑动基线、11 维 Cramér's V + BH-FDR + Wilson 95% CI、W/非 W 产品分层
```

### SQL 汇总示例

`sql/01_kpi_overview.sql` 至 `sql/07_month_mix.sql` 使用标准 PostgreSQL CTE 和窗口函数（显式 `DESC NULLS LAST`、`COLLATE "C"` 与 `NUMERIC` 精确聚合），测试中逐列核对与 Python 计算结果的一致性。真实 590,540 笔数据重跑后，14 份 CSV 与 `summary.json` 全部实现数值零漂移；导出的 PostgreSQL 复核策略（`outputs/review_rule_policy.json`，显式 `DESC NULLS LAST` 与 `%(capacity_percent)s` 参数化）在 2%（3,551 笔）、3%（5,311 笔）、5%（8,827 笔）容量下实跑，与 Python 回测的逐笔 `TransactionID`、顺序、优先级与队列位置 100% 一致。

按产品线聚合笔数欺诈率与近似损失（摘自 [`sql/03_dimension_breakdown.sql`](sql/03_dimension_breakdown.sql)）：

```sql
WITH product_totals AS (
    SELECT
        "ProductCD",
        COUNT(*) AS transactions,
        SUM("isFraud")::BIGINT AS frauds,
        SUM(fraud_amount::NUMERIC)::DOUBLE PRECISION AS fraud_amount
    FROM transactions
    GROUP BY "ProductCD"
)
SELECT
    "ProductCD",
    transactions,
    frauds,
    frauds::DOUBLE PRECISION / NULLIF(transactions, 0) AS fraud_rate,
    fraud_amount
FROM product_totals
ORDER BY fraud_amount DESC NULLS LAST, "ProductCD" COLLATE "C" ASC NULLS LAST;
```

按“产品 × 卡类型 × 金额段”窗口累计计算损失帕累托占比（摘自 [`sql/06_loss_pareto.sql`](sql/06_loss_pareto.sql)）：

```sql
WITH grouped AS (
    SELECT
        "ProductCD",
        card6,
        amount_band,
        COUNT(*) AS n,
        SUM(fraud_amount::NUMERIC)::DOUBLE PRECISION AS loss
    FROM transactions
    GROUP BY "ProductCD", card6, amount_band
),
ranked AS (
    SELECT
        *,
        SUM(loss::NUMERIC) OVER (
            ORDER BY
                loss DESC NULLS LAST,
                "ProductCD" COLLATE "C" ASC NULLS LAST,
                card6 COLLATE "C" ASC NULLS LAST,
                amount_band COLLATE "C" ASC NULLS LAST
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        )::DOUBLE PRECISION AS cumulative_loss
    FROM grouped
)
SELECT
    "ProductCD",
    card6,
    amount_band,
    n,
    loss,
    cumulative_loss::DOUBLE PRECISION / NULLIF(SUM(loss::NUMERIC) OVER ()::DOUBLE PRECISION, 0) AS cumulative_loss_share,
    SUM(n) OVER (
        ORDER BY
            loss DESC NULLS LAST,
            "ProductCD" COLLATE "C" ASC NULLS LAST,
            card6 COLLATE "C" ASC NULLS LAST,
            amount_band COLLATE "C" ASC NULLS LAST
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    )::DOUBLE PRECISION / NULLIF(SUM(n) OVER (), 0) AS cumulative_transaction_share
FROM ranked
ORDER BY
    loss DESC NULLS LAST,
    "ProductCD" COLLATE "C" ASC NULLS LAST,
    card6 COLLATE "C" ASC NULLS LAST,
    amount_band COLLATE "C" ASC NULLS LAST;
```

## 核心发现与数据明细

### 1. 日风险趋势与三种控制限对照

取前 30 天（相对第 1–30 天）交易加权欺诈率 `2.53%` 作基线。由于日间欺诈率波动远大于二项分布假设，按连续日移动极差估出过离散系数 $\sigma_z = 2.51$（精确值 `2.5072`）：

| 控制限口径 | 全期超限日 | 其中偏高 | 基线期报警 | 基线后报警 | 适用说明 |
| :--- | ---: | ---: | ---: | ---: | :--- |
| 过离散校正 p'（主口径） | **25** | 25 | **1** | 24 | 按日间波动放宽控制限，降低误报，聚焦显著抬升 |
| 经典二项 3σ（对照） | 104 | 100 | 8 | 96 | 假设偏严，超半数日期触发告警，难以直接用于日常监控 |
| 前 30 日滑动（对照，后 152 天） | 6 | 4 | 0 | 6 | 严格 `shift(1)` 后按前 30 天移动极差滚动估计 `rolling_sigma_z`（范围 1.68–4.01，下限 1.0） |

过离散校正口径下，欺诈率最高的三个相对日（时区未知）为：

| 相对日 | 当日交易笔数 | 欺诈笔数 | 欺诈率 | 校正上限 |
| ---: | ---: | ---: | ---: | ---: |
| 第 59 天 | 2,402 | 168 | 6.99% | 4.94% |
| 第 117 天 | 3,042 | 194 | 6.38% | 4.67% |
| 第 73 天 | 2,304 | 135 | 5.86% | 4.99% |

### 2. 11 维效应量与结构缺失分层（辛普森悖论检查）

大样本（59 万笔）下卡方 p 值很容易趋近于 0，因此补充全体分组的 Cramér's V 效应量与 BH-FDR 校正（注：`card6` 含稀有卡类型，存在预期频数偏低的稀疏提示，卡方结果仅作参考）：

| 排序 | 业务维度 | 分组数 | Cramér's V | BH-FDR p 值 | 备注 |
| ---: | :--- | ---: | ---: | ---: | :--- |
| 1 | `ProductCD` | 5 | **0.1684** | <0.0001 | 产品线差异最强 |
| 2 | `addr_missing` | 2 | **0.1595** | <0.0001 | 与 `ProductCD=C` 高度重合 |
| 3 | `email_match` | 3 | **0.1536** | <0.0001 | 受非 W 场景双邮箱采集影响 |
| 4 | `DeviceType` | 3 | **0.1439** | <0.0001 | 仅非 W 场景有设备采集 |
| 5 | `card6` | 5 | 0.1005 | <0.0001 | 少数预期频数偏低（稀疏） |
| 6 | `dist_missing` | 2 | 0.0673 | <0.0001 | 非 W 场景 100% 缺失 |
| 7 | `p_email_group` | 12 | 0.0650 | <0.0001 | — |
| 8 | `amount_band` | 7 | 0.0649 | <0.0001 | — |
| 9 | `rel_hour` | 24 | 0.0620 | <0.0001 | 时区未知 |
| 10 | `os_group` | 6 | 0.0433 | 4.91e-237 | — |
| 11 | `card4` | 5 | 0.0250 | 1.45e-78 | — |

单维分组（N ≥ 500）中 Lift 靠前的前 5 组：

| 维度 · 分组 | 交易笔数 | 欺诈率 | Wilson 95% 区间 | Lift | 占总欺诈金额 | φ 效应量 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `addr_missing` · 缺失 | 65,706 | 11.78% | 11.54%–12.03% | 3.37× | 12.34% | 0.1595 |
| `ProductCD` · C | 68,519 | 11.69% | 11.45%–11.93% | 3.34× | 12.69% | 0.1614 |
| `rel_hour` · 07时 | 3,704 | 10.61% | 9.66%–11.64% | 3.03× | 1.28% | 0.0307 |
| `DeviceType` · mobile | 55,645 | 10.17% | 9.92%–10.42% | 2.91× | 17.72% | 0.1170 |
| `email_match` · 一致 | 102,504 | 9.65% | 9.47%–9.83% | 2.76× | 26.32% | 0.1534 |

如果直接按上面表观数值写规则，很容易掉进结构混杂陷阱。把数据拆成 `W` 产品线（439,670 笔，基线欺诈率 `2.04%`）和 `非 W` 产品线（150,870 笔，基线欺诈率 `7.75%`）后可以看到：

- `addr_missing = 1` 的 65,706 笔交易里，**99.11%**（65,119 笔）就是 `ProductCD = C`，而 `C` 产品线内部地址缺失率高达 **95.04%**；在 `W` 层内，`addr_missing = 1` 只有 244 笔，欺诈率 2.05%，和 `W` 基线基本持平（Lift 1.00×）。
- `email_match` 与 4 个身份字段（`DeviceType`、`DeviceInfo`、`id_30`、`id_31`）在 `W` 层 **100% 缺失**，只有非 W 场景采集。因此总体上看 `email_match = 一致` 欺诈率达 9.65%（表观 Lift 2.76×），一旦放回非 W 层内对照基线 7.75%，层内 Lift 降到 **1.25×**；`dist_missing = 1` 也在非 W 层占 100%，在 W 层内 Lift 只有 1.03×。

也就是说，“地址缺失”“双邮箱一致”在全盘上的高风险读数，很大一部分来自不同产品线采集字段的方式不同，不能直接当成独立风险信号。

### 3. 完整 30 天块拆解（Block 0 → Block 5）与连续轨迹

182 天按 30 天切块后，Block 0–5 各含完整 30 天（共 585,047 笔），Block 6 只有 2 天（5,493 笔，欺诈率 4.39%）。之前若把 Block 6 当成期末块会严重放大尾块噪声，因此归因拆解仅在 Block 0–5 上执行对称 Kitagawa 分解：

$$\text{结构效应} = \sum (w_1 - w_0)\frac{r_0 + r_1}{2}, \qquad \text{组内费率效应} = \sum (r_1 - r_0)\frac{w_0 + w_1}{2}$$

| 产品线 (`ProductCD`) | Block 0 占比 | Block 5 占比 | Block 0 欺诈率 | Block 5 欺诈率 | 结构贡献（bp） | 费率贡献（bp） |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `C` | 12.15% | 10.70% | 8.23% | 13.30% | -15.62 | +57.87 |
| `H` | 15.56% | 2.86% | 1.84% | 6.37% | -52.14 | +41.65 |
| `R` | 14.97% | 4.71% | 0.98% | 4.89% | -30.12 | +38.39 |
| `S` | 2.24% | 3.38% | 2.56% | 5.04% | +4.33 | +6.97 |
| `W` | 55.08% | 78.36% | 1.89% | 1.80% | +42.97 | -5.59 |
| **合计** | **100.00%** | **100.00%** | **2.53%** | **3.42%** | **-50.59** | **+139.29** |

（单行结构贡献四舍五入后相加为 -50.58 bp，精确总和为 -50.59 bp；与 +139.29 bp 相加正好等于净变化 +88.70 bp。）

如果只看首尾差值，会漏掉中间的抬升与回落。6 个完整块的相邻拆解轨迹如下：

| 过渡区间 | 欺诈率变化 | 净变化（bp） | 结构效应（bp） | 组内费率效应（bp） |
| :--- | :--- | ---: | ---: | ---: |
| Block 0 → 1 | 2.53% → 4.00% | +146.95 | -127.73 | +274.68 |
| Block 1 → 2 | 4.00% → 4.04% | +3.84 | +6.42 | -2.58 |
| Block 2 → 3 | 4.04% → 3.95% | -8.68 | +1.78 | -10.45 |
| Block 3 → 4 | 3.95% → 3.41% | -54.25 | -22.42 | -31.83 |
| Block 4 → 5 | 3.41% → 3.42% | +0.84 | +13.96 | -13.12 |

主要跃升发生在 Block 0 → 1（+146.95 bp），当时低风险的 `W` 份额从 55.08% 升到 80.63% 压低了结构效应（-127.73 bp），但非 W 四条产品线内部欺诈率同步跳升，推高费率效应到 +274.68 bp。此后 Block 1–3 维持在 3.95%–4.04%，Block 4–5 回落至 3.41%–3.42%。

### 4. 按日容量回测、冻结 11 条队列与跨期衰减

发现期（Block 0–3，120 天，414,542 笔）按 `n ≥ 500` 且 `Lift ≥ 2` 筛出 36 条候选规则；每次贪心迭代先扣除已入选规则，要求**边际新增样本 ≥ 500 且边际 Lift ≥ 2.0**，再按每笔新增复核的边际欺诈金额排序，覆盖达到 10% 目标阈值时停止，最终冻结 **11 条**规则（累计边际新增命中 **60,971 笔**，占发现期 14.71%，新增欺诈金额 **$688,479.78**，占发现期欺诈金额 32.26%）。回测期为 **Block 4–6**（62 天，175,998 笔，6,063 笔欺诈，欺诈金额 $950,009.79），不丢弃 Block 6 尾块；每日按 `ceil(当日笔数 × 容量)` 截取队列（截断前不限容总命中 `n_hit = 21,457`），同优先级按金额降序、`TransactionID` 升序排列：

| 复核容量 | 不限容总命中 `n_hit` | 复核笔数 `n_reviewed` | 命中欺诈 | 回测精确率 | 召回率 | 金额覆盖率 | 正常打扰率 | 随机基线精确率 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2% | 21,457 | 3,551 | 472 | **13.29%** | 7.78% | 11.53% | 1.81% | 3.44% |
| 3% | 21,457 | 5,311 | 698 | **13.14%** | 11.51% | 15.24% | 2.71% | 3.44% |
| 5% | 21,457 | 8,827 | 1,136 | **12.87%** | 18.74% | 19.18% | 4.53% | 3.45% |

加入边际 Lift ≥ 2.0 约束后，此前低效大盘规则（`card6|amount_band = credit|200-500`）不再抢占前排复核名额，高精确率的 `C|100-200` 升至优先级第 3；2% / 3% / 5% 三档精确率稳定在 **12.87%–13.29%**（约为同日等量随机抽检基线的 **3.7–3.9 倍**），且随容量扩大呈平滑小幅递减。

| 优先级 | 规则条件 | 全量精确率 / Lift | 边际增量笔数 | 边际精确率 / Lift | 增量欺诈额 | 2% 复核(精确率) | 5% 复核(精确率) |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | `ProductCD\|amount_band = H\|200-500` | 25.67% / 7.29× | 1,375 | 25.67% / 7.29× | $110,135.00 | 251 (20.32%) | 251 (20.32%) |
| 2 | `ProductCD\|amount_band = R\|200-500` | 7.60% / 2.16× | 8,344 | 7.60% / 2.16× | $166,975.00 | 2,069 (9.57%) | 2,119 (9.34%) |
| 3 | `ProductCD\|amount_band = C\|100-200` | 12.92% / 3.67× | 3,227 | 12.92% / 3.67× | $55,233.11 | 817 (23.50%) | 1,104 (24.82%) |
| 4 | `rel_hour = 9` | 9.56% / 2.71× | 1,540 | 9.09% / 2.58× | $23,044.26 | 283 (7.42%) | 891 (7.86%) |
| 5 | `rel_hour = 8` | 10.01% / 2.84× | 1,928 | 9.39% / 2.67× | $28,704.79 | 86 (9.30%) | 614 (7.00%) |
| 6 | `ProductCD\|amount_band = H\|100-200` | 7.82% / 2.22× | 6,943 | 7.65% / 2.17× | $69,615.00 | 39 (5.13%) | 1,258 (9.54%) |
| 7 | `ProductCD\|amount_band = S\|100-200` | 7.36% / 2.09× | 818 | 7.46% / 2.12× | $7,625.00 | 6 (0.00%) | 504 (5.36%) |
| 8 | `ProductCD\|amount_band = C\|50-100` | 12.34% / 3.50× | 10,493 | 12.07% / 3.43× | $88,259.74 | 0 (—) | 1,926 (17.81%) |
| 9 | `rel_hour = 7` | 9.71% / 2.76× | 2,546 | 8.13% / 2.31× | $17,482.65 | 0 (—) | 108 (8.33%) |
| 10 | `p_email_group = outlook.com` | 8.88% / 2.52× | 3,151 | 8.12% / 2.31× | $20,421.67 | 0 (—) | 47 (2.13%) |
| 11 | `email_match\|DeviceType = 一致\|mobile` | 12.20% / 3.46× | 20,606 | 9.35% / 2.65× | $100,983.56 | 0 (—) | 5 (0.00%) |

（表内全量与边际口径严格区分；规则 7 在 2% 容量下仅命中 6 笔、规则 11 在 5% 容量下仅溢出 5 笔，小样本 0.00% 不代表全量无风险。不设上限时，规则 8 `C|50-100` 回测 3,327 笔精确率 16.77%，规则 11 回测 8,225 笔精确率 10.03%。）

36 条候选规则放到回测期后，24 条精确率持平或上升，12 条下降，衰减最大的 5 条如下：

| 衰减居前单规则 | 发现期精确率 | 回测期精确率 | 精确率变化 |
| :--- | ---: | ---: | ---: |
| `ProductCD\|amount_band = S\|100-200` | 7.36% | 1.83% | -5.53 pp |
| `ProductCD\|amount_band = H\|200-500` | 25.67% | 20.32% | -5.35 pp |
| `rel_hour = 10` | 7.47% | 2.77% | -4.70 pp |
| `p_email_group\|ProductCD = yahoo.com\|C` | 9.47% | 5.20% | -4.27 pp |
| `os_group = 其他` | 8.87% | 5.92% | -2.95 pp |

更多口径定义见 [`docs/指标口径.md`](docs/指标口径.md)，书面分析见 [`docs/业务分析报告.md`](docs/业务分析报告.md)。

## 工程化扩展（离线迁移与交付）

本项目在 Python/PostgreSQL/Apache ECharts 静态门户离线分析框架之上，补充了数仓迁移、Power BI 直连与定时调度脚本（**均为本地 Docker 工程验证与离线迁移脚本，不代表真实生产数仓运营或实时风控拦截**）：

- **双视角项目定位**：同一套脱敏口径同时服务**数分监控归因视角**（Laney 过离散控制图、11 维 Cramér's V、W/非 W 混杂分层、对称 Kitagawa 拆解）与**风控规则回测视角**（发现期冻结 11 条优先级队列、Block 4–6 按日 2%/3%/5% 容量截断、跨期精确率衰减）。
- **Hive SQL 迁移与规则打标（[`sql/hive/`](sql/hive/README.md)）**：包含 ODS/DWD/ADS 分区表 DDL（`PARTITIONED BY (dt STRING) STORED AS ORC`）、7 份窗口聚合迁移脚本（分区裁剪、30 日滚动基线、Kitagawa 拆解与防倾斜参数），以及严格对齐 `outputs/review_rule_policy.json` 11 条冻结规则的 [`08_review_rule_scoring.hql`](sql/hive/08_review_rule_scoring.hql)（逐笔打标 + `${daily_cap_rate}` 按日 `ROW_NUMBER()` 截断队列）。全部 9 份 `.hql` 已在本地 Docker `hive-metastore`（`apache/hive:4.0.0`）+ `spark-thrift`（`apache/spark:3.5.6`）共享 `hive-warehouse` 卷环境下通过 Beeline 实跑验证（**9/9 PASS**），仍属离线回测与本地集群验证，非线上实时拦截。
- **Apache Iceberg v2 本地 Docker 演示（[`sql/iceberg/`](sql/iceberg/README.md)）**：在本地 Docker `spark-thrift`（`apache/spark:4.3.0`）+ `iceberg-rest`（`http://iceberg-rest:8181`）双 Catalog 环境下运行 [`01_lakehouse_demo.sql`](sql/iceberg/01_lakehouse_demo.sql)，基于 `outputs/anomaly_days.csv` 维护 `iceberg.fraud_lakehouse.daily_anomaly_monitor`，完成 **3 个快照**演进：
  - Snapshot 1（`1135466640076677812`，`append`）：写入发现期 Block 0–3 共 **21** 行（8 列），交易 `66,115` 笔、欺诈 `3,477` 笔、敞口 `$485,288.968`。
  - Snapshot 2（`3558702532381852460`，`overwrite`）：`ADD COLUMNS` 新增 `risk_tier` / `review_action`（10 列）+ MoR `UPDATE` 分层（42 records − 21 pos deletes = **21** 有效行）。
  - Snapshot 3（`2113892213081520146`，`overwrite`）：MoR `MERGE INTO` 写入测试期 4 日并提级 `rel_day=120`（`P2_WATCH` → `P0_CRITICAL`，47 records − 22 pos deletes = **25** 有效行），累计交易 `77,048` 笔、欺诈 `4,030` 笔、敞口 `$566,544.605`；通过 `FOR VERSION AS OF` 完成 Time Travel 快照回溯验证。
- **Power BI 双页成品看板（[`powerbi/`](powerbi/README.md)）**：直读 `outputs/*.csv` 脱敏汇总表，提供 [`fraud_risk.pbip`](powerbi/fraud_risk.pbip) 工程、参数化 [`power_query_m.pq`](powerbi/power_query_m.pq) 与 10 个核心 [`measures.dax`](powerbi/measures.dax) 度量值。
- **Linux 定时批处理（[`scripts/`](scripts/run_daily_rules.sh)）**：提供 LF 换行、严格模式（`set -euo pipefail`）的 [`run_daily_rules.sh`](scripts/run_daily_rules.sh)（参数化 `--data-dir`/`--output-dir`/`--log-dir`、产物完整性校验与结构化日志）及 [`crontab.example`](scripts/crontab.example) 定时调度示例。

<table>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/powerbi_dashboard_p1.png" alt="Power BI 页 1：交易风险监控与对称 Kitagawa 异动归因（1920×1101）" width="100%" style="height: auto;" />
      <p align="center"><b>Power BI 页 1：交易风险监控与对称 Kitagawa 异动归因</b>（1920×1101）<br>核心 KPI：<code>591 千</code> 交易笔数 · <code>3.50%</code> 笔数欺诈率 · <code>$3.08 百万</code> 欺诈金额近似 · <code>25</code> 超限日；Block 0→5 归因拆解：结构效应 <code>-50.59 bp</code> / 组内费率效应 <code>+139.29 bp</code>。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/powerbi_dashboard_p2.png" alt="Power BI 页 2：冻结 11 条规则回测与容量权衡（1920×1101）" width="100%" style="height: auto;" />
      <p align="center"><b>Power BI 页 2：冻结 11 条规则回测与容量权衡</b>（1920×1101）<br>默认 2% 复核档位：精确率 <code>13.29%</code> · 召回率 <code>7.78%</code> · 捕获欺诈金额 <code>$109.57 千</code> · Lift <code>3.86×</code>（相对随机抽检基线）。</p>
    </td>
  </tr>
</table>

> [!NOTE]
> 上述 Power BI 看板中的“捕获欺诈金额”指标均取自 `TransactionAmt` 毛风险敞口近似口径（未扣拒付追回与成本分摊），回测精确率（2% 容量下 `13.29%`）与 Lift 为公开历史数据离线回测结果，非真实机构盈利。

## 目录结构

```text
fraud-risk-analysis/
├── .github/workflows/ci.yml  # GitHub Actions 自动化检查（postgres:16-alpine + Ruff + Pytest + --demo）
├── .streamlit/               # 本地兼容主题配置（供回归测试）
├── fraud_da/
│   ├── config.py             # 15 列白名单与数据路径
│   ├── load.py               # Parquet / CSV 按列裁剪、Schema 校验与 SHA-256 血缘
│   ├── demo.py               # 可复现合成交易流生成器（--demo）
│   ├── transform.py          # 相对时间拆解与 Block 0–3 邮箱词表隔离归并
│   ├── db.py                 # PostgreSQL 连接、TEMP TABLE 与分块 COPY FROM STDIN 执行器
│   ├── monitoring.py         # 基线 p'/过离散校正、经典 3σ 与前 30 日滑动控制限
│   ├── breakdown.py          # 11 维 Cramér's V、W/非 W 分层检查、帕累托与对称 Kitagawa 拆解
│   ├── rules.py              # 向量化规则匹配、发现期冻结队列、按日容量回测与策略导出
│   ├── stats.py              # 控制限、Wilson 95% 区间与 BH-FDR 校正
│   ├── dashboard_utils.py    # 看板点位图层、脱敏 AI 报告构造、筛选阈值、帕累托展示与规则排序辅助
│   └── ai_assistant.py       # 受约束的 AI 解读与离线摘要
├── sql/                      # 01–07 PostgreSQL 聚合查询脚本
│   ├── hive/                 # Hive 分区 DDL、01–07 迁移脚本与 08 冻结规则打标队列
│   └── iceberg/              # Spark 4.3.0 + Iceberg v2 本地 Docker 演示脚本与说明
├── portal/                   # GitHub Pages 静态交互门户（Apache ECharts）
├── powerbi/                  # Power BI 双页 PBIP 工程 (fraud_risk.pbip)、Power Query M 与 DAX 度量值
├── scripts/                  # 静态门户编译脚本 (build_portal.py)、Linux 批处理脚本 (run_daily_rules.sh) 与 crontab 示例
├── notebooks/                # 探索分析与规则回测 Notebook（含运行输出）
├── outputs/                  # summary.json、run_metadata.json、review_rule_policy.json 及 14 个聚合 CSV
├── docs/                     # 指标口径、业务分析报告及门户 / Power BI 截图
├── tests/                    # 转换、统计检验、SQL/策略对齐、拆解恒等式、监控、防泄漏与看板测试
├── dashboard.py              # 本地测试兼容保留（供回归测试）
├── pyproject.toml            # 项目元信息、可选 notebook 依赖、Ruff 与 Pytest 配置
├── requirements.txt          # 依赖清单（末尾含可选 Notebook 执行依赖）
└── run_analysis.py           # 主分析、logging、--demo 与结果导出入口
```

> `.gitignore` 已忽略 `.env`、`data/`、`outputs_demo/` 与各类缓存目录，运行 `--demo` 不会污染真实 `outputs/` 或工作区状态。

## 边界与局限

- `TransactionAmt` 只是未扣追回款、拒付回收和发卡行/通道成本分摊的毛风险敞口近似；`TransactionDT` 是相对秒数且时区未知，相对小时不能直接对应当地时间。
- IEEE-CIS 回测期仅为约 2 个月（Block 4–6，62 天）的公开历史离线回测，不代表线上实时风控效果或真实机构收益；2% 按日复核容量下精确率为 **13.29%**，人工复核队列中仍存在较高误报比例。
- Beeline/Hive（9/9 PASS）与 Spark + Apache Iceberg v2（3 个快照）均是在**本地 Docker 环境**完成的离线工程验证，非真实生产数仓运营或在线集群调度。
- 身份和地址列缺失严重（`id_30` 86.87%、`DeviceInfo` 79.91%、`R_emaildomain` 76.75%、`id_31` 76.25%、`DeviceType` 76.16%、`dist1` 59.65%），而且基本跟着产品线走。看单维指标得配合 W / 非 W 分层一起看。
- 规则筛选和按日回测靠的是历史静态标签。实际业务里拒付回传会延迟，黑产手法也会换，冻结策略要按固定周期重算，掉点快的得下线。
- `card6` 里有少量稀有卡类型，卡方检验报了稀疏预期频数提示，数字只供参考。

## 参考与数据来源

- 主数据集：[IEEE-CIS Fraud Detection (Kaggle)](https://www.kaggle.com/c/ieee-fraud-detection)
- 工具栈：[Pandas](https://pandas.pydata.org/) · [SciPy](https://scipy.org/) · [Apache ECharts](https://echarts.apache.org/) · [Power BI](https://powerbi.microsoft.com/)
