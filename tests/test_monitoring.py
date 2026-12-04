from fraud_da.monitoring import daily_monitoring


def test_monitoring(sample):
    from fraud_da.transform import transform

    x = transform(sample)
    x["fraud_amount"] = x.TransactionAmt.where(x.isFraud == 1, 0)
    daily, _bad = daily_monitoring(x)
    assert {"lower", "upper", "lower_laney", "upper_laney", "sigma_z", "rolling7"} <= set(daily.columns)
    assert (daily.lower_laney <= daily.upper_laney).all()
    assert (daily.upper_laney >= daily.upper).all()
