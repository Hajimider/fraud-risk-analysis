from fraud_da.breakdown import mix_rate_decomposition, pareto
from fraud_da.stats import holm, wilson
from fraud_da.transform import transform


def test_stats_known():
    lo, hi = wilson(5, 10)
    assert lo < 0.5 < hi
    assert list(holm([0.01, 0.04, 0.03])) == sorted(holm([0.01, 0.04, 0.03]))


def test_mix_and_pareto(sample):
    x = transform(sample)
    x["fraud_amount"] = x.TransactionAmt.where(x.isFraud == 1, 0)
    x["block_30d"] = x.index // 600
    m = mix_rate_decomposition(x)
    assert abs(m["structure_effect"] + m["rate_effect"] - m["total_change"]) < 1e-12
    p = pareto(x)
    assert abs(p.cum_loss_share.iloc[-1] - p.loss.sum() / x.fraud_amount.sum()) < 1e-12
