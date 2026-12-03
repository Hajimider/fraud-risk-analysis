# IEEE-CIS 交易风险分析

用交易级数据回答风险分析中的三个问题：风险何时异常、风险集中在哪些可解释分组、有限复核容量下哪些发现期规则值得时间外检验。

## 关键结论

- 590,540 笔交易中有 20,663 笔欺诈，欺诈率 3.50%，Wilson 95% 区间 3.45%–3.55%。
- 前 16 个“产品×卡类型×金额段”组合覆盖约 80% 近似欺诈金额，仅对应 57.65% 的交易量。
- 首尾分块欺诈率变化 185.57 bp，其中结构效应 -14.81 bp、费率效应 200.39 bp。

## 指标口径与流程

指标定义见[指标口径](docs/指标口径.md)，完整分析见[业务分析报告](docs/业务分析报告.md)。数据以 PyArrow 读取所需列，经 Python 派生字段、SQL 聚合、统计分析后形成只含聚合行的 `outputs/`，看板仅读取这些结果。

```mermaid
flowchart LR
 A[IEEE-CIS / ULB 原始数据] --> B[PyArrow 列读取]
 B --> C[Python 派生字段]
 C --> D[SQLite 聚合 SQL]
 D --> E[统计检验与时间外回测]
 E --> F[聚合 outputs]
 F --> G[Streamlit 看板与模板报告]
```

## 看板与运行

![交易风险分析看板总览](docs/dashboard_overview.png)

IEEE-CIS 数据需先在 Kaggle 比赛页接受规则后自行下载。将 `.env.example` 复制为 `.env`，把 `IEEE_DATA_DIR` 配为含 `transactions.parquet` 的目录；也兼容该目录中的交易与身份 CSV 文件。ULB 文件路径通过 `ULB_DATA_PATH` 配置。项目不会复制原始数据。

```powershell
python run_analysis.py
python -m streamlit run dashboard.py
```

## SQL 亮点

整体欺诈率按产品汇总，比例以浮点数计算：

```sql
SELECT ProductCD, COUNT(*) AS transactions, SUM(isFraud) AS frauds,
       1.0 * SUM(isFraud) / COUNT(*) AS fraud_rate
FROM transactions
GROUP BY ProductCD;
```

损失帕累托使用窗口累计：

```sql
WITH grouped AS (
  SELECT ProductCD, card6, amount_band, COUNT(*) AS n, SUM(fraud_amount) AS loss
  FROM transactions GROUP BY ProductCD, card6, amount_band
)
SELECT *, SUM(loss) OVER (ORDER BY loss DESC) AS cumulative_loss
FROM grouped;
```

## 局限

`TransactionAmt` 求和只是损失近似；`TransactionDT` 是相对时间且时区未知；样本中的相关性和规则回测不构成因果证据，也不代表上线后的预期收益。分组仅呈现达到最小样本量的聚合结果。

## 目录结构

`fraud_da/` 为分析代码，`sql/` 为查询，`tests/` 为验证，`docs/` 为文档，`outputs/` 为聚合输出。