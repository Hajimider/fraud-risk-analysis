-- 业务问题：欺诈金额集中在哪些产品、卡类型与金额段？
-- 输入表：transactions；输出列：ProductCD, card6, amount_band, n, loss, cumulative_loss_share
WITH g AS (SELECT ProductCD,card6,amount_band,COUNT(*) n,SUM(fraud_amount) loss FROM transactions GROUP BY ProductCD,card6,amount_band) SELECT *,1.0*SUM(loss) OVER(ORDER BY loss DESC ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)/SUM(loss) OVER() cumulative_loss_share FROM g ORDER BY loss DESC;
