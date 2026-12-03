# fraud-risk-analysis

IEEE-CIS 交易风险分析：从指标口径、趋势监控到规则策略时间外回测。

## 关键结论

- 总笔数、欺诈率和近似欺诈金额以 `outputs/summary.json` 为唯一来源。
- 首尾时间分块的结构/费率归因结果见 `outputs/summary.json`。
- 规则候选及容量回测结果见 `outputs/summary.json` 与聚合 CSV。

## 数据与隐私

IEEE-CIS 数据需在 Kaggle 比赛页接受规则后自行下载。设置 `IEEE_DATA_DIR` 指向含 `transactions.parquet` 的目录；也兼容交易表与身份表 CSV 左连接。ULB 路径由 `ULB_DATA_PATH` 配置。原始数据不复制、不提交；输出只保留聚合结果，不包含逐笔标识。

## 指标、流程与运行

口径见 [指标口径](docs/指标口径.md)。PyArrow 读取分析需要的列，Python 生成派生字段，SQLite 执行聚合 SQL，输出供 Streamlit 看板只读。先复制 `.env.example` 为 `.env` 并配置数据路径：

```powershell
python run_analysis.py
python -m streamlit run dashboard.py
```

## SQL 亮点

```sql
SELECT ProductCD, COUNT(*) AS transactions, SUM(isFraud) AS frauds,
       1.0 * SUM(isFraud) / COUNT(*) AS fraud_rate
FROM transactions GROUP BY ProductCD;
```

```sql
WITH grouped AS (SELECT ProductCD, card6, amount_band, SUM(fraud_amount) AS loss
                 FROM transactions GROUP BY ProductCD, card6, amount_band)
SELECT *, SUM(loss) OVER (ORDER BY loss DESC) AS cumulative_loss
FROM grouped;
```

## 局限

`TransactionAmt` 仅作损失近似，不代表赔付；`TransactionDT` 是相对时间且时区未知；观察性分析不支持因果推断；ULB 仅作附录对照。

## 目录结构

项目由 `fraud_da/`、`sql/`、`tests/`、`docs/` 与 `outputs/` 组成。
