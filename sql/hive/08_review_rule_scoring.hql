-- =============================================================================
-- 08_review_rule_scoring.hql
-- 严格对齐: outputs/review_rule_policy.json (version=1, 发现期 Block 0-3 冻结 11 条规则)
-- 辅助参考: outputs/rule_queue_selected.csv (发现期边际 Lift 参考值)
-- 功能:
--   1. 逐笔交易规则命中打标（输出全部 11 条命中明细标记 + 最高优先级规则 R01~R11）
--   2. 按日人工审核容量（参数化 ${daily_cap_rate}，如 0.02 / 0.03 / 0.05）
--      使用 ROW_NUMBER() OVER (PARTITION BY rel_day ORDER BY ...) 截断输出高危审核队列
--   3. 排序规则与 JSON 策略 100% 一致：
--      priority ASC, TransactionAmt DESC NULLS LAST, TransactionID ASC
--      当日上限 = CEIL(daily_transaction_count * daily_cap_rate)
-- 运行参数示例:
--   hive --hivevar start_dt=2018-03-31 \
--        --hivevar end_dt=2018-05-31 \
--        --hivevar min_block=4 \
--        --hivevar daily_cap_rate=0.02 \
--        -f sql/hive/08_review_rule_scoring.hql
-- 说明: 本脚本为离线回测与 Hive 迁移 SQL，非真实线上实时拦截系统。
-- =============================================================================

SET hive.exec.dynamic.partition = true;
SET hive.exec.dynamic.partition.mode = nonstrict;
SET hive.map.aggr = true;

-- -----------------------------------------------------------------------------
-- 11 条冻结规则映射表（与 outputs/review_rule_policy.json 一一对应）
--   R01 | priority=1  | ProductCD='H' AND amount_band='200-500'        | 边际Lift=7.29x
--   R02 | priority=2  | ProductCD='R' AND amount_band='200-500'        | 边际Lift=2.16x
--   R03 | priority=3  | ProductCD='C' AND amount_band='100-200'        | 边际Lift=3.67x
--   R04 | priority=4  | rel_hour='9'                                   | 边际Lift=2.58x
--   R05 | priority=5  | rel_hour='8'                                   | 边际Lift=2.67x
--   R06 | priority=6  | ProductCD='H' AND amount_band='100-200'        | 边际Lift=2.17x
--   R07 | priority=7  | ProductCD='S' AND amount_band='100-200'        | 边际Lift=2.12x
--   R08 | priority=8  | ProductCD='C' AND amount_band='50-100'         | 边际Lift=3.43x
--   R09 | priority=9  | rel_hour='7'                                   | 边际Lift=2.31x
--   R10 | priority=10 | p_email_group='outlook.com'                    | 边际Lift=2.31x
--   R11 | priority=11 | email_match='一致' AND DeviceType='mobile'     | 边际Lift=2.65x
-- -----------------------------------------------------------------------------

WITH base_tx AS (
    -- 先计算当日总交易笔数，再做规则打标；强制分区裁剪 dt
    SELECT
        dt,
        transaction_id,
        rel_day,
        block_30d,
        transaction_amt,
        COALESCE(CAST(is_fraud AS TINYINT), 0) AS is_fraud,
        COALESCE(CAST(product_cd    AS STRING), '缺失') AS product_cd_s,
        COALESCE(CAST(amount_band   AS STRING), '缺失') AS amount_band_s,
        COALESCE(CAST(rel_hour      AS STRING), '缺失') AS rel_hour_s,
        COALESCE(CAST(p_email_group AS STRING), '缺失') AS p_email_group_s,
        COALESCE(CAST(email_match   AS STRING), '缺失') AS email_match_s,
        COALESCE(CAST(device_type   AS STRING), '缺失') AS device_type_s,
        -- 大表倾斜提示: T+1 单日跑批时 rel_day 唯一值=1，可替换为子查询 JOIN 小表避免全量开窗
        COUNT(1) OVER (PARTITION BY rel_day)            AS daily_tx_cnt
    FROM fraud_risk.dwd_fraud_tx_detail_di
    WHERE dt BETWEEN '${start_dt}' AND '${end_dt}'
      AND block_30d >= ${min_block}
),
rule_tagged AS (
    -- 逐笔评估全部 11 条规则命中标记（支持多规则同时命中诊断）
    SELECT
        dt,
        transaction_id,
        rel_day,
        block_30d,
        transaction_amt,
        is_fraud,
        daily_tx_cnt,
        CASE WHEN product_cd_s = 'H' AND amount_band_s = '200-500'     THEN 1 ELSE 0 END AS hit_r01,
        CASE WHEN product_cd_s = 'R' AND amount_band_s = '200-500'     THEN 1 ELSE 0 END AS hit_r02,
        CASE WHEN product_cd_s = 'C' AND amount_band_s = '100-200'     THEN 1 ELSE 0 END AS hit_r03,
        CASE WHEN rel_hour_s = '9'                                     THEN 1 ELSE 0 END AS hit_r04,
        CASE WHEN rel_hour_s = '8'                                     THEN 1 ELSE 0 END AS hit_r05,
        CASE WHEN product_cd_s = 'H' AND amount_band_s = '100-200'     THEN 1 ELSE 0 END AS hit_r06,
        CASE WHEN product_cd_s = 'S' AND amount_band_s = '100-200'     THEN 1 ELSE 0 END AS hit_r07,
        CASE WHEN product_cd_s = 'C' AND amount_band_s = '50-100'      THEN 1 ELSE 0 END AS hit_r08,
        CASE WHEN rel_hour_s = '7'                                     THEN 1 ELSE 0 END AS hit_r09,
        CASE WHEN p_email_group_s = 'outlook.com'                      THEN 1 ELSE 0 END AS hit_r10,
        CASE WHEN email_match_s = '一致' AND device_type_s = 'mobile'  THEN 1 ELSE 0 END AS hit_r11
    FROM base_tx
),
priority_assigned AS (
    -- 按冻结优先级短路分配最高优先级规则 ID、优先级序号及发现期边际 Lift 参考值
    SELECT
        dt,
        transaction_id,
        rel_day,
        block_30d,
        transaction_amt,
        is_fraud,
        daily_tx_cnt,
        CASE
            WHEN hit_r01 = 1 THEN 'R01'
            WHEN hit_r02 = 1 THEN 'R02'
            WHEN hit_r03 = 1 THEN 'R03'
            WHEN hit_r04 = 1 THEN 'R04'
            WHEN hit_r05 = 1 THEN 'R05'
            WHEN hit_r06 = 1 THEN 'R06'
            WHEN hit_r07 = 1 THEN 'R07'
            WHEN hit_r08 = 1 THEN 'R08'
            WHEN hit_r09 = 1 THEN 'R09'
            WHEN hit_r10 = 1 THEN 'R10'
            WHEN hit_r11 = 1 THEN 'R11'
            ELSE NULL
        END AS top_rule_id,
        CASE
            WHEN hit_r01 = 1 THEN 1
            WHEN hit_r02 = 1 THEN 2
            WHEN hit_r03 = 1 THEN 3
            WHEN hit_r04 = 1 THEN 4
            WHEN hit_r05 = 1 THEN 5
            WHEN hit_r06 = 1 THEN 6
            WHEN hit_r07 = 1 THEN 7
            WHEN hit_r08 = 1 THEN 8
            WHEN hit_r09 = 1 THEN 9
            WHEN hit_r10 = 1 THEN 10
            WHEN hit_r11 = 1 THEN 11
            ELSE NULL
        END AS rule_priority,
        CASE
            WHEN hit_r01 = 1 THEN 7.29
            WHEN hit_r02 = 1 THEN 2.16
            WHEN hit_r03 = 1 THEN 3.67
            WHEN hit_r04 = 1 THEN 2.58
            WHEN hit_r05 = 1 THEN 2.67
            WHEN hit_r06 = 1 THEN 2.17
            WHEN hit_r07 = 1 THEN 2.12
            WHEN hit_r08 = 1 THEN 3.43
            WHEN hit_r09 = 1 THEN 2.31
            WHEN hit_r10 = 1 THEN 2.31
            WHEN hit_r11 = 1 THEN 2.65
            ELSE NULL
        END AS rule_lift_ref,
        (hit_r01 + hit_r02 + hit_r03 + hit_r04 + hit_r05 + hit_r06
         + hit_r07 + hit_r08 + hit_r09 + hit_r10 + hit_r11) AS hit_rule_count,
        CONCAT_WS(',',
            CASE WHEN hit_r01 = 1 THEN 'R01' END,
            CASE WHEN hit_r02 = 1 THEN 'R02' END,
            CASE WHEN hit_r03 = 1 THEN 'R03' END,
            CASE WHEN hit_r04 = 1 THEN 'R04' END,
            CASE WHEN hit_r05 = 1 THEN 'R05' END,
            CASE WHEN hit_r06 = 1 THEN 'R06' END,
            CASE WHEN hit_r07 = 1 THEN 'R07' END,
            CASE WHEN hit_r08 = 1 THEN 'R08' END,
            CASE WHEN hit_r09 = 1 THEN 'R09' END,
            CASE WHEN hit_r10 = 1 THEN 'R10' END,
            CASE WHEN hit_r11 = 1 THEN 'R11' END
        ) AS hit_rules
    FROM rule_tagged
),
ranked_queue AS (
    -- 仅对命中至少 1 条规则的交易按日排队截断：
    --   priority ASC -> transaction_amt DESC (NULL 置后，兼容 Hive 1.x/2.x) -> transaction_id ASC
    SELECT
        dt,
        transaction_id,
        rel_day,
        block_30d,
        transaction_amt,
        is_fraud,
        top_rule_id,
        rule_priority,
        rule_lift_ref,
        hit_rule_count,
        hit_rules,
        daily_tx_cnt,
        CAST('${daily_cap_rate}' AS DOUBLE) AS daily_cap_rate,
        CAST(CEIL(daily_tx_cnt * CAST('${daily_cap_rate}' AS DOUBLE)) AS BIGINT) AS daily_cap_slots,
        ROW_NUMBER() OVER (
            PARTITION BY rel_day
            ORDER BY
                rule_priority ASC,
                CASE WHEN transaction_amt IS NULL THEN 1 ELSE 0 END ASC,
                transaction_amt DESC,
                transaction_id ASC
        ) AS queue_position
    FROM priority_assigned
    WHERE rule_priority IS NOT NULL
)
INSERT OVERWRITE TABLE fraud_risk.ads_fraud_review_queue_di PARTITION (dt)
SELECT
    transaction_id,
    rel_day,
    block_30d,
    transaction_amt,
    is_fraud,
    top_rule_id,
    rule_priority,
    rule_lift_ref,
    hit_rule_count,
    hit_rules,
    daily_tx_cnt,
    daily_cap_rate,
    daily_cap_slots,
    queue_position,
    dt
FROM ranked_queue
WHERE queue_position <= daily_cap_slots
ORDER BY rel_day, queue_position;
