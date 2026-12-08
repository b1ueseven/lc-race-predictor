import pytest

from racepred.marks import format_time, parse_distance, parse_time


@pytest.mark.parametrize(
    "text,expected",
    [("52.31", 52.31), ("1:04.18", 64.18), ("4:41.87", 281.87), ("1:22:59.00", 4979.0), (" 11.2 ", 11.2)],
)
def test_parse_time(text, expected):
    assert parse_time(text) == pytest.approx(expected)


@pytest.mark.parametrize("text", [None, "", "DNF", "dns", "DQ"])
def test_parse_time_non_marks(text):
    assert parse_time(text) is None


@pytest.mark.parametrize("text", ["abc", "1:2:3:4", "0", "1.37m"])
def test_parse_time_rejects_garbage(text):
    with pytest.raises(ValueError):
        parse_time(text)


@pytest.mark.parametrize("text,expected", [("6.45m", 6.45), ("1.83m", 1.83), ("9.50", 9.5)])
def test_parse_distance(text, expected):
    assert parse_distance(text) == pytest.approx(expected)


@pytest.mark.parametrize("seconds,text", [(52.31, "52.31"), (64.18, "1:04.18"), (4979.0, "1:22:59.00")])
def test_format_time(seconds, text):
    assert format_time(seconds) == text
