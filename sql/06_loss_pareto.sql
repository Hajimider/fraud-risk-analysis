-- 交叉分组近似损失及累计金额占比
WITH grouped AS (
    SELECT
        ProductCD,
        card6,
        amount_band,
        COUNT(*) AS n,
        SUM(fraud_amount) AS loss
    FROM transactions
    GROUP BY ProductCD, card6, amount_band
),
ranked AS (
    SELECT
        *,
        SUM(loss) OVER (
            ORDER BY
                loss DESC,
                (ProductCD IS NULL), ProductCD,
                (card6 IS NULL), card6,
                (amount_band IS NULL), amount_band
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS cumulative_loss
    FROM grouped
)
SELECT
    ProductCD,
    card6,
    amount_band,
    n,
    loss,
    1.0 * cumulative_loss / NULLIF(SUM(loss) OVER (), 0) AS cumulative_loss_share,
    1.0 * SUM(n) OVER (
        ORDER BY
            loss DESC,
            (ProductCD IS NULL), ProductCD,
            (card6 IS NULL), card6,
            (amount_band IS NULL), amount_band
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) / NULLIF(SUM(n) OVER (), 0) AS cumulative_transaction_share
FROM ranked
ORDER BY
    loss DESC,
    (ProductCD IS NULL), ProductCD,
    (card6 IS NULL), card6,
    (amount_band IS NULL), amount_band;
