-- =============================================================================
-- 00_ddl_ods_dwd_ads.hql
-- IEEE-CIS 交易风险监控与规则回测 —— Hive 分区表 DDL（ODS / DWD / ADS）
-- 存储格式：ORC + SNAPPY 压缩（列式存储，支持 predicate pushdown 与分区裁剪）
-- 执行说明：仅作数仓迁移脚本与离线口径映射，非真实生产拦截链路
-- =============================================================================

CREATE DATABASE IF NOT EXISTS fraud_risk
COMMENT 'IEEE-CIS 交易风险监控、归因分析与规则回测数仓';

USE fraud_risk;

-- -----------------------------------------------------------------------------
-- 1. ODS 层：原始交易宽表（裁剪自 train_transaction.csv + train_identity.csv 15 列）
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ods_ieee_transaction_di (
    transaction_id  BIGINT      COMMENT '交易唯一标识 (源: TransactionID，仅明细层保留，严禁流出 ADS 脱敏报表)',
    is_fraud        TINYINT     COMMENT '欺诈标签 (源: isFraud, 0=正常, 1=欺诈)',
    transaction_dt  BIGINT      COMMENT '相对秒数 (源: TransactionDT, 跨度 182 天, 时区未知)',
    transaction_amt DOUBLE      COMMENT '交易金额 (源: TransactionAmt, 欺诈金额求和作敞口近似)',
    product_cd      STRING      COMMENT '产品线代码 (源: ProductCD: W/C/H/R/S)',
    card4           STRING      COMMENT '卡组织 (源: card4)',
    card6           STRING      COMMENT '卡类型 (源: card6: credit/debit 等)',
    addr1           STRING      COMMENT '账单地址编码 (源: addr1)',
    dist1           DOUBLE      COMMENT '交易距离 (源: dist1)',
    p_emaildomain   STRING      COMMENT '付款方邮箱域名 (源: P_emaildomain)',
    r_emaildomain   STRING      COMMENT '收款方邮箱域名 (源: R_emaildomain)',
    device_type     STRING      COMMENT '设备类型 (源: DeviceType: desktop/mobile)',
    device_info     STRING      COMMENT '设备信息 (源: DeviceInfo)',
    id_30           STRING      COMMENT '操作系统信息 (源: id_30)',
    id_31           STRING      COMMENT '浏览器信息 (源: id_31)'
)
COMMENT 'ODS层-IEEE-CIS交易与身份左连接明细表（按相对日/调度批次分区）'
PARTITIONED BY (dt STRING COMMENT '业务分区日期 yyyy-MM-dd（离线演示可映射相对日基准）')
STORED AS ORC
TBLPROPERTIES (
    'orc.compress' = 'SNAPPY',
    'transactional' = 'false'
);

-- -----------------------------------------------------------------------------
-- 2. DWD 层：风险派生特征明细表（严格对齐 fraud_da/transform.py 派生口径）
--    防泄漏说明：p_email_group / r_email_group 的 Top 10 域名词表仅在发现期 Block 0-3 拟合
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dwd_fraud_tx_detail_di (
    transaction_id  BIGINT      COMMENT '交易唯一标识 (TransactionID)',
    is_fraud        TINYINT     COMMENT '欺诈标签 (isFraud)',
    transaction_dt  BIGINT      COMMENT '相对秒数 (TransactionDT)',
    transaction_amt DOUBLE      COMMENT '交易金额 (TransactionAmt)',
    fraud_amount    DOUBLE      COMMENT '欺诈敞口近似额 (is_fraud=1 时取 COALESCE(transaction_amt, 0))',
    product_cd      STRING      COMMENT '产品线代码 (ProductCD)',
    card4           STRING      COMMENT '卡组织 (card4)',
    card6           STRING      COMMENT '卡类型 (card6)',
    addr1           STRING      COMMENT '账单地址编码 (addr1)',
    dist1           DOUBLE      COMMENT '交易距离 (dist1)',
    p_emaildomain   STRING      COMMENT '付款方原始邮箱域名',
    r_emaildomain   STRING      COMMENT '收款方原始邮箱域名',
    device_type     STRING      COMMENT '设备类型 (DeviceType)',
    device_info     STRING      COMMENT '设备信息 (DeviceInfo)',
    id_30           STRING      COMMENT '操作系统原始字段 (id_30)',
    id_31           STRING      COMMENT '浏览器原始字段 (id_31)',
    rel_day         INT         COMMENT '相对交易日 = FLOOR(transaction_dt / 86400)',
    rel_hour        INT         COMMENT '相对小时 = FLOOR(transaction_dt / 3600) % 24 (时区未知)',
    block_30d       INT         COMMENT '30天时间块索引 (0-5为完整块, 6为2天尾块)',
    amount_band     STRING      COMMENT '金额分箱: <25/25-50/50-100/100-200/200-500/500-1000/>=1000/缺失',
    p_email_group   STRING      COMMENT '付款邮箱Top10归并组 (发现期Block 0-3拟合, 其余为其他/缺失)',
    r_email_group   STRING      COMMENT '收款邮箱Top10归并组 (发现期Block 0-3拟合, 其余为其他/缺失)',
    email_match     STRING      COMMENT '双邮箱一致性: 一致/不一致/缺失',
    os_group        STRING      COMMENT '操作系统归并组: Windows/iOS/Android/Mac/其他/缺失',
    browser_group   STRING      COMMENT '浏览器归并组: Chrome/Safari/Firefox/IE/其他/缺失',
    addr_missing    TINYINT     COMMENT '地址缺失标记 (1=缺失, 0=非缺失)',
    dist_missing    TINYINT     COMMENT '距离缺失标记 (1=缺失, 0=非缺失)'
)
COMMENT 'DWD层-交易风险派生特征宽表'
PARTITIONED BY (dt STRING COMMENT '业务分区日期 yyyy-MM-dd')
STORED AS ORC
TBLPROPERTIES (
    'orc.compress' = 'SNAPPY'
);

-- -----------------------------------------------------------------------------
-- 3. ADS 层：日度交易风险监控汇总表（对应 outputs/daily_trend.csv）
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ads_fraud_daily_monitor_di (
    rel_day                 INT     COMMENT '相对交易日',
    transactions            BIGINT  COMMENT '当日总交易笔数',
    frauds                  BIGINT  COMMENT '当日欺诈笔数',
    fraud_rate              DOUBLE  COMMENT '当日笔数欺诈率',
    fraud_amount            DOUBLE  COMMENT '当日欺诈金额近似',
    rolling_7d_rate         DOUBLE  COMMENT '7日滚动平均欺诈率',
    rolling_30d_rate        DOUBLE  COMMENT '30日滚动平均欺诈率 (含当日)',
    prev_30d_baseline_rate  DOUBLE  COMMENT '前30日滑动加权基线欺诈率 (不含当日, 防自泄漏)',
    rolling_30d_tx_cnt      BIGINT  COMMENT '前30日滑动累计交易笔数 (不含当日)'
)
COMMENT 'ADS层-日度交易风险监控汇总指标表（不含 TransactionID）'
PARTITIONED BY (dt STRING COMMENT '业务分区日期 yyyy-MM-dd')
STORED AS ORC
TBLPROPERTIES (
    'orc.compress' = 'SNAPPY'
);

-- -----------------------------------------------------------------------------
-- 4. ADS 层：按日人工审核队列结果表（严格对齐 outputs/review_rule_policy.json）
--    注意：含 transaction_id 供内部复核派单使用，对外展示层须脱敏聚合
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ads_fraud_review_queue_di (
    transaction_id   BIGINT  COMMENT '待审核交易唯一标识 (TransactionID)',
    rel_day          INT     COMMENT '相对交易日',
    block_30d        INT     COMMENT '30天时间块索引',
    transaction_amt  DOUBLE  COMMENT '交易金额 (用于同优先级降序排序)',
    is_fraud         TINYINT COMMENT '离线回测标签 (仅离线评估回填, 线上实时派单为空)',
    top_rule_id      STRING  COMMENT '最高优先级命中规则ID (R01-R11)',
    rule_priority    INT     COMMENT '规则优先级 (1-11, 数值越小越优先)',
    rule_lift_ref    DOUBLE  COMMENT '发现期(Block 0-3)边际Lift参考值',
    hit_rule_count   INT     COMMENT '该笔交易命中的冻结规则总数',
    hit_rules        STRING  COMMENT '命中的全部规则ID列表 (逗号分隔)',
    daily_tx_cnt     BIGINT  COMMENT '当日总交易笔数',
    daily_cap_rate   DOUBLE  COMMENT '参数化日人工审核容量比例 (如 0.02/0.03/0.05)',
    daily_cap_slots  BIGINT  COMMENT '当日可审核上限 CEIL(daily_tx_cnt * daily_cap_rate)',
    queue_position   BIGINT  COMMENT '当日队列排序位次 (ROW_NUMBER 从 1 开始)'
)
COMMENT 'ADS层-按日人工审核容量截断后的高危交易复核队列（离线回测模拟）'
PARTITIONED BY (dt STRING COMMENT '业务分区日期 yyyy-MM-dd')
STORED AS ORC
TBLPROPERTIES (
    'orc.compress' = 'SNAPPY'
);

-- -----------------------------------------------------------------------------
-- 5. ADS 层：30天完整块 Kitagawa 拆解基础表（对应 outputs/month_mix.csv）
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ads_fraud_month_mix_di (
    block_30d               INT     COMMENT '30天时间块索引',
    product_cd              STRING  COMMENT '产品线代码 (缺失归并为 缺失)',
    n                       BIGINT  COMMENT '块内该产品交易笔数',
    frauds                  BIGINT  COMMENT '块内该产品欺诈笔数',
    fraud_rate              DOUBLE  COMMENT '块内该产品欺诈率',
    fraud_amount            DOUBLE  COMMENT '块内该产品欺诈金额近似',
    mix_rank                INT     COMMENT '块内交易量排名',
    block_transactions      BIGINT  COMMENT '块内总交易笔数',
    block_fraud_rate        DOUBLE  COMMENT '块内整体欺诈率',
    weight_w                DOUBLE  COMMENT '产品交易量份额 w = n / block_transactions',
    prev_block_30d          INT     COMMENT '上一完整30天块索引',
    kitagawa_structure_bp   DOUBLE  COMMENT '对称Kitagawa结构效应贡献 (bp)',
    kitagawa_rate_bp        DOUBLE  COMMENT '对称Kitagawa组内费率效应贡献 (bp)'
)
COMMENT 'ADS层-30天时间块产品结构与Kitagawa拆解基础表（不含 TransactionID）'
PARTITIONED BY (dt STRING COMMENT '业务分区日期 yyyy-MM-dd')
STORED AS ORC
TBLPROPERTIES (
    'orc.compress' = 'SNAPPY'
);
