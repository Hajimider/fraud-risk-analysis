import sqlite3
from pathlib import Path

import pandas as pd


def query(frame: pd.DataFrame, sql_path: Path) -> pd.DataFrame:
    with sqlite3.connect(":memory:") as c:
        frame.to_sql("transactions", c, index=False)
        return pd.read_sql_query(sql_path.read_text(encoding="utf-8"), c)
