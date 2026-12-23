import numpy as np
import pandas as pd

DEMO_SEED = 761


def demo_transactions(seed: int = DEMO_SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    day = np.repeat(np.arange(182), rng.integers(330, 480, 182))
    n = len(day)
    block = day // 30
    product = rng.choice(["W", "C", "R", "H", "S"], n, p=[0.68, 0.15, 0.09, 0.05, 0.03])
    is_w, is_c = product == "W", product == "C"
    identity_match = ~is_w & (rng.random(n) < 0.85)
    mobile = rng.random(n) < 0.44
    os = np.where(mobile, rng.choice(["Android 12", "iOS 15"], n), "Windows 10")
    amount = rng.lognormal(4.35, 0.94, n).round(2)
    drift = np.array([0.8, 1.55, 1.22, 1.12, 0.99, 0.89, 0.86])[block]
    daily_noise = rng.lognormal(0, 0.25, 182)[day]
    base = np.select([is_w, is_c, product == "H"], [0.012, 0.10, 0.063], default=0.027)
    rate = base * drift * daily_noise * np.where(mobile & identity_match, 1.65, 1)
    fraud = rng.random(n) < np.clip(rate, 0, 0.8)
    purchase_mail = rng.choice(["gmail.com", "yahoo.com", "outlook.com", ""], n, p=[0.4, 0.25, 0.2, 0.15])
    recipient_mail = np.where(
        is_w | (rng.random(n) < 0.30), "", np.where(rng.random(n) < 0.6, purchase_mail, "mail.com")
    )
    return pd.DataFrame({
        "TransactionID": np.arange(1, n + 1), "isFraud": fraud.astype("int8"),
        "TransactionDT": day * 86400 + rng.integers(0, 86400, n), "TransactionAmt": amount,
        "ProductCD": product,
        "card4": rng.choice(["visa", "mastercard", "discover"], n, p=[0.64, 0.33, 0.03]),
        "card6": rng.choice(["debit", "credit"], n, p=[0.63, 0.37]),
        "addr1": np.where(rng.random(n) < np.where(is_c, 0.94, 0.04), np.nan, 100),
        "dist1": np.where(rng.random(n) < np.where(is_w, 0.46, 0.93), np.nan, rng.gamma(2, 9, n)),
        "P_emaildomain": np.where(purchase_mail != "", purchase_mail, None),
        "R_emaildomain": np.where(recipient_mail != "", recipient_mail, None),
        "DeviceType": np.where(identity_match, np.where(mobile, "mobile", "desktop"), None),
        "DeviceInfo": np.where(identity_match, "示例设备", None),
        "id_30": np.where(identity_match, os, None),
        "id_31": np.where(identity_match, np.where(mobile, "Safari", "Chrome"), None),
    })
