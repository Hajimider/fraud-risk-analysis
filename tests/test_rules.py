from fraud_da.rules import rule_combinations, select_rules


def prepared_sample(sample):
    x = sample.copy()
    x["block_30d"] = x.index // 600
    x["amount_band"] = "x"
    x["p_email_group"] = "x"
    x["email_match"] = "x"
    x["os_group"] = "x"
    x["rel_hour"] = x.index % 24
    x["ProductCD"] = x.index.isin(x.index[x.index < 2400][::2]).astype(str)
    discovery = x.block_30d.isin([0, 1, 2, 3])
    x.loc[discovery, "isFraud"] = 0
    x.loc[discovery & x.ProductCD.eq("True"), "isFraud"] = (
        x.loc[discovery & x.ProductCD.eq("True")].index % 5 == 0
    ).astype(int)
    x.loc[discovery & x.ProductCD.eq("False"), "isFraud"] = (
        x.loc[discovery & x.ProductCD.eq("False")].index % 100 == 0
    ).astype(int)
    return x


def test_holdout_labels_do_not_select_rules(sample):
    x = prepared_sample(sample)
    a = select_rules(x)
    assert not a.empty
    x.loc[x.block_30d.isin([4, 5]), "isFraud"] = 1 - x.loc[x.block_30d.isin([4, 5]), "isFraud"]
    b = select_rules(x)
    assert a.equals(b)


def test_capacity_never_exceeds_test_size(sample):
    x = prepared_sample(sample)
    c = select_rules(x)
    out = rule_combinations(x, c)
    assert (out.n_reviewed <= len(x[x.block_30d.isin([4, 5])])).all()


def test_capacity_metrics_are_nested_and_holdout_label_invariant(sample):
    x = prepared_sample(sample)
    candidates = select_rules(x)
    assert not candidates.empty
    before = rule_combinations(x, candidates)
    changed = x.copy()
    mask = changed.block_30d.isin([4, 5])
    changed.loc[mask, "isFraud"] = 1 - changed.loc[mask, "isFraud"]
    after = rule_combinations(changed, candidates)
    assert before["n_reviewed"].equals(after["n_reviewed"])
    for metric in ["n_reviewed", "fraud_count", "recall", "amount_coverage"]:
        assert before[metric].is_monotonic_increasing, metric
