<div align="center">

# IEEE-CIS 交易风险策略评审、容量敏感性与规则回测

个人专题研究｜公开 IEEE-CIS 交易数据｜约 2 个月离线历史回测与规则策略原型

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Live Portal](https://img.shields.io/badge/Live%20Portal-GitHub%20Pages-222222?logo=githubpages&logoColor=white)](https://hajimider.github.io/fraud-risk-analysis/)
[![Hive SQL](https://img.shields.io/badge/Hive%20SQL-9%2F9%20PASS-FDEE21?logo=apachehive&logoColor=111827)](sql/hive/README.md)
[![Apache Iceberg](https://img.shields.io/badge/Apache%20Iceberg-v2%20Lakehouse-38BDF8?logo=apache&logoColor=white)](sql/iceberg/README.md)
[![Power BI](https://img.shields.io/badge/Power%20BI-Dual--Page%20PBIP-F2C811?logo=powerbi&logoColor=111827)](powerbi/README.md)
[![Linux](https://img.shields.io/badge/Linux-Batch%20Schedule-FCC624?logo=linux&logoColor=111827)](scripts/run_daily_rules.sh)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2F%20COPY%20%2B%20TEMP%20TABLE-4169E1?logo=postgresql&logoColor=white)](sql/01_kpi_overview.sql)
[![Pytest](https://img.shields.io/badge/Pytest-49%20tests-0A9EDC?logo=pytest&logoColor=white)](tests/)
[![Ruff](https://img.shields.io/badge/Ruff-checked-261230?logo=ruff&logoColor=white)](pyproject.toml)

[业务评审备忘录](docs/business_review_memo.md) · [敏感性专项报告](reports/rule_strategy_sensitivity.md) · [在线静态门户](https://hajimider.github.io/fraud-risk-analysis/) · [策略对照与负收益复盘](#多容量策略对照与负收益失败边界) · [审核队列交付物](#下游审核队列与策略评审交付物) · [工程验证与复现](#本地工程验证与快速运行)

</div>

---

> **项目定位（1 行说明）**：个人专题研究｜公开 IEEE-CIS 交易数据｜约 2 个月离线历史回测与规则策略原型（非线上实时风控、敞口金额为损失代理，无机构背书或真实净挽损）。

## 业务痛点与 KPI 口径

支付风控与风险审核团队（Risk Ops）每日可处理的人工复核单量固定，而纯规则策略误报率偏高——盲目扩大复核容量不仅会推高审核人力成本，还会打扰正常客户并引发客诉。**北极星指标**是扣除人工审核成本与好客误拦摩擦成本后的**净风险挽损代理**（公开数据无真实账单，仅以假设情景模拟，非真实机构收益）。**技术代理指标**是在按日容量约束下衡量规则排序质量的精准率（含 Wilson 95% 置信区间）、召回率、风险敞口覆盖率（`TransactionAmt` Proxy，未扣追回与通道成本分摊的毛敞口代理）及好客打扰率。

## 多容量策略对照与负收益失败边界

在末段约 2 个月离线回测期（`block_30d >= 4`，`rel_day` 121–182，62 天，175,998 笔交易、6,063 笔欺诈、总毛敞口代理 `$950,009.79`）上，对比三类规则策略在 `0.5% / 1.0% / 2.0% / 5.0%` 日审核容量下的表现（数据直出 [`outputs/rule_strategy_sensitivity.csv`](outputs/rule_strategy_sensitivity.csv) 与 [`reports/rule_strategy_sensitivity.md`](reports/rule_strategy_sensitivity.md)）：

| 策略 | 规则数 | 日容量 | 复核笔数 | 精准率 (Wilson 95% CI) | 队列内误报率 | 召回率 | 敞口覆盖代理 ($) | 敞口覆盖率 | 好客打扰率 |
| :--- | ---: | ---: | ---: | :--- | ---: | ---: | ---: | ---: | ---: |
| Baseline A：大额简单规则 | 1 | 2.0% | 3,551 | 5.89% `[5.16%, 6.71%]` | **94.11%** | 3.45% | 243,808.00 | 25.66% | 1.97% |
| Strategy B：未去重候选规则 | 36 | 2.0% | 3,551 | 14.14% `[13.03%, 15.32%]` | 85.86% | 8.28% | 110,842.88 | 11.67% | 1.79% |
| Strategy C：边际去重规则栈 | **11** | 0.5% | 912 | 17.00% `[14.70%, 19.57%]` | 83.00% | 2.56% | 51,250.00 | 5.39% | 0.45% |
| Strategy C：边际去重规则栈 | **11** | 1.0% | 1,791 | 12.56% `[11.11%, 14.18%]` | 87.44% | 3.71% | 66,515.27 | 7.00% | 0.92% |
| Strategy C：边际去重规则栈 | **11** | **2.0%** | 3,551 | **13.29% `[12.21%, 14.45%]`** | **86.71%** | **7.78%** | **109,567.19** | **11.53%** | **1.81%** |
| Strategy C：边际去重规则栈 | **11** | 5.0% | 8,827 | 12.87% `[12.19%, 13.58%]` | 87.13% | 18.74% | **182,191.40** | **19.18%** | 4.53% |

- **规则去重收益与维护成本压缩**：在 2% 容量下，Strategy C 精准率较 Baseline A 大额简单规则高出 2.26 倍（`13.29%` vs `5.89%`，误报率 `86.71%` vs `94.11%`），与 36 条未去重规则（`14.14%`）基本持平；扩容至 **5% 容量**时，Strategy C 捕获敞口代理 **`$182,191.40`（19.18%）** 反超 Strategy B 的 **`$165,906.51`（17.46%）**，同时规则维护量减少 **3.3 倍**（36 → 11，精确 3.27 倍）。
- **跨时间窗稳定性波动（P1–P4，15–17 天/窗）**：Strategy C 在 2% 容量下精准率跨期波动区间为 **`10.97%–16.60%`**（P2 低迷、P4 抬升）；5% 容量下 **P3 精准率跌至 `9.57%`**（误报率超 90%），表明静态规则难以在多月维度维持恒定命中率。

### `base_case` 成本敏感性与 2% 容量负收益复盘

采用假设经济代理公式 `净收益代理 = 捕获敞口代理 × 挽回率 - (复核笔数 × 单笔审核成本 + 误报笔数 × 单笔误拦成本)`，评估 Strategy C（11 条边际去重规则栈）的盈亏边界：

| 情景（审核 / 误拦 / 挽回率） | 0.5% 容量 ($) | 1.0% 容量 ($) | **2.0% 容量 ($)** | 5.0% 容量 ($) | 2.0% 盈亏平衡挽回率 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `optimistic_low_friction` ($4 / $5 / 70%) | +28,442.00 | +31,566.69 | +47,098.03 | +53,770.98 | 27.0% |
| `moderate_case` ($6 / $10 / 55%) | +15,145.50 | +10,177.40 | +8,165.95 | **-29,666.73** | 47.5% |
| **`base_case` ($8 / $12 / 50%)** | **+9,245.00** | **+137.63** | **-10,572.41** | **-71,812.30** | **59.6%** |
| `high_friction_conservative` ($12 / $25 / 40%) | **-9,369.00** | **-34,035.89** | **-75,760.12** | **-225,322.44** | 109.1% |
| `stress_low_recovery` ($15 / $40 / 30%) | **-28,585.00** | **-69,550.42** | **-143,554.84** | **-385,387.58** | 161.0% |

> [!WARNING]
> **失败边界与务实策略结论**：在 `base_case`（$8 审核 / $12 误拦 / 50% 挽回率）下，0.5%（`+$9,245.00`）和 1.0%（`+$137.63`）保持正收益，但扩容至 **2.0% 时反亏 `-$10,572.41`（盈亏平衡挽回率需达 `59.6%`）**、5.0% 亏 `-$71,812.30`；在 `high_friction_conservative` 与 `stress_low_recovery` 下**全容量为负**。因此，纯静态规则方案只适合高精准小容量档位（**0.5%–1.0%**）；**2% 以上容量**必须结合强特征或排序模型压降误报率，或改用低摩擦验证动作替代全量人工暂挂。另注：Baseline A 在扁平误拦成本假设下虽因大额交易账面为正（`base_case` 2% 为 `+$53,392.00`），但误报率高达 **94.11%**（打扰 3,342 笔高价值正常客户），实际商业摩擦不可接受。

## 下游审核队列与策略评审交付物

| 交付物 | 说明 | 关键口径 / 状态 |
| :--- | :--- | :--- |
| [`docs/business_review_memo.md`](docs/business_review_memo.md) | 支付风控业务评审备忘录（BRD） | 含北极星/代理 KPI、负收益复盘、闭环反馈字段与**影子监控/灰度回滚设计稿（未真实上线）** |
| [`reports/rule_strategy_sensitivity.md`](reports/rule_strategy_sensitivity.md) | 策略敏感性、稳定性与成本收益专项报告 | 多策略对照、P1–P4 时间窗、5 组情景负收益网格 |
| [`outputs/rule_strategy_sensitivity.csv`](outputs/rule_strategy_sensitivity.csv) | 结构化敏感性结果表（120 行数据） | 覆盖 `strategy_capacity_comparison`、`cost_benefit_sensitivity`、`time_block_stability` |
| [`outputs/risk_ops_review_queue_sample.csv`](outputs/risk_ops_review_queue_sample.csv) | Risk Ops 下游审核队列交付样例 | 80 笔近期队列（`rel_day` 181–182），`P1_CRITICAL=71` / `P2_HIGH=9`，**零 `isFraud` 标签泄漏**，预留 4 个必回传字段：`analyst_verdict`、`confirmed_fraud_flag`、`customer_complaint_flag`、`disposition_notes` |
| [`outputs/review_rule_policy.json`](outputs/review_rule_policy.json) | 冻结 11 条规则策略参数文件 | 供 Python / PostgreSQL / Hive SQL 统一口径打标 |

### 策略与看板可视化预览

对外展示采用零后端 Apache ECharts 静态交互门户（[`portal/index.html`](portal/index.html)，已发布至 [GitHub Pages](https://hajimider.github.io/fraud-risk-analysis/)）与 Power BI 双页成品看板（[`powerbi/fraud_risk.pbip`](powerbi/fraud_risk.pbip)），两者均直读脱敏 ADS 汇总表，浏览静态结果无需连接数据库。

![IEEE-CIS 交易风险静态交互门户总览（Apache ECharts）：每日欺诈率走势、过离散校正控制限与核心审计指标](docs/portal_overview.png)

<table width="100%">
  <tr>
    <td width="100%" valign="top">
      <img src="docs/portal_rules.png" alt="静态门户视图 04：规则回测与容量决策（Apache ECharts）" width="100%" style="height: auto;" />
      <p align="center"><b>门户视图：规则回测与容量决策</b><br>展示留出期（Block 4–6，62 天）在 2% / 3% / 5% 按日复核容量下的精准率、召回率、敞口覆盖率、好客打扰率与随机基线对比。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/portal_dimensions.png" alt="静态门户视图 02：维度拆解与结构分解（Apache ECharts）" width="100%" style="height: auto;" />
      <p align="center"><b>门户视图：维度拆解与结构分解</b><br>展示 11 个业务维度 Cramér's V 关联强度排行（BH-FDR 显著性标注）与 Block 0–5 对称 Kitagawa 分解。</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/portal_pareto.png" alt="静态门户视图 03：金额帕累托与邮箱设备（Apache ECharts）" width="100%" style="height: auto;" />
      <p align="center"><b>门户视图：金额帕累托与邮箱设备</b><br>按 <code>ProductCD × card6 × amount_band</code> 定位覆盖 81.28% 近似敞口的前 16 个核心组合（对应 57.65% 交易）。</p>
    </td>
  </tr>
</table>

---

## 统计方法与规则发现支撑（底层分析明细）

在业务策略复盘背后，全链路统计审计与防泄漏验证基于 590,540 笔 IEEE-CIS 交易（欺诈 20,663 笔，笔数欺诈率 `3.50%`，毛敞口代理 `$3,083,844.86` / `386.74 bp`）构建：

| 核心审计维度 | 观测结果 | 口径与作用 |
| :--- | ---: | :--- |
| 过离散校正 p'-控制图 | **25 天超限**（σz = 2.51） | 基线期 1 天、后期 24 天；经典二项 3σ 误报多达 104 天，滑动基线 6 天 |
| 80% 敞口帕累托集中度 | **前 16 个组合** | `ProductCD × card6 × amount_band` 覆盖 81.28% 近似敞口、57.65% 交易 |
| 完整块结构拆解（Block 0 → 5） | **2.53% → 3.42%（+88.70 bp）** | 对称 Kitagawa：结构效应 `-50.59 bp` + 组内费率效应 `+139.29 bp` |
| W / 非 W 产品分层混杂校验 | `addr_missing=1` 中 **99.11%** 属 `C` 产品 | 防止把跨产品采集差异误当独立风险信号（`W` 层基线 `2.04%` vs 非 W `7.75%`） |
| 防泄漏冻结队列（Block 0–3） | 36 条候选 → **11 条冻结规则** | 邮箱词表仅发现期拟合；边际新增样本 ≥ 500 且边际 Lift ≥ 2.0 |

<details>
<summary>展开查看：监控控制限、11 维效应量、Kitagawa 拆解、冻结 11 条规则与衰减明细</summary>

<br>

### 1. 日风险趋势与三种控制限对照

取前 30 天（相对第 1–30 天）交易加权欺诈率 `2.53%` 作基线，按连续日移动极差估出过离散系数 $\sigma_z = 2.51$（精确值 `2.5072`）：

| 控制限口径 | 全期超限日 | 其中偏高 | 基线期报警 | 基线后报警 | 适用说明 |
| :--- | ---: | ---: | ---: | ---: | :--- |
| 过离散校正 p'（主口径） | **25** | 25 | **1** | 24 | 按日间波动放宽控制限，聚焦显著抬升 |
| 经典二项 3σ（对照） | 104 | 100 | 8 | 96 | 假设偏严，超半数日期报警 |
| 前 30 日滑动（对照，后 152 天） | 6 | 4 | 0 | 6 | 严格 `shift(1)` 后滚动估计 `rolling_sigma_z`（1.68–4.01，下限 1.0） |

过离散校正口径下欺诈率最高的三个相对日（时区未知）：第 59 天（2,402 笔 / 168 笔欺诈 / `6.99%` / 上限 `4.94%`）、第 117 天（3,042 笔 / 194 笔 / `6.38%` / 上限 `4.67%`）、第 73 天（2,304 笔 / 135 笔 / `5.86%` / 上限 `4.99%`）。

### 2. 11 维效应量与 W / 非 W 分层排查

| 排序 | 业务维度 | 分组数 | Cramér's V | BH-FDR p 值 | 备注 |
| ---: | :--- | ---: | ---: | ---: | :--- |
| 1 | `ProductCD` | 5 | **0.1684** | <0.0001 | 产品线差异最强 |
| 2 | `addr_missing` | 2 | **0.1595** | <0.0001 | 99.11% 集中于 `ProductCD=C` |
| 3 | `email_match` | 3 | **0.1536** | <0.0001 | 非 W 场景独有采集；层内 Lift 降至 1.25× |
| 4 | `DeviceType` | 3 | **0.1439** | <0.0001 | 仅非 W 场景采集 |
| 5 | `card6` | 5 | 0.1005 | <0.0001 | 少数预期频数偏低（稀疏提示） |
| 6 | `dist_missing` | 2 | 0.0673 | <0.0001 | W 层内 Lift 仅 1.03× |
| 7–11 | `p_email_group` / `amount_band` / `rel_hour` / `os_group` / `card4` | 5–24 | 0.0250–0.0650 | <0.0001 | `rel_hour` 时区未知 |

### 3. 完整 30 天块拆解（Block 0 → Block 5，585,047 笔）

| 产品线 (`ProductCD`) | Block 0 占比 | Block 5 占比 | Block 0 欺诈率 | Block 5 欺诈率 | 结构贡献（bp） | 费率贡献（bp） |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `C` | 12.15% | 10.70% | 8.23% | 13.30% | -15.62 | +57.87 |
| `H` | 15.56% | 2.86% | 1.84% | 6.37% | -52.14 | +41.65 |
| `R` | 14.97% | 4.71% | 0.98% | 4.89% | -30.12 | +38.39 |
| `S` | 2.24% | 3.38% | 2.56% | 5.04% | +4.33 | +6.97 |
| `W` | 55.08% | 78.36% | 1.89% | 1.80% | +42.97 | -5.59 |
| **合计** | **100.00%** | **100.00%** | **2.53%** | **3.42%** | **-50.59** | **+139.29** |

（单行结构贡献四舍五入后相加为 `-50.58 bp`，精确总和为 `-50.59 bp`；主要跃升发生在 Block 0 → 1，`+146.95 bp`。）

### 4. 冻结 11 条规则队列（发现期 Block 0–3，120 天，414,542 笔）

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

36 条候选规则跨期回测中 24 条精确率持平或上升，12 条下降；衰减前五位：`S|100-200`（`-5.53 pp`）、`H|200-500`（`-5.35 pp`）、`rel_hour=10`（`-4.70 pp`）、`yahoo.com|C`（`-4.27 pp`）、`os_group=其他`（`-2.95 pp`）。

</details>

## 本地工程验证与快速运行

以下数仓与 BI 资产均为**本地环境离线工程验证**（用于支撑策略口径复现与跨引擎对齐，非线上生产数仓运营或实时风控拦截）：

- **PostgreSQL 16 分析与对齐（[`sql/`](sql/01_kpi_overview.sql)）**：明细经分块 `COPY FROM STDIN` 写入会话级 `TEMP TABLE`（会话结束后自动回收），执行 7 条聚合 SQL 与策略导出核对；导出的 `outputs/review_rule_policy.json` 在 2%（3,551 笔）、3%（5,311 笔）、5%（8,827 笔）容量下实跑，与 Python 回测逐笔 `TransactionID`、顺序与优先级 100% 一致。
- **Hive SQL 离线迁移（[`sql/hive/`](sql/hive/README.md)）**：ODS/DWD/ADS 分区表（`PARTITIONED BY (dt STRING) STORED AS ORC`）、7 份窗口聚合脚本及对齐 11 条冻结规则的 [`08_review_rule_scoring.hql`](sql/hive/08_review_rule_scoring.hql)；本地 Docker `hive-metastore` + `spark-thrift` 环境 Beeline 实跑 **9/9 PASS**。
- **Apache Iceberg v2 本地 Lakehouse 演示（[`sql/iceberg/`](sql/iceberg/README.md)）**：本地 Docker `spark-thrift`（Spark 4.3.0）+ `iceberg-rest` 完成 `iceberg.fraud_lakehouse.daily_anomaly_monitor` 3 个快照演进（`append` 21 行 → Schema 演化 + MoR `UPDATE` 21 行 → MoR `MERGE INTO` 25 行）及 `FOR VERSION AS OF` Time Travel 回溯验证。
- **Power BI 双页成品看板（[`powerbi/`](powerbi/README.md)）**：直读 `outputs/*.csv` 脱敏汇总表，含 [`fraud_risk.pbip`](powerbi/fraud_risk.pbip)、参数化 [`power_query_m.pq`](powerbi/power_query_m.pq) 与 10 个 [`measures.dax`](powerbi/measures.dax) 度量值。
- **Linux 定时批处理（[`scripts/`](scripts/run_daily_rules.sh)）**：LF 换行、`set -euo pipefail` 严格模式的 [`run_daily_rules.sh`](scripts/run_daily_rules.sh) 与 [`crontab.example`](scripts/crontab.example)。

<details>
<summary>展开查看：Power BI 双页成品截图、快速运行命令与目录结构</summary>

<br>

<table>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/powerbi_dashboard_p1.png" alt="Power BI 页 1：交易风险监控与对称 Kitagawa 异动归因（1920×1101）" width="100%" style="height: auto;" />
      <p align="center"><b>Power BI 页 1：交易风险监控与对称 Kitagawa 异动归因</b>（1920×1101）</p>
    </td>
  </tr>
  <tr>
    <td width="100%" valign="top">
      <img src="docs/powerbi_dashboard_p2.png" alt="Power BI 页 2：冻结 11 条规则回测与容量权衡（1920×1101）" width="100%" style="height: auto;" />
      <p align="center"><b>Power BI 页 2：冻结 11 条规则回测与容量权衡</b>（1920×1101）</p>
    </td>
  </tr>
</table>

### 快速运行与测试

浏览静态结果无需连接数据库，直接打开 [在线静态门户](https://hajimider.github.io/fraud-risk-analysis/) 或本地编译门户即可：

```powershell
python -m pip install -r requirements.txt
python scripts/build_portal.py
Start-Process portal/index.html
```

重跑分析链路（支持 `--demo` 合成交易流）与测试前，请复制 `.env.example` 为 `.env` 并配置 PostgreSQL `DATABASE_URL`：

```powershell
python run_analysis.py --demo
python -m ruff check .
python -m pytest -q
```

使用真实 [Kaggle IEEE-CIS Fraud Detection](https://www.kaggle.com/c/ieee-fraud-detection) 数据时，将 `train_transaction.csv` + `train_identity.csv`（或 `transactions.parquet`）放入 `data/ieee/` 后执行 `python run_analysis.py`（全量约 60.85 秒，血缘记录于 `outputs/run_metadata.json`）。仓库另含兼容本地回归测试的 Streamlit 入口（`dashboard.py`）与受约束 AI 解读模块（`fraud_da/ai_assistant.py`，无密钥时降级为离线摘要）。

### 目录结构

```text
fraud-risk-analysis/
├── .github/workflows/ci.yml  # GitHub Actions（postgres:16-alpine + Ruff + Pytest + --demo）
├── fraud_da/                 # 核心分析、监控、归因、规则冻结与敏感性评估模块
├── sql/                      # 01–07 PostgreSQL 查询、hive/ 迁移脚本、iceberg/ v2 演示
├── portal/                   # GitHub Pages 静态交互门户（Apache ECharts）
├── powerbi/                  # Power BI 双页 PBIP 工程、Power Query M 与 DAX 度量值
├── scripts/                  # 门户编译、敏感性报告生成与 Linux 批处理脚本
├── notebooks/                # 探索分析与规则回测 Notebook
├── reports/                  # 策略敏感性、稳定性与负收益专题报告
├── outputs/                  # 脱敏聚合 CSV、敏感性表、审核队列样例与策略 JSON
├── docs/                     # 业务评审备忘录、指标口径、业务分析报告及截图
├── tests/                    # 统计、SQL 对齐、防泄漏、策略敏感性与工程校验测试
└── run_analysis.py           # 主分析、logging、--demo 与结果导出入口
```

</details>

## 边界与局限

- **非生产风控、敞口为代理**：本项目为个人公开数据离线研究，`TransactionAmt` 仅代表毛风险敞口代理（未扣拒付追回与通道分摊成本），净收益数值均来自假设情景，不代表真实机构盈利。
- **短窗口与低精准现实**：回测期仅约 2 个月（62 天），`TransactionDT` 为相对秒数且时区未知。纯静态规则在 2% 容量下精准率仅 `13.29%`（队列内 `86.71%` 误报），高误拦摩擦成本下易转负收益。
- **本地工程验证范围**：PostgreSQL、Hive SQL（9/9 PASS）、Spark + Iceberg v2（3 个快照）与灰度回滚流程均属本地验证或设计方案，未真实上线生产环境。
- **结构性缺失与静态标签**：身份与距离列缺失集中（如 `id_30` 86.87%、`DeviceInfo` 79.91%、`R_emaildomain` 76.75%），且高度随产品线分布；历史静态标签未覆盖真实拒付回传延迟。

## 参考与数据来源

- 主数据集：[IEEE-CIS Fraud Detection (Kaggle)](https://www.kaggle.com/c/ieee-fraud-detection)
- 工具栈：[Pandas](https://pandas.pydata.org/) · [SciPy](https://scipy.org/) · [Apache ECharts](https://echarts.apache.org/) · [Power BI](https://powerbi.microsoft.com/)
