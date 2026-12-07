from fraud_da.monitoring import daily_monitoring


def test_monitoring(sample):
    from fraud_da.transform import transform

    x = transform(sample)
    x["fraud_amount"] = x.TransactionAmt.where(x.isFraud == 1, 0)
    daily, _bad = daily_monitoring(x)
    assert {"lower", "upper", "baseline_rate", "rolling7"} <= set(daily.columns)
    assert (daily.lower <= daily.upper).all()
    assert (daily.rate.between(daily.lower, daily.upper) | daily.rel_day.isin(_bad.rel_day)).all()
