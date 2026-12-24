// =============================================================================
// power_query_m.pq
// IEEE-CIS 交易风险监控与规则回测 —— 参数化 Power Query M 脚本
// 使用方式: 仅需修改 OutputsFolder 参数路径，即可批量加载全部脱敏 ADS CSV
// 注意: 所有 CSV 均不含 TransactionID，可直接对接 Power BI Desktop / Service
// =============================================================================

// -----------------------------------------------------------------------------
// 0. 全局路径参数（在 Power BI「管理参数」中创建同名文本参数 OutputsFolder）
//    示例: "D:\...\fraud-risk-analysis\outputs"
// -----------------------------------------------------------------------------
let
    OutputsFolder = "C:\path\to\fraud-risk-analysis\outputs",

    // 通用 CSV 加载函数：统一 UTF-8 编码、首行提升标题、兼容 Windows/POSIX 分隔符
    LoadAdsCsv = (fileName as text, optional typeMap as list) as table =>
        let
            cleanFolder = Text.TrimEnd(OutputsFolder, {"\", "/"}),
            fullPath    = cleanFolder & "\" & fileName,
            rawBinary   = File.Contents(fullPath),
            rawTable    = Csv.Document(rawBinary, [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
            promoted    = Table.PromoteHeaders(rawTable, [PromoteAllScalars = true]),
            typed       = if typeMap <> null then Table.TransformColumnTypes(promoted, typeMap, "en-US") else promoted
        in
            typed,

    // -------------------------------------------------------------------------
    // 1. 日度交易风险监控表: daily_trend.csv
    // -------------------------------------------------------------------------
    daily_trend = LoadAdsCsv("daily_trend.csv", {
        {"rel_day", Int64.Type},
        {"n", Int64.Type},
        {"frauds", Int64.Type},
        {"rate", type number},
        {"fraud_amount", type number},
        {"rolling7", type number},
        {"in_baseline", type logical},
        {"baseline_rate", type number},
        {"sigma_z", type number},
        {"rolling_sigma_z", type number},
        {"lower", type number},
        {"upper", type number},
        {"classic_lower", type number},
        {"classic_upper", type number},
        {"rolling_baseline_rate", type number},
        {"rolling_lower", type number},
        {"rolling_upper", type number},
        {"anomaly", type logical},
        {"classic_anomaly", type logical},
        {"rolling_anomaly", type logical}
    }),

    // -------------------------------------------------------------------------
    // 2. 过离散校正超限异常日明细: anomaly_days.csv
    // -------------------------------------------------------------------------
    anomaly_days = LoadAdsCsv("anomaly_days.csv", {
        {"rel_day", Int64.Type},
        {"n", Int64.Type},
        {"frauds", Int64.Type},
        {"rate", type number},
        {"fraud_amount", type number},
        {"rolling7", type number},
        {"in_baseline", type logical},
        {"baseline_rate", type number},
        {"sigma_z", type number},
        {"rolling_sigma_z", type number},
        {"lower", type number},
        {"upper", type number},
        {"classic_lower", type number},
        {"classic_upper", type number},
        {"rolling_baseline_rate", type number},
        {"rolling_lower", type number},
        {"rolling_upper", type number},
        {"anomaly", type logical},
        {"classic_anomaly", type logical},
        {"rolling_anomaly", type logical}
    }),

    // -------------------------------------------------------------------------
    // 3. 11 维风险拆解表: dimension_breakdown.csv
    // -------------------------------------------------------------------------
    dimension_breakdown = LoadAdsCsv("dimension_breakdown.csv", {
        {"dimension", type text},
        {"segment", type text},
        {"n", Int64.Type},
        {"frauds", Int64.Type},
        {"fraud_amount", type number},
        {"rate", type number},
        {"ci95_lower", type number},
        {"ci95_upper", type number},
        {"lift", type number},
        {"loss_share", type number},
        {"p_value", type number},
        {"phi", type number},
        {"sparse_expected", type logical},
        {"p_adj_fdr", type number}
    }),

    // -------------------------------------------------------------------------
    // 4. 11 维效应量汇总表: dimension_associations.csv
    // -------------------------------------------------------------------------
    dimension_associations = LoadAdsCsv("dimension_associations.csv", {
        {"dimension", type text},
        {"groups", Int64.Type},
        {"p_value", type number},
        {"cramers_v", type number},
        {"sparse_expected", type logical},
        {"p_adj_fdr", type number}
    }),

    // -------------------------------------------------------------------------
    // 5. 产品分层混杂检查表 (W / 非 W): product_stratified_check.csv
    // -------------------------------------------------------------------------
    product_stratified_check = LoadAdsCsv("product_stratified_check.csv", {
        {"product_stratum", type text},
        {"dimension", type text},
        {"segment", type text},
        {"n", Int64.Type},
        {"frauds", Int64.Type},
        {"fraud_amount", type number},
        {"rate", type number},
        {"ci95_lower", type number},
        {"ci95_upper", type number},
        {"lift", type number},
        {"loss_share", type number},
        {"p_value", type number},
        {"phi", type number},
        {"sparse_expected", type logical},
        {"n_stratum", Int64.Type},
        {"segment_share", type number},
        {"stratum_rate", type number}
    }),

    // -------------------------------------------------------------------------
    // 6. 欺诈金额帕累托组合表: loss_pareto.csv
    // -------------------------------------------------------------------------
    loss_pareto = LoadAdsCsv("loss_pareto.csv", {
        {"ProductCD", type text},
        {"card6", type text},
        {"amount_band", type text},
        {"n", Int64.Type},
        {"loss", type number},
        {"cum_loss_share", type number},
        {"cum_transaction_share", type number}
    }),

    // -------------------------------------------------------------------------
    // 7. 30 天时间块与 Kitagawa 拆解基础表: month_mix.csv
    // -------------------------------------------------------------------------
    month_mix = LoadAdsCsv("month_mix.csv", {
        {"block_30d", Int64.Type},
        {"ProductCD", type text},
        {"n", Int64.Type},
        {"frauds", Int64.Type},
        {"fraud_rate", type number},
        {"fraud_amount", type number},
        {"mix_rank", Int64.Type},
        {"block_transactions", Int64.Type},
        {"days", Int64.Type},
        {"block_fraud_rate", type number},
        {"is_complete", type logical},
        {"previous_complete_block", Int64.Type},
        {"transition_total_change", type number},
        {"transition_structure_effect", type number},
        {"transition_rate_effect", type number},
        {"product_structure_effect", type number},
        {"product_rate_effect", type number}
    }),

    // -------------------------------------------------------------------------
    // 8. 按日人工审核容量回测对比表 (2%/3%/5%): rule_capacity_comparison.csv
    // -------------------------------------------------------------------------
    rule_capacity_comparison = LoadAdsCsv("rule_capacity_comparison.csv", {
        {"capacity", type number},
        {"rules_selected", Int64.Type},
        {"n_reviewed", Int64.Type},
        {"n_hit", Int64.Type},
        {"capacity_slots", Int64.Type},
        {"review_days", Int64.Type},
        {"fraud_count", Int64.Type},
        {"precision", type number},
        {"recall", type number},
        {"captured_fraud_amount", type number},
        {"amount_coverage", type number},
        {"normal_interference", type number},
        {"random_expected_frauds", type number},
        {"random_expected_amount_share", type number},
        {"test_fraud_transactions", Int64.Type}
    }),

    // -------------------------------------------------------------------------
    // 9. 单规则跨期回测表 (36 条候选衰减分析): rule_set_backtest.csv
    // -------------------------------------------------------------------------
    rule_set_backtest = LoadAdsCsv("rule_set_backtest.csv", {
        {"dimension", type text},
        {"value", type text},
        {"n_discovery", Int64.Type},
        {"precision_discovery", type number},
        {"lift_discovery", type number},
        {"fraud_amount_discovery", type number},
        {"n_test", Int64.Type},
        {"hit_rate", type number},
        {"precision_test", type number},
        {"recall_test", type number},
        {"amount_coverage", type number},
        {"normal_interference", type number}
    }),

    // -------------------------------------------------------------------------
    // 10. 冻结 11 条优先级规则队列表: rule_queue_selected.csv
    // -------------------------------------------------------------------------
    rule_queue_selected = LoadAdsCsv("rule_queue_selected.csv", {
        {"priority", Int64.Type},
        {"dimension", type text},
        {"value", type text},
        {"n_discovery", Int64.Type},
        {"precision_discovery", type number},
        {"lift_discovery", type number},
        {"fraud_amount_discovery", type number},
        {"n_incremental_discovery", Int64.Type},
        {"frauds_incremental_discovery", Int64.Type},
        {"precision_incremental_discovery", type number},
        {"lift_incremental_discovery", type number},
        {"fraud_amount_incremental_discovery", type number},
        {"n_test_uncapped", Int64.Type},
        {"precision_test_uncapped", type number},
        {"recall_contribution_uncapped", type number},
        {"amount_coverage_uncapped", type number},
        {"n_test_2pct", Int64.Type},
        {"precision_test_2pct", type number},
        {"recall_contribution_2pct", type number},
        {"amount_coverage_2pct", type number},
        {"n_test_3pct", Int64.Type},
        {"precision_test_3pct", type number},
        {"recall_contribution_3pct", type number},
        {"amount_coverage_3pct", type number},
        {"n_test_5pct", Int64.Type},
        {"precision_test_5pct", type number},
        {"recall_contribution_5pct", type number},
        {"amount_coverage_5pct", type number}
    }),

    // 返回记录集合（在 Power BI 中可将每一项右键「作为新查询引用」生成独立数据表）
    AdsTables = [
        daily_trend              = daily_trend,
        anomaly_days             = anomaly_days,
        dimension_breakdown      = dimension_breakdown,
        dimension_associations   = dimension_associations,
        product_stratified_check = product_stratified_check,
        loss_pareto              = loss_pareto,
        month_mix                = month_mix,
        rule_capacity_comparison = rule_capacity_comparison,
        rule_set_backtest        = rule_set_backtest,
        rule_queue_selected      = rule_queue_selected
    ]
in
    AdsTables
