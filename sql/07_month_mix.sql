-- 业务问题：30 天分块产品结构排序如何？
-- 输入表：transactions；输出列：block_30d, ProductCD, n, frauds, fraud_rate, mix_rank
WITH g AS (SELECT block_30d,ProductCD,COUNT(*) n,SUM(isFraud) frauds,1.0*SUM(isFraud)/COUNT(*) fraud_rate FROM transactions GROUP BY block_30d,ProductCD) SELECT *,RANK() OVER(PARTITION BY block_30d ORDER BY n DESC) mix_rank FROM g;
