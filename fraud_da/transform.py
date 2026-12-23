import numpy as np
import pandas as pd

from .load import validate_transactions

BLOCK_DAYS = 30
DISCOVERY_BLOCKS = 4


def transform(df: pd.DataFrame, *, dq: dict | None = None) -> pd.DataFrame:
    checks = validate_transactions(df)
    if dq is not None:
        dq.update(checks)
    x = df.copy()
    dt = x.TransactionDT
    x["rel_day"] = (dt // 86400).astype("Int64")
    x["rel_hour"] = ((dt // 3600) % 24).astype("Int64")
    x["block_30d"] = ((x.rel_day - x.rel_day.min()) // BLOCK_DAYS).astype(int)
    x["amount_band"] = (
        pd.cut(
            pd.to_numeric(x.TransactionAmt, errors="coerce"),
            [-np.inf, 25, 50, 100, 200, 500, 1000, np.inf],
            labels=["<25", "25-50", "50-100", "100-200", "200-500", "500-1000", ">=1000"],
            right=False,
        )
        .astype("string")
        .fillna("缺失")
    )
    for src, dst in [("P_emaildomain", "p_email_group"), ("R_emaildomain", "r_email_group")]:
        v = x[src].fillna("缺失").astype(str).str.lower()
        # 类别集合只在发现期拟合，再原样应用到回测。原始缺失单独保留。
        top = v[x.block_30d.lt(DISCOVERY_BLOCKS) & v.ne("缺失")].value_counts().head(10).index
        x[dst] = v.where(v.isin(top) | (v == "缺失"), "其他")
    p = x.P_emaildomain.fillna("").astype(str).str.lower()
    q = x.R_emaildomain.fillna("").astype(str).str.lower()
    x["email_match"] = np.where((p == "") | (q == ""), "缺失", np.where(p == q, "一致", "不一致"))
    for src, dst, tokens in [
        (
            "id_30",
            "os_group",
            [("windows", "Windows"), ("ios", "iOS"), ("android", "Android"), ("mac", "Mac")],
        ),
        (
            "id_31",
            "browser_group",
            [("chrome", "Chrome"), ("safari", "Safari"), ("firefox", "Firefox"), ("ie", "IE")],
        ),
    ]:
        x[dst] = x[src].map(
            lambda val, tokens=tokens: (
                "缺失"
                if pd.isna(val)
                else next((label for token, label in tokens if token in str(val).lower()), "其他")
            )
        )
    x["addr_missing"] = x["addr1"].isna().astype(int)
    x["dist_missing"] = x["dist1"].isna().astype(int)
    return x
