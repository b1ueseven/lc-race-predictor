from racepred.validation.splits import is_test_athlete


def test_split_is_stable_and_roughly_sized():
    picks = [is_test_athlete(i) for i in range(10000)]
    assert picks == [is_test_athlete(i) for i in range(10000)]
    assert 0.18 < sum(picks) / len(picks) < 0.22


def test_folds_are_stable_and_balanced():
    from racepred.validation.splits import athlete_fold

    folds = [athlete_fold(i) for i in range(5000)]
    assert folds == [athlete_fold(i) for i in range(5000)]
    for k in range(5):
        assert 900 < folds.count(k) < 1100
