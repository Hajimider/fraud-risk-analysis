import sqlite3
from pathlib import Path

import pandas as pd


def run_sql_pipeline(frame: pd.DataFrame, sql_directory: Path) -> dict[str, pd.DataFrame]:
    """Load transformed transactions into SQLite and execute every numbered query."""
    with sqlite3.connect(":memory:") as connection:
        frame.to_sql("transactions", connection, index=False, if_exists="replace")
        results = {}
        for sql_path in sorted(sql_directory.glob("[0-9][0-9]_*.sql")):
            results[sql_path.stem] = pd.read_sql_query(
                sql_path.read_text(encoding="utf-8"), connection
            )
        return results


def query(frame: pd.DataFrame, sql_path: Path) -> pd.DataFrame:
    """Run one query against a temporary SQLite transactions table."""
    with sqlite3.connect(":memory:") as connection:
        frame.to_sql("transactions", connection, index=False, if_exists="replace")
        return pd.read_sql_query(sql_path.read_text(encoding="utf-8"), connection)
