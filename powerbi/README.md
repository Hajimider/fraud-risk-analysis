# Power BI 最低成本直连包（`powerbi/`）

直接复用项目已生成的脱敏 ADS 汇总表（`outputs/*.csv`，均不含 `TransactionID`），无需部署数据库或额外 ETL，5 分钟即可在 Power BI Desktop 复现双视角高管看板。

> **口径提示**：所有数值来自 IEEE-CIS 公开训练集离线回测与统计归因，仅用于历史风险观察与策略评估，不代表真实线上拦截效果。

## 看板双页架构设计

### 页 1：交易风险监控与 Kitagawa 归因下钻（数分监控视角）
- **顶部 KPI 卡片（4 张）**：`[Total Transactions]`（590,540）、`[Overall Fraud Rate]`（3.50% / 349.90 bp）、`[Total Fraud Amount Approx]`（$3,083,844.86）、`[Laney Anomaly Days]`（25 天）。
- **左上折线图（日度趋势 + 三控制限对照）**：X 轴 `daily_trend[rel_day]`，Y 轴 `daily_trend[rate]`、`daily_trend[rolling7]`、`daily_trend[upper]`、`daily_trend[classic_upper]`、`daily_trend[rolling_upper]`；配合 `anomaly_days` 气泡高亮超限日（最高第 59 天 6.99%）。
- **右上瀑布图（完整块 Kitagawa 归因）**：展示 Block 0（2.53%）→ Block 5（3.42%）净增 +88.70 bp 的拆解：`[Kitagawa Structure Effect (bp)]`（-50.59 bp）+ `[Kitagawa Rate Effect (bp)]`（+139.29 bp）；切片器筛选 `month_mix[is_complete] = TRUE` 并支持查看相邻块 `transition_structure_effect` / `transition_rate_effect`。
- **左下组合图（损失帕累托）**：X 轴 `ProductCD` + `card6` + `amount_band`，柱状 `loss_pareto[loss]`，折线 `loss_pareto[cum_loss_share]`，副卡展示 `[Pareto Top16 Loss Share]`（81.28%）。
- **右下矩阵（混杂分层下钻）**：使用 `product_stratified_check` 切换 `product_stratum`（总体 / W / 非 W）对比 `addr_missing`、`email_match`、`dist_missing` 的表观与层内 Lift，辅助关联表展示 `dimension_associations[cramers_v]`。

### 页 2：规则回测与日审核容量权衡（风控策略视角）
- **顶部容量切片器**：单选 `rule_capacity_comparison[capacity]`（`0.02` / `0.03` / `0.05`）。
- **顶部 KPI 卡片（4 张）**：`[Review Precision (By Cap)]`（13.29% / 13.14% / 12.87%）、`[Review Recall (By Cap)]`（7.78% / 11.51% / 18.74%）、`[Captured Fraud Amount (By Cap)]`（$109.6k / $144.8k / $182.2k）、`[Lift vs Random Baseline (By Cap)]`（3.74×–3.86×）。
- **左图（容量权衡簇状柱/折线图）**：横轴 `rule_capacity_comparison[capacity]`，对比 `precision`、`recall`、`amount_coverage`、`normal_interference` 与 `n_reviewed / n_hit`。
- **右上散点图（36 条单规则跨期衰减）**：基于 `rule_set_backtest`，X 轴 `precision_discovery`，Y 轴 `precision_test`，气泡大小 `n_test`，快速识别回测掉点规则（如 `S|100-200`、`H|200-500`）。
- **下方明细表（冻结 11 条优先级规则队列）**：来自 `rule_queue_selected`，展示 `priority`、`dimension`、`value`、`lift_incremental_discovery`、`n_test_2pct` / `precision_test_2pct` / `n_test_5pct` / `precision_test_5pct`。

## 5 分钟 Power BI Desktop 复现步骤

1. **打开 Power Query 编辑器**：新建空白 `.pbix` → 顶部「转换数据」→「新建源」→「空查询」→「高级编辑器」。
2. **粘贴并配置路径**：复制 [`power_query_m.pq`](power_query_m.pq) 全文粘贴进去，将 `OutputsFolder` 改为本机 `fraud-risk-analysis\outputs` 绝对路径，确定后点击返回结果记录中的每张表（右键「作为新查询引用」），保留表名与 CSV 文件名一致（如 `daily_trend`、`loss_pareto`、`month_mix` 等）。
3. **关闭并应用**：确保日期/逻辑/数值列类型自动应用无报错。
4. **粘贴 DAX 度量值**：在模型视图新建度量值表（如 `_Measures`），逐条粘贴 [`measures.dax`](measures.dax) 中的 10 个核心度量值并设置百分比 / 货币 / `bp` 格式。
5. **搭建双页可视化**：按上述「页 1 / 页 2」布局拖入折线图、瀑布图、帕累托组合图与散点图，保存为 `fraud_risk_monitor.pbix`。
   - 注：仓库内不提交二进制 `.pbix` 文件，保持 Git 仓库轻量化与可审阅性。
