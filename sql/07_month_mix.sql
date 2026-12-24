-- 30 天时间块和产品线的风险结构（PostgreSQL）
WITH grouped AS (
    SELECT
        block_30d,
        COALESCE("ProductCD", '缺失') AS "ProductCD",
        COUNT(*) AS n,
        SUM("isFraud")::BIGINT AS frauds,
        SUM(fraud_amount::NUMERIC)::DOUBLE PRECISION AS fraud_amount
    FROM transactions
    GROUP BY block_30d, COALESCE("ProductCD", '缺失')
),
ranked AS (
    SELECT
        *,
        RANK() OVER (PARTITION BY block_30d ORDER BY n DESC NULLS LAST) AS mix_rank
    FROM grouped
)
SELECT
    block_30d,
    "ProductCD",
    n,
    frauds,
    frauds::DOUBLE PRECISION / NULLIF(n, 0) AS fraud_rate,
    fraud_amount,
    mix_rank
FROM ranked
ORDER BY block_30d ASC NULLS LAST, mix_rank ASC, "ProductCD" COLLATE "C" ASC NULLS LAST;
