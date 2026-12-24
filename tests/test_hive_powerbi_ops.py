import csv
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HIVE_DIR = ROOT / "sql" / "hive"
POWERBI_DIR = ROOT / "powerbi"
SCRIPTS_DIR = ROOT / "scripts"
OUTPUTS_DIR = ROOT / "outputs"

EXPECTED_HIVE_FILES = [
    "00_ddl_ods_dwd_ads.hql",
    "01_kpi_overview.hql",
    "02_daily_trend.hql",
    "03_dimension_breakdown.hql",
    "04_amount_band.hql",
    "05_email_device.hql",
    "06_loss_pareto.hql",
    "07_month_mix.hql",
    "08_review_rule_scoring.hql",
    "README.md",
]


def _strip_sql_comments(text: str) -> str:
    return re.sub(r"--[^\n]*", "", text)


def _strip_dax_comments(text: str) -> str:
    return re.sub(r"--[^\n]*", "", text)


def _csv_headers(csv_path: Path) -> set[str]:
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        return set(next(reader))


def test_hive_files_exist_and_ddl_partitioned_orc():
    for fname in EXPECTED_HIVE_FILES:
        path = HIVE_DIR / fname
        assert path.is_file(), f"缺少 Hive 文件: {path}"
        assert path.stat().st_size > 0, f"Hive 文件为空: {path}"

    ddl = _strip_sql_comments((HIVE_DIR / "00_ddl_ods_dwd_ads.hql").read_text(encoding="utf-8"))
    assert "PARTITIONED BY (dt STRING" in ddl
    assert "STORED AS ORC" in ddl
    for table in (
        "ods_ieee_transaction_di",
        "dwd_fraud_tx_detail_di",
        "ads_fraud_daily_monitor_di",
        "ads_fraud_review_queue_di",
    ):
        assert table in ddl, f"DDL 缺少表定义: {table}"


def test_hive_queries_partition_pruning_and_no_postgres_syntax():
    query_files = [name for name in EXPECTED_HIVE_FILES if name.endswith(".hql") and not name.startswith("00_")]
    for fname in query_files:
        raw = (HIVE_DIR / fname).read_text(encoding="utf-8")
        sql_code = _strip_sql_comments(raw)

        # 分区裁剪检查
        assert re.search(r"WHERE\s+dt\s+BETWEEN\s+'\$\{start_dt\}'\s+AND\s+'\$\{end_dt\}'", sql_code, re.IGNORECASE), (
            f"{fname} 缺少 dt 分区裁剪条件"
        )

        # 禁用非 Hive（PostgreSQL/遗留方言）专属语法
        assert not re.search(r"\bAS\s+TEXT\b", sql_code, re.IGNORECASE), f"{fname} 含非 Hive AS TEXT 语法"
        assert ":capacity_percent" not in sql_code, f"{fname} 含非 Hive 参数占位符 :capacity_percent"
        assert "%(capacity_percent)s" not in sql_code, f"{fname} 含 psycopg2 参数占位符 %(capacity_percent)s"
        assert "::DOUBLE PRECISION" not in sql_code.upper(), f"{fname} 含 PostgreSQL ::DOUBLE PRECISION 语法"
        assert not re.search(r"\(\s*\w+\s+IS\s+NULL\s*\)\s*,", sql_code, re.IGNORECASE), (
            f"{fname} 含布尔隐式转整数排序语法"
        )
        assert not re.search(r'"(ProductCD|amount_band|rel_hour|p_email_group|email_match|DeviceType)"', sql_code), (
            f"{fname} 含双引号标识符"
        )


def test_hive_rule_scoring_matches_frozen_policy():
    policy_path = OUTPUTS_DIR / "review_rule_policy.json"
    if not policy_path.is_file():
        pytest.skip("outputs/review_rule_policy.json 不存在，跳过规则一致性校验")

    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    rules = policy["rules"]
    assert len(rules) > 0

    hql_code = _strip_sql_comments((HIVE_DIR / "08_review_rule_scoring.hql").read_text(encoding="utf-8"))
    assert "${daily_cap_rate}" in hql_code
    assert re.search(r"ROW_NUMBER\s*\(\s*\)\s+OVER\s*\(", hql_code, re.IGNORECASE)

    found_ids = sorted(set(re.findall(r"'(R\d{2})'", hql_code)))
    expected_ids = [f"R{int(rule['priority']):02d}" for rule in rules]
    assert found_ids == sorted(expected_ids), f"规则 ID 不一致: actual={found_ids}, expected={expected_ids}"

    for rule in rules:
        rid = f"R{int(rule['priority']):02d}"
        hit_col = f"hit_{rid.lower()}"
        assert hit_col in hql_code, f"缺少规则打标列: {hit_col}"
        match = re.search(rf"CASE\s+WHEN\s+(.+?)\s+THEN\s+1\s+ELSE\s+0\s+END\s+AS\s+{hit_col}\b", hql_code)
        assert match, f"无法解析规则表达式: {hit_col}"
        expr = match.group(1)
        for cond in rule["conditions"]:
            val = str(cond["value"])
            assert f"'{val}'" in expr, f"规则 {rid} 缺少条件值 '{val}': {expr}"


def test_powerbi_pq_and_dax_align_with_outputs_csv():
    if not OUTPUTS_DIR.is_dir():
        pytest.skip("outputs/ 目录不存在，跳过 Power BI 列名对齐校验")

    pq_text = (POWERBI_DIR / "power_query_m.pq").read_text(encoding="utf-8")
    assert "OutputsFolder" in pq_text

    # 校验每个 LoadAdsCsv("xxx.csv", { ... }) 的文件名和列名
    load_pattern = re.compile(r'LoadAdsCsv\(\s*"([^"]+\.csv)"\s*,\s*\{(.*?)\}\s*\)', re.DOTALL)
    matches = load_pattern.findall(pq_text)
    assert len(matches) >= 8, f"Power Query M 加载表数量过少: {len(matches)}"

    loaded_tables: dict[str, set[str]] = {}
    for csv_name, type_block in matches:
        csv_path = OUTPUTS_DIR / csv_name
        assert csv_path.is_file(), f"Power Query M 引用的 CSV 不存在: {csv_name}"
        headers = _csv_headers(csv_path)
        pq_cols = re.findall(r'\{\s*"([^"]+)"\s*,', type_block)
        missing_in_csv = set(pq_cols) - headers
        assert not missing_in_csv, f"{csv_name} 缺少 Power Query M 定义的列: {sorted(missing_in_csv)}"
        table_name = csv_name[:-4]
        loaded_tables[table_name] = headers

    # 校验 measures.dax 中引用的所有表名和列名
    dax_code = _strip_dax_comments((POWERBI_DIR / "measures.dax").read_text(encoding="utf-8"))
    refs = re.findall(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\[([^\]]+)\]", dax_code)
    assert len(refs) >= 10, "DAX 度量值应引用真实表字段"
    for table_name, col_name in refs:
        assert table_name in loaded_tables, f"DAX 引用了未在 Power Query 中加载的表: {table_name}"
        assert col_name in loaded_tables[table_name], f"DAX 引用了不存在的列: {table_name}[{col_name}]"


def test_scripts_lf_and_safety_flags():
    sh_path = SCRIPTS_DIR / "run_daily_rules.sh"
    cron_path = SCRIPTS_DIR / "crontab.example"
    assert sh_path.is_file()
    assert cron_path.is_file()

    sh_bytes = sh_path.read_bytes()
    assert b"\r\n" not in sh_bytes, "run_daily_rules.sh 必须使用 LF 换行符"
    sh_text = sh_bytes.decode("utf-8")
    assert sh_text.startswith("#!/usr/bin/env bash\n")
    assert "set -euo pipefail" in sh_text
    for flag in ("--data-dir", "--output-dir", "--log-dir", "--validate-only", "--demo"):
        assert flag in sh_text, f"run_daily_rules.sh 缺少参数: {flag}"
    for artifact in ("review_rule_policy.json", "rule_capacity_comparison.csv"):
        assert artifact in sh_text, f"run_daily_rules.sh 缺少产物校验: {artifact}"

    cron_bytes = cron_path.read_bytes()
    assert b"\r\n" not in cron_bytes, "crontab.example 必须使用 LF 换行符"
    assert "run_daily_rules.sh" in cron_bytes.decode("utf-8")
