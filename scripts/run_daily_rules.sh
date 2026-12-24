#!/usr/bin/env bash
# ==============================================================================
# run_daily_rules.sh
# IEEE-CIS 交易风险监控与规则回测 —— Linux 批处理调度脚本
# 说明: 离线批处理封装脚本，用于定时触发 run_analysis.py 并校验关键风控产物完整性。
#       非真实生产线上拦截链路。
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

DATA_DIR="${PROJECT_ROOT}/data/ieee"
OUTPUT_DIR="${PROJECT_ROOT}/outputs"
LOG_DIR="${PROJECT_ROOT}/logs"
PYTHON_BIN="${PYTHON_BIN:-python3}"
DEMO_MODE=0
VALIDATE_ONLY=0
RUN_ID="$(date -u '+%Y%m%dT%H%M%SZ')_$$"
START_TS="$(date +%s)"

usage() {
    cat <<'EOF'
用法: run_daily_rules.sh [选项]

选项:
  --data-dir DIR       IEEE-CIS 原始数据目录（默认: <repo>/data/ieee）
  --output-dir DIR     聚合结果输出目录（默认: <repo>/outputs）
  --log-dir DIR        批处理日志目录（默认: <repo>/logs）
  --python BIN         Python 解释器路径（默认: python3）
  --demo               使用 --demo 合成交易流运行全链路（输出默认切换至 outputs_demo）
  --validate-only      仅校验现有输出目录中的关键产物，不重跑分析
  -h, --help           显示帮助信息
EOF
}

OUTPUT_EXPLICIT=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --data-dir)
            [[ $# -ge 2 ]] || { echo "ERROR: --data-dir 缺少参数值" >&2; exit 2; }
            DATA_DIR="$2"
            shift 2
            ;;
        --output-dir)
            [[ $# -ge 2 ]] || { echo "ERROR: --output-dir 缺少参数值" >&2; exit 2; }
            OUTPUT_DIR="$2"
            OUTPUT_EXPLICIT=1
            shift 2
            ;;
        --log-dir)
            [[ $# -ge 2 ]] || { echo "ERROR: --log-dir 缺少参数值" >&2; exit 2; }
            LOG_DIR="$2"
            shift 2
            ;;
        --python)
            [[ $# -ge 2 ]] || { echo "ERROR: --python 缺少参数值" >&2; exit 2; }
            PYTHON_BIN="$2"
            shift 2
            ;;
        --demo)
            DEMO_MODE=1
            shift
            ;;
        --validate-only)
            VALIDATE_ONLY=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "ERROR: 未知参数: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

if [[ "${DEMO_MODE}" -eq 1 && "${OUTPUT_EXPLICIT}" -eq 0 ]]; then
    OUTPUT_DIR="${PROJECT_ROOT}/outputs_demo"
fi

mkdir -p "${LOG_DIR}"
LOG_FILE="${LOG_DIR}/run_daily_rules_$(date -u '+%Y%m%d').log"

log_msg() {
    local level="$1"
    shift
    local ts
    ts="$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
    printf '[%s] level=%s run_id=%s %s\n' "${ts}" "${level}" "${RUN_ID}" "$*" | tee -a "${LOG_FILE}"
}

on_exit() {
    local exit_code=$?
    local end_ts elapsed
    end_ts="$(date +%s)"
    elapsed=$((end_ts - START_TS))
    if [[ "${exit_code}" -eq 0 ]]; then
        log_msg "INFO" "status=SUCCESS elapsed_seconds=${elapsed} output_dir=${OUTPUT_DIR}"
    else
        log_msg "ERROR" "status=FAILED exit_code=${exit_code} elapsed_seconds=${elapsed} output_dir=${OUTPUT_DIR}"
    fi
}
trap on_exit EXIT

log_msg "INFO" "status=STARTED mode=$([[ ${VALIDATE_ONLY} -eq 1 ]] && echo validate_only || ([[ ${DEMO_MODE} -eq 1 ]] && echo demo || echo full)) data_dir=${DATA_DIR} output_dir=${OUTPUT_DIR} python=${PYTHON_BIN}"

if ! command -v "${PYTHON_BIN}" >/dev/null 2>&1; then
    log_msg "ERROR" "msg=未找到Python解释器 binary=${PYTHON_BIN}"
    exit 127
fi

if [[ "${VALIDATE_ONLY}" -eq 0 ]]; then
    mkdir -p "${OUTPUT_DIR}"
    CMD=("${PYTHON_BIN}" "${PROJECT_ROOT}/run_analysis.py" "--output-dir" "${OUTPUT_DIR}")
    if [[ "${DEMO_MODE}" -eq 1 ]]; then
        CMD+=("--demo")
    else
        if [[ ! -d "${DATA_DIR}" ]]; then
            log_msg "ERROR" "msg=数据目录不存在 data_dir=${DATA_DIR}"
            exit 1
        fi
        CMD+=("--data-dir" "${DATA_DIR}")
    fi

    log_msg "INFO" "step=run_analysis cmd=\"${CMD[*]}\""
    "${CMD[@]}" 2>&1 | tee -a "${LOG_FILE}"
fi

# ------------------------------------------------------------------------------
# 关键产物完整性校验
# ------------------------------------------------------------------------------
REQUIRED_FILES=(
    "review_rule_policy.json"
    "rule_capacity_comparison.csv"
    "daily_trend.csv"
    "month_mix.csv"
    "loss_pareto.csv"
    "summary.json"
)

for fname in "${REQUIRED_FILES[@]}"; do
    fpath="${OUTPUT_DIR}/${fname}"
    if [[ ! -s "${fpath}" ]]; then
        log_msg "ERROR" "step=validate_artifacts msg=关键产物缺失或为空 file=${fpath}"
        exit 1
    fi
done

log_msg "INFO" "step=validate_policy_and_capacity"
"${PYTHON_BIN}" - "${OUTPUT_DIR}" <<'PY' 2>&1 | tee -a "${LOG_FILE}"
import csv
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
policy = json.loads((out / "review_rule_policy.json").read_text(encoding="utf-8"))
rules = policy.get("rules", [])
if not rules:
    raise SystemExit("ERROR: review_rule_policy.json 中 rules 为空")

with (out / "rule_capacity_comparison.csv").open("r", encoding="utf-8", newline="") as fh:
    rows = list(csv.DictReader(fh))
if not rows:
    raise SystemExit("ERROR: rule_capacity_comparison.csv 无数据行")

required_cols = {"capacity", "n_reviewed", "n_hit", "precision", "recall", "captured_fraud_amount"}
missing_cols = required_cols - set(rows[0].keys())
if missing_cols:
    raise SystemExit(f"ERROR: rule_capacity_comparison.csv 缺少字段: {sorted(missing_cols)}")

caps = [r["capacity"] for r in rows]
print(f"ARTIFACT_CHECK=OK rules={len(rules)} capacities={','.join(caps)} capacity_rows={len(rows)}")
PY

log_msg "INFO" "step=complete verified_files=${#REQUIRED_FILES[@]}"
