from fraud_da.rules import rule_combinations, select_rules


def test_holdout_labels_do_not_select_rules(sample):
    x = sample.copy()
    x["block_30d"] = x.index // 600
    x["amount_band"] = "x"
    x["p_email_group"] = "x"
    x["email_match"] = "x"
    x["os_group"] = "x"
    x["rel_hour"] = x.index % 24
    a = select_rules(x)
    x.loc[x.block_30d.isin([4, 5]), "isFraud"] = 1 - x.loc[x.block_30d.isin([4, 5]), "isFraud"]
    b = select_rules(x)
    assert a.equals(b)


def test_capacity_never_exceeds_test_size(sample):
    x = sample.copy()
    x["block_30d"] = x.index // 600
    x["amount_band"] = "x"
    x["p_email_group"] = "x"
    x["email_match"] = "x"
    x["os_group"] = "x"
    x["rel_hour"] = x.index % 24
    c = select_rules(x)
    out = rule_combinations(x, c)
    assert (out.n_reviewed <= len(x[x.block_30d.isin([4, 5])])).all()


def test_capacity_metrics_are_nested_and_holdout_label_invariant(sample):
    x = sample.copy()
    x["block_30d"] = x.index // 600
    for col, value in {"amount_band": "x", "p_email_group": "x", "email_match": "x", "os_group": "x"}.items():
        x[col] = value
    x["rel_hour"] = x.index % 24
    candidates = select_rules(x)
    before = rule_combinations(x, candidates)
    changed = x.copy()
    mask = changed.block_30d.isin([4, 5])
    changed.loc[mask, "isFraud"] = 1 - changed.loc[mask, "isFraud"]
    after = rule_combinations(changed, candidates)
    assert before[["n_reviewed", "fraud_count", "recall", "amount_coverage"]].equals(
        after[["n_reviewed", "fraud_count", "recall", "amount_coverage"]]
    )
    for metric in ["n_reviewed", "fraud_count", "recall", "amount_coverage"]:
        assert before[metric].is_monotonic_increasing, metric
