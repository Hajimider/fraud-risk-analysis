import hashlib
import logging
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from .config import COLUMNS, IEEE_DATA_DIR

LOGGER = logging.getLogger(__name__)
IDENTITY_COLUMNS = ["TransactionID", "DeviceType", "DeviceInfo", "id_30", "id_31"]
TRANSACTION_COLUMNS = [c for c in COLUMNS if c not in IDENTITY_COLUMNS[1:]]


def require_columns(frame, columns, source):
    missing = sorted(set(columns) - set(frame))
    if missing:
        raise ValueError(f"{source} 缺少必填列：{', '.join(missing)}")


def check_ids(frame, source):
    if frame.TransactionID.isna().any() or not frame.TransactionID.is_unique:
        raise ValueError(f"{source} 的 TransactionID 必须非空且唯一")


def validate_transactions(frame: pd.DataFrame) -> dict:
    require_columns(frame, COLUMNS, "交易分析集")
    if frame.empty:
        raise ValueError("交易分析集为空")
    check_ids(frame, "交易分析集")
    if not pd.api.types.is_numeric_dtype(frame.isFraud) or not frame.isFraud.isin([0, 1]).all():
        raise ValueError("isFraud 必须为 0 或 1")
    for column, nullable in [("TransactionDT", False), ("TransactionAmt", True)]:
        series = frame[column]
        present = series.dropna()
        if (
            (not nullable and series.isna().any())
            or not pd.api.types.is_numeric_dtype(series)
            or not np.isfinite(present).all()
            or present.lt(0).any()
        ):
            raise ValueError(f"{column} 必须为有限非负数" + ("，可为空" if nullable else ""))
    result = {
        "schema_valid": True,
        "rows": len(frame),
        "binary_fraud_flag": True,
        "nonnegative_amount": True,
        "missing_amount_rows": int(frame.TransactionAmt.isna().sum()),
        "unique_transaction_ids": True,
    }
    LOGGER.info("通过交易 Schema 检查，%s 笔", len(frame))
    return result


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024**2), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_ieee(directory: Path = IEEE_DATA_DIR, *, metadata: dict | None = None) -> pd.DataFrame:
    directory = Path(directory)
    for root in (directory, directory / "ieee"):
        txp, ip = root / "train_transaction.csv", root / "train_identity.csv"
        parquet = root / "transactions.parquet"
        if txp.is_file() and ip.is_file():
            tx = pd.read_csv(txp, usecols=lambda c: c in TRANSACTION_COLUMNS, low_memory=False)
            ident = pd.read_csv(ip, usecols=lambda c: c in IDENTITY_COLUMNS, low_memory=False)
            require_columns(tx, TRANSACTION_COLUMNS, txp.name)
            require_columns(ident, IDENTITY_COLUMNS, ip.name)
            check_ids(tx, txp.name)
            check_ids(ident, ip.name)
            frame = tx.merge(ident, on="TransactionID", how="left", validate="one_to_one", indicator=True)
            matched = int(frame.pop("_merge").eq("both").sum())
            join = {
                "status": "measured_by_key",
                "identity_rows": len(ident),
                "matched_transactions": matched,
                "match_rate": matched / len(frame) if len(frame) else None,
                "orphan_identity_rows": len(ident) - matched,
            }
            inputs, source_format = [txp, ip], "csv_left_join"
            break
        if parquet.is_file():
            require_columns(pq.ParquetFile(parquet).schema_arrow.names, COLUMNS, parquet.name)
            frame = pd.read_parquet(parquet, columns=COLUMNS, engine="pyarrow")
            join = {"status": "unavailable_prejoined_input", "match_rate": None}
            inputs, source_format = [parquet], "parquet"
            break
    else:
        raise FileNotFoundError(f"未找到 IEEE-CIS 数据，请设置 --data-dir 或 IEEE_DATA_DIR：{directory}")
    LOGGER.info("IEEE-CIS 输入格式 %s，身份连接匹配率 %s", source_format, join["match_rate"])
    if source_format == "csv_left_join" and not matched:
        raise ValueError("身份表与交易表没有可匹配的 TransactionID")
    if metadata is not None:
        metadata.update(
            source="IEEE-CIS Fraud Detection / Kaggle",
            format=source_format,
            files=[{"name": p.name, "sha256": sha256(p), "bytes": p.stat().st_size} for p in inputs],
            identity_join=join,
        )
    return frame[COLUMNS]
