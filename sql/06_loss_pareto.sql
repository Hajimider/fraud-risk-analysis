-- 交叉分组近似损失及累计金额占比（PostgreSQL）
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
