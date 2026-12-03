from pathlib import Path

import pandas as pd

from .config import COLUMNS, IEEE_DATA_DIR, ULB_DATA_PATH


def load_ieee(directory: Path = IEEE_DATA_DIR) -> pd.DataFrame:
    for p in (directory / "transactions.parquet", directory / "ieee" / "transactions.parquet"):
        if p.exists():
            return pd.read_parquet(p, columns=COLUMNS, engine="pyarrow")
    txp = directory / "train_transaction.csv"
    ip = directory / "train_identity.csv"
    if txp.exists() and ip.exists():
        tx = pd.read_csv(txp, usecols=lambda c: c in COLUMNS, low_memory=False)
        ident = pd.read_csv(ip, usecols=lambda c: c in COLUMNS, low_memory=False)
        return tx.merge(ident, on="TransactionID", how="left", validate="one_to_one")
    raise FileNotFoundError(f"未找到 IEEE-CIS 数据，请设置 IEEE_DATA_DIR：{directory}")


def load_ulb(path: Path = ULB_DATA_PATH) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"未找到 ULB 数据，请设置 ULB_DATA_PATH：{path}")
    return pd.read_csv(path)
