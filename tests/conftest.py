import numpy as np
import pandas as pd
import pytest


@pytest.fixture
def sample():
    n = 3600
    rng = np.random.default_rng(8)
    dt = np.arange(n) * 86400 // 10
    fraud = (rng.random(n) < np.where(np.arange(n) % 5 == 0, 0.12, 0.02)).astype(int)
    return pd.DataFrame(
        {
            "TransactionID": np.arange(n),
            "isFraud": fraud,
            "TransactionDT": dt,
            "TransactionAmt": rng.uniform(5, 800, n),
            "ProductCD": np.where(np.arange(n) % 5 == 0, "W", "C"),
            "card4": "visa",
            "card6": np.where(np.arange(n) % 4 == 0, "debit", "credit"),
            "addr1": np.where(np.arange(n) % 7 == 0, np.nan, 1),
            "dist1": 1,
            "P_emaildomain": "mail.com",
            "R_emaildomain": "mail.com",
            "DeviceType": "desktop",
            "DeviceInfo": "x",
            "id_30": "Windows 10",
            "id_31": "Chrome 90",
        }
    )
