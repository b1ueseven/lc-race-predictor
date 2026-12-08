from racepred.validation.splits import is_test_athlete


def test_split_is_stable_and_roughly_sized():
    picks = [is_test_athlete(i) for i in range(10000)]
    assert picks == [is_test_athlete(i) for i in range(10000)]
    assert 0.18 < sum(picks) / len(picks) < 0.22
