-- =============================================================================
-- Apache Iceberg v2 Lakehouse 演示脚本（Spark 4.3.0 + Iceberg REST Catalog）
-- =============================================================================
-- 数据来源：fraud-risk-analysis 真实离线产出 outputs/anomaly_days.csv
--   - 全部 25 个 Laney p' 控制图统计异常日（覆盖 182 天观测期 Block 0–5）
--   - 发现期（Block 0–3, rel_day 30–120）：21 条，总交易 66,115 笔，欺诈 3,477 笔，敞口 $485,288.968
--   - 测试期（Block 4–5, rel_day 129–176）：4 条，总交易 10,933 笔，欺诈 553 笔，敞口 $81,255.637
-- 演示链路：
--   1. 创建 Iceberg Namespace 与 v2 分区表（merge-on-read 行级变更）
--   2. Snapshot 1：INSERT INTO 写入发现期 21 个异常日
--   3. Schema Evolution：ALTER TABLE ADD COLUMNS 在线新增风控分层与处置动作列
--   4. Snapshot 2：ACID UPDATE 按真实欺诈率与滚动异常口径回填风控分级
--   5. Snapshot 3：ACID MERGE INTO 原子写入测试期 4 个异常日，并升级最高敞口日(rel_day=120)
--   6. 元数据审计（snapshots / history）与最新快照汇总核对
--   7. Time Travel（FOR VERSION AS OF <snap1_id>）回溯对比（见脚本末尾与 README）
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Step 1: 创建命名空间与 Iceberg v2 分区表
-- -----------------------------------------------------------------------------
CREATE NAMESPACE IF NOT EXISTS iceberg.fraud_lakehouse;

DROP TABLE IF EXISTS iceberg.fraud_lakehouse.daily_anomaly_monitor;

CREATE TABLE iceberg.fraud_lakehouse.daily_anomaly_monitor (
    rel_day         INT     COMMENT '相对观测日（1–182）',
    month_block     INT     COMMENT '30天时间块分区键（0–5）',
    tx_cnt          BIGINT  COMMENT '当日交易笔数',
    fraud_cnt       BIGINT  COMMENT '当日欺诈笔数',
    fraud_rate      DOUBLE  COMMENT '当日欺诈率',
    fraud_amount    DOUBLE  COMMENT '当日欺诈近似敞口（USD）',
    rolling7_rate   DOUBLE  COMMENT '7日滚动欺诈率',
    rolling_anomaly BOOLEAN COMMENT '是否同时触发前30日滑动基线异常'
)
USING iceberg
PARTITIONED BY (month_block)
TBLPROPERTIES (
    'format-version' = '2',
    'write.update.mode' = 'merge-on-read',
    'write.merge.mode' = 'merge-on-read'
);

-- -----------------------------------------------------------------------------
-- Step 2: Snapshot 1 — INSERT INTO 写入发现期（Block 0–3）21 条真实异常日
-- -----------------------------------------------------------------------------
INSERT INTO iceberg.fraud_lakehouse.daily_anomaly_monitor VALUES
    (30,  0, 3371, 158, 0.046870, 22107.920, 0.028141, false),
    (31,  1, 2982, 149, 0.049966, 18823.940, 0.033489, true),
    (50,  1, 3336, 175, 0.052458, 20959.673, 0.041209, true),
    (51,  1, 2826, 148, 0.052371, 21140.630, 0.042589, false),
    (56,  1, 2789, 158, 0.056651, 17105.835, 0.043567, false),
    (59,  1, 2402, 168, 0.069942, 18960.517, 0.041793, true),
    (62,  2, 3057, 165, 0.053974, 19006.248, 0.046392, false),
    (64,  2, 4317, 234, 0.054204, 27517.518, 0.047144, false),
    (65,  2, 3209, 183, 0.057027, 24761.234, 0.049856, false),
    (70,  2, 2913, 145, 0.049777, 20616.312, 0.043426, false),
    (71,  2, 3267, 152, 0.046526, 19799.132, 0.042329, false),
    (73,  2, 2304, 135, 0.058594, 13472.204, 0.042748, false),
    (85,  2, 3574, 187, 0.052322, 28536.539, 0.036457, false),
    (91,  3, 4007, 180, 0.044921, 24289.772, 0.040370, false),
    (106, 3, 3221, 152, 0.047190, 30852.047, 0.035820, false),
    (113, 3, 3227, 161, 0.049892, 25456.080, 0.041890, false),
    (114, 3, 2758, 150, 0.054387, 29092.988, 0.043201, false),
    (115, 3, 2461, 139, 0.056481, 20384.944, 0.045273, false),
    (116, 3, 3111, 163, 0.052395, 24992.810, 0.046728, false),
    (117, 3, 3042, 194, 0.063774, 18357.425, 0.050301, true),
    (120, 3, 3941, 181, 0.045927, 39055.200, 0.050530, false);

-- -----------------------------------------------------------------------------
-- Step 3: Schema Evolution — 在线新增风险分层与处置动作列（零历史数据重写）
-- -----------------------------------------------------------------------------
ALTER TABLE iceberg.fraud_lakehouse.daily_anomaly_monitor
ADD COLUMNS (
    risk_tier     STRING COMMENT '风险分层标签（P0_CRITICAL/P1_HIGH/P2_WATCH）',
    review_action STRING COMMENT '建议审核处置动作'
);

-- -----------------------------------------------------------------------------
-- Step 4: Snapshot 2 — ACID UPDATE 依据欺诈率与滑动异常标记回填风险分层
-- -----------------------------------------------------------------------------
UPDATE iceberg.fraud_lakehouse.daily_anomaly_monitor
SET
    risk_tier = CASE
        WHEN rolling_anomaly = true OR fraud_rate >= 0.055 THEN 'P0_CRITICAL'
        WHEN fraud_rate >= 0.050 THEN 'P1_HIGH'
        ELSE 'P2_WATCH'
    END,
    review_action = CASE
        WHEN rolling_anomaly = true OR fraud_rate >= 0.055 THEN 'IMMEDIATE_RULE_TIGHTEN'
        WHEN fraud_rate >= 0.050 THEN 'EXPAND_REVIEW_QUEUE'
        ELSE 'MONITOR_BASELINE'
    END;

-- -----------------------------------------------------------------------------
-- Step 5: Snapshot 3 — ACID MERGE INTO 原子合入测试期(Block 4–5) 4 条异常日，
--                      并针对全周期最高单日敞口日 rel_day=120 ($39,055.20) 提级处置
-- -----------------------------------------------------------------------------
MERGE INTO iceberg.fraud_lakehouse.daily_anomaly_monitor AS target
USING (
    SELECT 120 AS rel_day, 3 AS month_block, 3941L AS tx_cnt, 181L AS fraud_cnt,
           0.045927D AS fraud_rate, 39055.200D AS fraud_amount, 0.050530D AS rolling7_rate,
           false AS rolling_anomaly, 'P0_CRITICAL' AS risk_tier, 'ESCALATE_HIGH_EXPOSURE' AS review_action
    UNION ALL
    SELECT 129, 4, 2348L, 130L, 0.055366D, 14276.810D, 0.034734D, false, 'P0_CRITICAL', 'IMMEDIATE_RULE_TIGHTEN'
    UNION ALL
    SELECT 133, 4, 2687L, 136L, 0.050614D, 23102.909D, 0.038427D, false, 'P1_HIGH',     'EXPAND_REVIEW_QUEUE'
    UNION ALL
    SELECT 173, 5, 2866L, 142L, 0.049546D, 21800.759D, 0.037992D, false, 'P2_WATCH',    'MONITOR_BASELINE'
    UNION ALL
    SELECT 176, 5, 3032L, 145L, 0.047823D, 22075.159D, 0.037168D, false, 'P2_WATCH',    'MONITOR_BASELINE'
) AS src
ON target.rel_day = src.rel_day AND target.month_block = src.month_block
WHEN MATCHED THEN UPDATE SET
    target.risk_tier     = src.risk_tier,
    target.review_action = src.review_action
WHEN NOT MATCHED THEN INSERT *;

-- -----------------------------------------------------------------------------
-- Step 6: Iceberg 元数据审计（snapshots / history）与当前快照汇总
-- -----------------------------------------------------------------------------
SELECT
    snapshot_id,
    parent_id,
    operation,
    summary['total-records']          AS total_records,
    summary['added-data-files']       AS added_data_files,
    summary['added-delete-files']     AS added_delete_files,
    summary['total-position-deletes'] AS total_pos_deletes
FROM iceberg.fraud_lakehouse.daily_anomaly_monitor.snapshots
ORDER BY committed_at;

SELECT
    made_current_at,
    snapshot_id,
    parent_id,
    is_current_ancestor
FROM iceberg.fraud_lakehouse.daily_anomaly_monitor.history
ORDER BY made_current_at;

SELECT
    risk_tier,
    COUNT(1)                      AS anomaly_days,
    SUM(tx_cnt)                   AS total_tx,
    SUM(fraud_cnt)                AS total_frauds,
    ROUND(SUM(fraud_amount), 3)   AS total_fraud_amount
FROM iceberg.fraud_lakehouse.daily_anomaly_monitor
GROUP BY risk_tier
ORDER BY risk_tier;

SELECT
    rel_day,
    month_block,
    fraud_rate,
    fraud_amount,
    risk_tier,
    review_action
FROM iceberg.fraud_lakehouse.daily_anomaly_monitor
WHERE rel_day IN (59, 117, 120, 129, 176)
ORDER BY rel_day;

-- -----------------------------------------------------------------------------
-- Step 7: Time Travel 快照回溯模板（将 <snap1_id> 替换为上方第 1 条 snapshot_id）
-- -----------------------------------------------------------------------------
-- SELECT
--     'snapshot_1_discovery' AS version_tag,
--     COUNT(1)               AS anomaly_days,
--     SUM(fraud_cnt)         AS total_frauds,
--     ROUND(SUM(fraud_amount), 3) AS total_fraud_amount
-- FROM iceberg.fraud_lakehouse.daily_anomaly_monitor FOR VERSION AS OF <snap1_id>
-- UNION ALL
-- SELECT
--     'latest_full_period'   AS version_tag,
--     COUNT(1)               AS anomaly_days,
--     SUM(fraud_cnt)         AS total_frauds,
--     ROUND(SUM(fraud_amount), 3) AS total_fraud_amount
-- FROM iceberg.fraud_lakehouse.daily_anomaly_monitor;
