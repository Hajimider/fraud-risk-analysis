import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
IEEE_DATA_DIR = Path(os.getenv("IEEE_DATA_DIR", "data/ieee"))
if not IEEE_DATA_DIR.is_absolute():
    IEEE_DATA_DIR = (ROOT / IEEE_DATA_DIR).resolve()
OUTPUTS = ROOT / "outputs"
DOCS = ROOT / "docs"
COLUMNS = [
    "TransactionID",
    "isFraud",
    "TransactionDT",
    "TransactionAmt",
    "ProductCD",
    "card4",
    "card6",
    "addr1",
    "dist1",
    "P_emaildomain",
    "R_emaildomain",
    "DeviceType",
    "DeviceInfo",
    "id_30",
    "id_31",
]
