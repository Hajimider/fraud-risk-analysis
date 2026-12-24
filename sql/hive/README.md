# Hive SQL 迁移包说明（`sql/hive/`）

本目录将项目原有的 7 份 PostgreSQL 分析聚合脚本（`sql/01–07*.sql`）迁移为标准 Hive 数仓分区 SQL，并新增 ODS/DWD/ADS 建表 DDL 及基于冻结策略的 11 条规则逐笔打标与按日审核队列截断脚本。

> **口径说明**：全部 9 份 `.hql`（`00` DDL + `01~07` 监控归因 + `08` 11 条规则与按日容量截断队列）已在本地 Docker `hive-metastore`（`apache/hive:4.0.0`）+ `spark-thrift`（`apache/spark:3.5.6`）共享 `hive-warehouse` 卷环境下通过 Beeline 实跑验证（**9/9 PASS**）。所有脚本仍属离线回测与本地集群验证，非线上实时拦截；数值规则与优先级严格来自离线冻结产物 [`outputs/review_rule_policy.json`](../../outputs/review_rule_policy.json)（发现期 Block 0–3）。

## 文件清单

| 脚本 | 对应原脚本/产物 | 核心职责 |
| :--- | :--- | :--- |
| `00_ddl_ods_dwd_ads.hql` | — | ODS / DWD / ADS 分区表 DDL（`PARTITIONED BY (dt STRING) STORED AS ORC` + SNAPPY） |
| `01_kpi_overview.hql` | `sql/01_kpi_overview.sql` | 大盘交易量、欺诈率、近似敞口与金额欺诈率（bp） |
| `02_daily_trend.hql` | `sql/02_daily_trend.sql` | 日度欺诈率、7 日/30 日滚动窗口及不含当日的前 30 日滑动基线（防自泄漏） |
| `03_dimension_breakdown.hql` | `sql/03_dimension_breakdown.sql` | 产品线（`ProductCD`）交易量、欺诈率与损失占比 |
| `04_amount_band.hql` | `sql/04_amount_band.sql` | 金额分箱（左闭右开 8 档）汇总与有序排序 |
| `05_email_device.hql` | `sql/05_email_device.sql` | 付款邮箱组 × 设备类型交叉风险聚合 |
| `06_loss_pareto.hql` | `sql/06_loss_pareto.sql` | `ProductCD × card6 × amount_band` 帕累托累计损失与交易占比 |
| `07_month_mix.hql` | `sql/07_month_mix.sql` | 30 天完整块（Block 0–5）对称 Kitagawa 拆解基础表与尾块（Block 6）隔离 |
| `08_review_rule_scoring.hql` | `outputs/review_rule_policy.json` | 11 条冻结规则逐笔打标 + 按日审核容量（`${daily_cap_rate}`）`ROW_NUMBER()` 截断 |

## PostgreSQL vs Hive 核心语法差异

| 维度 | PostgreSQL（`sql/01–07*.sql`） | Hive SQL（迁移包） |
| :--- | :--- | :--- |
| 类型转换 | `CAST("col" AS TEXT)` / `::DOUBLE PRECISION` | `CAST(col AS STRING)` / `CAST(col AS DOUBLE)`（Hive 无 `TEXT` 与 `::`） |
| 标识符引用 | 双引号 `"ProductCD"`（大小写敏感） | 统一蛇形小写列名 `product_cd`（无需双引号；保留字用反引号） |
| 浮点除法 | `frauds::DOUBLE PRECISION / NULLIF(n, 0)` | `CASE WHEN n = 0 THEN 0.0 ELSE CAST(frauds AS DOUBLE) / n END`（兼容低版本 Hive） |
| `NULLS LAST` 排序 | `col COLLATE "C" ASC NULLS LAST` | `CASE WHEN col IS NULL THEN 1 ELSE 0 END ASC, COALESCE(col, '') ASC` |
| 容量上限取整 | `(daily_n * %(capacity_percent)s + 99) / 100` | `CAST(CEIL(daily_tx_cnt * CAST('${daily_cap_rate}' AS DOUBLE)) AS BIGINT)` |
| 分区裁剪 | `TEMP TABLE` 内存/会话表扫描 | 全部查询强制携带 `WHERE dt BETWEEN '${start_dt}' AND '${end_dt}'` |

## 大表倾斜调优要点

1. **低基数热点 Key 聚合倾斜**：`ProductCD = 'W'` 占 74.45% 交易且 `DeviceType` 在 W 层 100% 缺失。在 `03`、`04`、`05`、`06`、`07` 中均开启 `hive.map.aggr = true` 与 `hive.groupby.skewindata = true`（Map 端预聚合 + 两阶段随机打散聚合）。
2. **先聚合后开窗**：`02_daily_trend.hql` 先按 `rel_day` 压缩至百级行数再执行 7 日 / 30 日窗口函数，避免明细级窗口引发单节点 OOM。
3. **规则队列打标与容量截断**：`08_review_rule_scoring.hql` 针对 T+1 单日跑批（单分区 `dt` 对应单一 `rel_day`）时，`COUNT(1) OVER (PARTITION BY rel_day)` 与 `ROW_NUMBER()` 建议改为先统计当日总量小表再走 MapJoin 关联，进一步降低 Shuffle。
4. **ORC 存储与压缩**：统一采用 `STORED AS ORC` + `SNAPPY` 压缩，结合分区裁剪与 Predicate Pushdown 减少冷数据扫描。

## 规则 SQL 与 `outputs/review_rule_policy.json` 严格映射

`08_review_rule_scoring.hql` 中的 11 条规则与 `review_rule_policy.json`（发现期 Block 0–3 冻结，边际样本 ≥ 500 且边际 Lift ≥ 2.0）保持 1:1 顺序一致；排序口径完全对齐 `priority ASC, TransactionAmt DESC NULLS LAST, TransactionID ASC`：

| 规则 ID | Priority | 规则条件 | 发现期边际 Lift 参考 |
| :--- | ---: | :--- | ---: |
| `R01` | 1 | `ProductCD = 'H' AND amount_band = '200-500'` | 7.29× |
| `R02` | 2 | `ProductCD = 'R' AND amount_band = '200-500'` | 2.16× |
| `R03` | 3 | `ProductCD = 'C' AND amount_band = '100-200'` | 3.67× |
| `R04` | 4 | `rel_hour = '9'` | 2.58× |
| `R05` | 5 | `rel_hour = '8'` | 2.67× |
| `R06` | 6 | `ProductCD = 'H' AND amount_band = '100-200'` | 2.17× |
| `R07` | 7 | `ProductCD = 'S' AND amount_band = '100-200'` | 2.12× |
| `R08` | 8 | `ProductCD = 'C' AND amount_band = '50-100'` | 3.43× |
| `R09` | 9 | `rel_hour = '7'` | 2.31× |
| `R10` | 10 | `p_email_group = 'outlook.com'` | 2.31× |
| `R11` | 11 | `email_match = '一致' AND DeviceType = 'mobile'` | 2.65× |

## 运行示例（集群环境）

```bash
# 1. 初始化 ODS/DWD/ADS 表结构
hive -f sql/hive/00_ddl_ods_dwd_ads.hql

# 2. 执行离线回测规则打标与 2% 日审核容量队列截断（Block 4-6）
hive \
  --hivevar start_dt=2018-03-31 \
  --hivevar end_dt=2018-05-31 \
  --hivevar min_block=4 \
  --hivevar daily_cap_rate=0.02 \
  -f sql/hive/08_review_rule_scoring.hql
```
