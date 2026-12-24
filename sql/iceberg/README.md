# Apache Iceberg Lakehouse 演示包说明（`sql/iceberg/`）

本目录提供基于项目真实风控统计产物 [`outputs/anomaly_days.csv`](../../outputs/anomaly_days.csv)（源自 [`outputs/daily_trend.csv`](../../outputs/daily_trend.csv) 的 25 个 Laney $p'$ 控制图统计异常日）的 **Apache Iceberg v2 Lakehouse** 端到端实跑演示脚本，用于验证开放表格式的分区存储、在线 Schema 演化、Merge-on-Read 行级 ACID 变更、Time Travel 快照回溯与元数据审计能力。

> **口径说明**：本脚本全部数据来自离线产出 `outputs/anomaly_days.csv`（25 行，覆盖 182 天观测期 Block 0–5），已在本地 Docker `spark-thrift`（`apache/spark:4.3.0`）+ `iceberg-rest`（`apache/iceberg-rest-fixture:latest`，`http://iceberg-rest:8181`）+ `hive-metastore`（`apache/hive:4.2.1`，`thrift://hive-metastore:9083`）双 Catalog 环境下通过 Beeline 端到端实跑验证，属本地 Lakehouse 工程验证，非线上实时拦截系统。

## 实测架构与双 Catalog 配置

| 组件 | 镜像 / 产物 | 网络 / 端口 / 卷 | 职责 |
| :--- | :--- | :--- | :--- |
| `spark-thrift` | `apache/spark:4.3.0`（Scala 2.13.18 / JDK 21） | `bigdata-net`，`10001->10000`，挂载 `hive-warehouse` + `iceberg-warehouse:/warehouse` + `spark-iceberg-jars:/opt/spark/extra-jars:ro` | HiveServer2 / Spark SQL 统一查询引擎，同时挂载默认 Hive Catalog 与 `iceberg` REST Catalog |
| `iceberg-rest` | `apache/iceberg-rest-fixture:latest` | `bigdata-net`，`8181->8181`，挂载 `iceberg-warehouse:/warehouse` | Iceberg REST Catalog 服务（SQLite 元数据后端，`CATALOG_WAREHOUSE=file:///warehouse`） |
| `hive-metastore` | `apache/hive:4.2.1` | `bigdata-net`，`9083->9083`，共享 `hive-warehouse` | 既有 Hive 数仓 Catalog（`SHOW DATABASES;` 保持 100% 兼容） |
| Iceberg Runtime | `iceberg-spark-runtime-4.2_2.13-1.13.0-20261224.001630-98.jar` | 持久化于 `spark-iceberg-jars` 卷 | Spark 4.x DataSource V2 Iceberg 连接器 |

### Spark 4.3.0 兼容性实测说明

- **为什么选用 `4.2_2.13`（`1.13.0-SNAPSHOT`）而非 `4.1_2.13:1.12.0`**：Spark 4.2+ 修改了 `org.apache.spark.sql.connector.catalog.View` 的二进制形态，Maven Central 稳定版 `iceberg-spark-runtime-4.1_2.13:1.12.0` 在 Spark 4.3.0 上会触发 `IncompatibleClassChangeError`；Apache Snapshots 的 `iceberg-spark-runtime-4.2_2.13`（`1.13.0-20261224.001630-98`）已修复该 ABI 变更。
- **当前限制（透明说明）**：Spark 4.3.0 在 `ParserInterface` 新增了抽象方法 `splitStatements(String)`，目前 `IcebergSparkSessionExtensions`（4.2 runtime 内置解析器）尚未实现该方法，启用 `spark.sql.extensions` 会报 `AbstractMethodError`。因此当前未加载 `IcebergSparkSessionExtensions`（`CALL iceberg.system.*` 存储过程与 `CREATE BRANCH` 等扩展语法暂不可用，待官方 `iceberg-spark-runtime-4.3_2.13` 发布后开启）；**标准 Spark 4.3 SQL + `SparkCatalog` 已完整支持 Iceberg v2 分区表、Schema Evolution、MoR `UPDATE`/`MERGE`/`DELETE`、`FOR VERSION AS OF` Time Travel 以及 `.snapshots` / `.history` 元数据表**。

## 实跑验证证据（`iceberg.fraud_lakehouse.daily_anomaly_monitor`）

执行 `sql/iceberg/01_lakehouse_demo.sql` 后，REST Catalog（`GET http://localhost:8181/v1/namespaces/fraud_lakehouse/tables`）与 Beeline 返回如下真实快照与指标：

### 1. 快照演进与 Merge-on-Read 位置删除文件（`.snapshots`）

| 阶段 | `snapshot_id` | `parent_id` | `operation` | `total_records` | `added_data_files` | `added_delete_files` | `total_pos_deletes` | 逻辑有效行数 |
| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| Snapshot 1（`INSERT INTO` 发现期 Block 0–3） | `1135466640076677812` | `NULL` | `append` | 21 | 4 | `NULL` | 0 | **21** |
| Snapshot 2（`ADD COLUMNS` + MoR `UPDATE` 分层） | `3558702532381852460` | `1135466640076677812` | `overwrite` | 42 | 4 | 4 | 21 | **21**（42 − 21） |
| Snapshot 3（MoR `MERGE INTO` 写入测试期 + 提级 `rel_day=120`） | `2113892213081520146` | `3558702532381852460` | `overwrite` | 47 | 3 | 1 | 22 | **25**（47 − 22） |

### 2. Time Travel 回溯对比（`FOR VERSION AS OF` vs 最新快照）

| 版本标签 | 查询方式 | 异常日数 | 总交易笔数 | 总欺诈笔数 | 欺诈近似敞口（USD） | Schema 列数 |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| `snap1_discovery_initial` | `FOR VERSION AS OF 1135466640076677812` | 21 | 66,115 | 3,477 | 485,288.968 | 8 列（演化前） |
| `snap2_after_update` | `FOR VERSION AS OF 3558702532381852460` | 21 | 66,115 | 3,477 | 485,288.968 | 10 列（新增 `risk_tier`, `review_action`） |
| `snap3_latest_after_merge` | 当前最新表 | 25 | 77,048 | 4,030 | 566,544.605 | 10 列（含测试期 4 日 + `rel_day=120` 提级） |

- **单行原子变更回溯验证（`rel_day = 120`，全周期最高单日敞口 `$39,055.20`）**：
  - Snapshot 2（`3558702532381852460`）：`risk_tier = P2_WATCH`，`review_action = MONITOR_BASELINE`
  - Snapshot 3（最新）：`risk_tier = P0_CRITICAL`，`review_action = ESCALATE_HIGH_EXPOSURE`
- **最新快照按风险分层汇总（全 25 日）**：
  - `P0_CRITICAL`：10 日，28,814 笔交易，1,612 笔欺诈，敞口 `$206,157.782`
  - `P1_HIGH`：7 日，22,330 笔交易，1,183 笔欺诈，敞口 `$173,389.642`
  - `P2_WATCH`：8 日，25,904 笔交易，1,235 笔欺诈，敞口 `$186,997.181`

## 运行方式

```bash
# 1. 验证双 Catalog 连通性（Hive + Iceberg REST）
docker exec spark-thrift /opt/spark/bin/beeline -u jdbc:hive2://localhost:10000 \
  -e "SHOW DATABASES; SHOW NAMESPACES IN iceberg;"

# 2. 拷贝并端到端执行 Iceberg Lakehouse 演示脚本
docker cp sql/iceberg/01_lakehouse_demo.sql spark-thrift:/tmp/01_lakehouse_demo.sql
docker exec spark-thrift /opt/spark/bin/beeline -u jdbc:hive2://localhost:10000 \
  -f /tmp/01_lakehouse_demo.sql

# 3. 使用第 1 条 snapshot_id 执行 Time Travel 对比（示例为本次实跑 ID）
docker exec spark-thrift /opt/spark/bin/beeline -u jdbc:hive2://localhost:10000 -e "
SELECT 'snap1_discovery' AS version_tag, COUNT(1) AS anomaly_days,
       SUM(fraud_cnt) AS total_frauds, ROUND(SUM(fraud_amount), 3) AS total_fraud_amount
FROM iceberg.fraud_lakehouse.daily_anomaly_monitor FOR VERSION AS OF 1135466640076677812
UNION ALL
SELECT 'latest_full', COUNT(1), SUM(fraud_cnt), ROUND(SUM(fraud_amount), 3)
FROM iceberg.fraud_lakehouse.daily_anomaly_monitor;"
```
