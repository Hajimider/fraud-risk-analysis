from fraud_da.breakdown import dimension_breakdown, mix_rate_decomposition, pareto
from fraud_da.transform import transform


def test_chi_square_minimum_sample_and_mix_decomposition(sample):
    x = transform(sample)
    x["fraud_amount"] = x.TransactionAmt.where(x.isFraud.eq(1), 0)
    x["block_30d"] = x.index // 600
    groups = dimension_breakdown(x, "ProductCD", min_n=500)
    assert (groups.n >= 500).all()
    assert groups.p_value.between(0, 1).all()
    mix = mix_rate_decomposition(x)
    assert abs(mix["structure_effect"] + mix["rate_effect"] - mix["total_change"]) < 1e-12


def test_pareto_cumulative_amount(sample):
    x = transform(sample)
    x["fraud_amount"] = x.TransactionAmt.where(x.isFraud.eq(1), 0)
    result = pareto(x)
    assert result.cum_loss_share.is_monotonic_increasing
    assert abs(result.cum_loss_share.iloc[-1] - 1) < 1e-12
