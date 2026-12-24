import io
import os
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

import pandas as pd
import psycopg2
from dotenv import load_dotenv

from .config import ROOT

PG_NULL_SENTINEL = r"\N"
COPY_CHUNK_ROWS = 100_000


def get_database_url(database_url: str | None = None) -> str:
    """Resolve PostgreSQL connection URL from argument, environment, or .env."""
    if database_url and database_url.strip():
        return database_url.strip()
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        load_dotenv(ROOT / ".env", override=False)
        url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError(
            "未配置 PostgreSQL 连接串 DATABASE_URL。"
            "请设置环境变量或在项目 .env 文件中配置，例如："
            "DATABASE_URL=postgresql://postgres:your_password@127.0.0.1:5432/fraud_risk"
        )
    return url


@contextmanager
def connect_pg(database_url: str | None = None):
    """Open a PostgreSQL connection and guarantee clean teardown."""
    conn = psycopg2.connect(get_database_url(database_url))
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _quote_ident(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _pg_column_type(series: pd.Series) -> str:
    dtype = series.dtype
    if pd.api.types.is_bool_dtype(dtype):
        return "BOOLEAN"
    if pd.api.types.is_integer_dtype(dtype):
        return "BIGINT"
    if pd.api.types.is_float_dtype(dtype):
        return "DOUBLE PRECISION"
    if pd.api.types.is_datetime64_any_dtype(dtype):
        return "TIMESTAMP"
    return "TEXT"


def load_transactions_temp_table(
    connection, frame: pd.DataFrame, table_name: str = "transactions"
) -> None:
    """Create a session-scoped TEMP TABLE and bulk-load rows via COPY FROM STDIN."""
    quoted_table = _quote_ident(table_name)
    columns = list(frame.columns)
    col_defs = ", ".join(f"{_quote_ident(col)} {_pg_column_type(frame[col])}" for col in columns)
    quoted_cols = ", ".join(_quote_ident(col) for col in columns)
    copy_sql = (
        f"COPY {quoted_table} ({quoted_cols}) FROM STDIN "
        "WITH (FORMAT CSV, NULL E'\\\\N')"
    )
    with connection.cursor() as cursor:
        cursor.execute(f"DROP TABLE IF EXISTS pg_temp.{quoted_table}")
        cursor.execute(f"CREATE TEMP TABLE {quoted_table} ({col_defs})")
        total_rows = len(frame)
        for start in range(0, total_rows, COPY_CHUNK_ROWS):
            buffer = io.StringIO()
            frame.iloc[start : start + COPY_CHUNK_ROWS].to_csv(
                buffer, index=False, header=False, na_rep=PG_NULL_SENTINEL
            )
            buffer.seek(0)
            cursor.copy_expert(copy_sql, buffer)


def _normalize_column(values: tuple) -> list:
    if not any(isinstance(value, Decimal) for value in values):
        return list(values)
    non_null = [value for value in values if value is not None]
    if non_null and all(
        isinstance(value, Decimal)
        and isinstance(value.as_tuple().exponent, int)
        and value.as_tuple().exponent >= 0
        for value in non_null
    ):
        return [None if value is None else int(value) for value in values]
    return [None if value is None else float(value) for value in values]


def fetch_dataframe(connection, sql: str, params=None) -> pd.DataFrame:
    """Execute a PostgreSQL query and return a DataFrame with native Python numeric types."""
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        if cursor.description is None:
            return pd.DataFrame()
        columns = [desc.name for desc in cursor.description]
        rows = cursor.fetchall()
    if not rows:
        return pd.DataFrame(columns=columns)
    data = {
        col: _normalize_column(col_values)
        for col, col_values in zip(columns, zip(*rows, strict=True), strict=True)
    }
    return pd.DataFrame(data)


def run_sql_pipeline(
    frame: pd.DataFrame, sql_directory: Path, *, database_url: str | None = None
) -> dict[str, pd.DataFrame]:
    """Load transformed transactions into PostgreSQL TEMP TABLE and run every numbered query."""
    with connect_pg(database_url) as connection:
        load_transactions_temp_table(connection, frame)
        results = {}
        for sql_path in sorted(sql_directory.glob("[0-9][0-9]_*.sql")):
            results[sql_path.stem] = fetch_dataframe(
                connection, sql_path.read_text(encoding="utf-8")
            )
        return results


def query(
    frame: pd.DataFrame, sql_path: Path, *, params=None, database_url: str | None = None
) -> pd.DataFrame:
    """Run one SQL file against a temporary PostgreSQL transactions table."""
    return execute_sql(
        frame, sql_path.read_text(encoding="utf-8"), params=params, database_url=database_url
    )


def execute_sql(
    frame: pd.DataFrame, sql: str, *, params=None, database_url: str | None = None
) -> pd.DataFrame:
    """Run a SQL query string against a temporary PostgreSQL transactions table."""
    with connect_pg(database_url) as connection:
        load_transactions_temp_table(connection, frame)
        return fetch_dataframe(connection, sql, params=params)
