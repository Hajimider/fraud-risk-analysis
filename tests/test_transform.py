from fraud_da.transform import transform


def test_derived_fields(sample):
    x = transform(sample)
    assert x.rel_day.iloc[24] == 2
    assert x.rel_hour.iloc[1] == 2
    assert set(x.amount_band.dropna().unique())
    assert x.block_30d.max() == 11
    assert "email_match" in x and "addr_missing" in x
