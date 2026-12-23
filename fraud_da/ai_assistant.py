"""Constrained AI explanations over the dashboard's aggregated, de-identified data."""

import json
import os
from http.client import HTTPException
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
SYSTEM_PROMPT = (
    "你是一位资深支付风险分析师，正在向同事简明汇报。只根据用户提供的脱敏汇总 JSON 回答，"
    "写作目标为280至400个中文字符，用2至3段自然短段落，或先给判断再列2至3条有具体数字的证据，"
    "最后说明可执行的核查方向和口径边界。禁止使用【核心结论】、核心结论：、关键数据依据：、"
    "排查建议与口径边界：等模板前缀，禁止 Markdown 标题、表格和长达6位及以上的小数。"
    "避免使用抓手、闭环、赋能、痛点、值得注意的是、综上所述、总而言之、不仅如此、至关重要等套话。"
    "不得编造数字或把相关性说成因果。TransactionDT 是相对秒数，时区未知。"
    "TransactionAmt 求和只是损失敞口近似。所有结果是历史观察统计，不代表线上效果或因果关系。"
    "百分比通常保留1至2位小数，金额保留2位小数。max_tokens 为720，temperature 为0.35。"
)


def load_settings():
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env", override=False)
    except ImportError:
        pass

    groups = [
        ("AI_*", "AI_API_KEY", "AI_BASE_URL", "AI_MODEL", "AI_TIMEOUT_SECONDS"),
        ("OPENAI_*", "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "OPENAI_TIMEOUT_SECONDS"),
    ]
    # Select the namespace that supplies the effective credential first, then model.
    selected = next((group for group in groups if os.getenv(group[1])), None)
    if selected is None:
        selected = next((group for group in groups if os.getenv(group[3])), groups[0])
    source, key_name, base_name, model_name, timeout_name = selected
    api_key = os.getenv(key_name, "")
    base_url = os.getenv(base_name, "https://api.openai.com/v1")
    model = os.getenv(model_name, "gpt-4o-mini")
    timeout_value = os.getenv(timeout_name, "30")
    try:
        timeout = max(1, int(timeout_value))
    except ValueError:
        timeout = 30
    return {
        "api_key": api_key,
        "base_url": base_url.rstrip("/"),
        "model": model,
        "timeout": timeout,
        "source": source,
    }


def _offline_answer(question, report):
    summary = report.get("summary", {})
    if "异常日" in question or "后半段" in question:
        topic = "异常日变化"
        evidence = (
            f"汇总显示观察期有{summary.get('anomaly_days', '未提供')}个超限日，"
            f"前30天加权基线为{summary.get('baseline_rate_pct', '未提供')}%。"
        )
        action = "建议先按相对日拆分产品、卡类型和设备等现有维度，再回看对应业务日志，确认变化是否集中在少数分组或多个分组同步出现。"
    elif "80%" in question or "组合" in question:
        topic = "损失组合"
        evidence = (
            f"达到目标约需{summary.get('pareto_combinations_80pct', '未提供')}个组合，"
            f"覆盖交易约{summary.get('pareto_80pct_tx_share_pct', '未提供')}%。"
        )
        action = "可以先从贡献靠前的组合抽取交易样本，核对产品、卡类型与金额段是否对应一致的业务情形，再决定排查顺序。组合排序用于安排分析资源，不能据此判断某个字段导致欺诈。"
    elif "回测" in question or "规则" in question:
        topic = "规则回测"
        evidence = (
            f"2%复核容量下的回测精确率为{summary.get('capacity_2pct_precision_pct', '未提供')}%，"
            f"规则最大跨期下降为{summary.get('largest_rule_drop_pp', '未提供')}个百分点。"
        )
        action = "可优先复核跨期下降较大的规则，检查命中样本数量、业务构成和规则覆盖是否变化，并在独立时间段继续观察后再讨论上线效果。"
    elif "缺失" in question or "口径" in question:
        topic = "缺失率与时间口径"
        missing = summary.get("field_missing_rates", {})
        evidence = (
            f"当前汇总包含{len(missing)}个字段的缺失率；这些比例描述样本中字段未填写的情况，"
            "不能单独说明缺失字段对应交易的风险高低。"
        )
        action = "建议先确认字段采集、适用范围及缺失是否按业务场景聚集，再比较有值与缺失分组。TransactionDT 只有相对秒数且时区未知，无法还原自然日期或当地时段。"
    else:
        topic = "当前汇总"
        evidence = (
            f"样本共{summary.get('total_transactions', '未提供')}笔交易，"
            f"整体笔数欺诈率为{summary.get('fraud_rate_pct', '未提供')}%。"
        )
        action = "建议结合问题对应的时间趋势、分组拆解或规则回测继续定位，并回到业务日志核对具体交易情形。现有汇总没有提供的数字和明细无法在离线回答中补充。"

    return (
        f"从当前汇总看，{topic}适合用于确定后续核查方向，暂时不足以单独解释业务成因。"
        f"{evidence}\n\n{action}"
        "其中 TransactionAmt 合计只是欺诈交易金额的损失敞口近似，不等于最终财务净赔付。"
        "TransactionDT 是相对秒数且时区未知，按相对日观察不能直接对应自然日期或当地作息。"
        "这些结果来自历史样本，反映同期关联，不能据此认定因果或推断线上策略收益。可把这一步作为人工核查线索，结合抽样结果和业务规则判断是否值得继续跟进。"
    )


def analyze(question, report):
    settings = load_settings()
    fallback = _offline_answer(question, report)
    if not settings["api_key"]:
        return fallback, "本地离线摘要"
    payload = {
        "model": settings["model"],
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"问题：{question}\n脱敏汇总 JSON：{json.dumps(report, ensure_ascii=False)}",
            },
        ],
        "max_tokens": 720,
        "temperature": 0.35,
    }
    if "dashscope" in settings["base_url"].lower() or "qwen" in settings["model"].lower():
        payload["enable_thinking"] = False
    request = Request(
        f"{settings['base_url']}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {settings['api_key']}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=settings["timeout"]) as response:
            content = json.loads(response.read())["choices"][0]["message"].get("content")
        if not isinstance(content, str) or not content.strip():
            return fallback, "本地离线摘要（服务返回空内容）"
        return content, f"在线模型生成 · {settings['model']}"
    except (HTTPException, URLError, TimeoutError, ValueError, TypeError, KeyError, IndexError):
        return fallback, "本地离线摘要（服务暂不可用）"



def public_status():
    settings = load_settings()
    parsed_url = urlsplit(settings["base_url"])
    return {
        "configured": bool(settings["api_key"]),
        "model": settings["model"],
        "domain": parsed_url.hostname or "配置无效",
        "source": settings["source"],
    }
