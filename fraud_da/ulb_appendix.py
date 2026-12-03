import pandas as pd


def ulb_summary(path):
    d = pd.read_csv(path)
    d["amount_band"] = pd.cut(
        d.Amount,
        [-float("inf"), 25, 50, 100, 200, 500, 1000, float("inf")],
        labels=["<25", "25-50", "50-100", "100-200", "200-500", "500-1000", ">=1000"],
        right=False,
    )
    d["rel_hour"] = (d.Time // 3600 % 24).astype(int)
    g = (
        d.groupby(["amount_band", "rel_hour"], observed=False)
        .agg(n=("Class", "size"), frauds=("Class", "sum"))
        .reset_index()
    )
    return g[g.n >= 30], {
        "total_transactions": len(d),
        "fraud_transactions": int(d.Class.eq(1).sum()),
        "fraud_mean": float(d.loc[d.Class == 1, "Amount"].mean()),
        "normal_mean": float(d.loc[d.Class == 0, "Amount"].mean()),
        "fraud_median": float(d.loc[d.Class == 1, "Amount"].median()),
        "normal_median": float(d.loc[d.Class == 0, "Amount"].median()),
    }
