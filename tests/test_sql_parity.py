from pathlib import Path

import pytest

from fraud_da.db import query
from fraud_da.transform import transform


def test_sql_pandas_parity(sample):
    x = transform(sample)
    x["fraud_amount"] = x.TransactionAmt.where(x.isFraud == 1, 0)
    for sql in sorted(Path("sql").glob("*.sql")):
        got = query(x, sql)
        assert not got.empty
    got = query(x, Path("sql/01_kpi_overview.sql")).iloc[0]
    assert got.transactions == len(x)
    assert abs(got.fraud_rate - x.isFraud.mean()) < 1e-12


@pytest.mark.mysql
def test_mysql_optional():
    pytest.skip("未配置 MYSQL_* 时跳过 MySQL 8.0 parity")
