"""Замаскированные схемы и честные операции, которые на них похожи."""

import pytest

from tests.test_rules import make
from trace_lite.cities import shortest_trip
from trace_lite.groups import find_groups
from trace_lite.quality import CHECK_FILES, check
from trace_lite.rules import PEACEFUL, SIMILAR
from trace_lite.scoring import HIGH, score_file
from trace_lite.search import find_all


def matches(rows, rule):
    return {item.match for item in find_all(make(rows)) if item.rule == rule}


def high(rows):
    scored, _ = score_file(make(rows))
    chosen = scored.loc[scored["risk_score"] >= HIGH, "transaction_id"]
    return {name for name in chosen if name.startswith("X")}


def shop_buyers():
    return [("08:{:02d}".format(n), "K{}".format(n), "MALL", 9000) for n in range(10)]


def test_chain_with_big_fee_and_pauses():
    rows = [
        ("01:00", "A", "B", 400000),
        ("10:00", "B", "C", 340000),
        ("20:00", "C", "D", 290000),
    ]
    assert matches(rows, "chain") == {SIMILAR}
    assert high(rows) == {"X0", "X1", "X2"}


def test_chain_step_can_be_split_in_two():
    rows = [
        ("08:00", "A", "B", 400000),
        ("10:00", "B", "C", 200000),
        ("10:30", "B", "C", 180000),
        ("12:00", "C", "D", 340000),
    ]
    assert matches(rows, "chain") == {SIMILAR}


def test_two_steps_are_not_a_chain():
    rows = [("08:00", "A", "B", 400000), ("18:00", "B", "C", 340000)]
    assert matches(rows, "chain") == set()


def test_large_transfers_in_a_row_do_not_excuse_each_other():
    """У счёта мало других операций, и части схемы не должны стать обычными."""
    rows = [("10:0{}".format(n), "A", "M{}".format(n), 200000) for n in range(4)]
    rows += [("2{}:00".format(n), "M{}".format(n), "Z", 170000) for n in range(4)]
    assert matches(rows, "split_merge") == {SIMILAR}
    assert high(rows) == {"X{}".format(n) for n in range(8)}


def test_collector_with_several_withdrawals():
    rows = [("0{}:00".format(n), "P{}".format(n), "BOX", 30000) for n in range(6)]
    rows += [("1{}:00".format(n), "BOX", "Z{}".format(n), 56000) for n in range(3)]
    assert matches(rows, "collector") == {SIMILAR}


def test_gift_bought_in_shop_is_not_high():
    rows = shop_buyers()
    rows += [("1{}:00".format(n), "P{}".format(n), "BOX", 10000) for n in range(6)]
    rows.append(("18:00", "BOX", "MALL", 59000))
    assert matches(rows, "collector") == {PEACEFUL}
    assert high(rows) == set()


def test_below_any_round_sum():
    one = [("1{}:00".format(n), "A", "B", 148500) for n in range(3)]
    many = [("1{}:00".format(n), "A", "B{}".format(n), 148500) for n in range(4)]
    assert matches(one, "below_limit") == {SIMILAR}
    assert matches(many, "below_limit") == {SIMILAR}
    assert matches(many[:3], "below_limit") == set()


def test_price_tags_are_not_high():
    rows = shop_buyers() + [("1{}:00".format(n), "A", "MALL", 99900) for n in range(3)]
    assert matches(rows, "below_limit") == {PEACEFUL}
    assert high(rows) == set()


def test_night_series_with_pauses_and_small_orders():
    slow = [("0{}:00".format(n), "A", "B{}".format(n), 30000) for n in range(1, 5)]
    small = [("01:0{}".format(n), "A", "B{}".format(n), 4000) for n in range(4)]
    assert matches(slow, "night_series") == {SIMILAR}
    assert matches(small, "night_series") == {PEACEFUL}
    assert high(small) == set()


def test_fan_out():
    rows = [("08:00", "A", "B", 600000)]
    rows += [("1{}:00".format(n), "B", "C{}".format(n), 190000) for n in range(3)]
    assert matches(rows, "fan_out") == {SIMILAR}
    assert high(rows) == {"X0", "X1", "X2", "X3"}


def test_trip_time_depends_on_distance():
    near = shortest_trip("Караганда", "Астана")
    far = shortest_trip("Атырау", "Алматы")
    assert near.total_seconds() < 2 * 3600 < far.total_seconds()
    assert shortest_trip("Астана", "Неизвестный").total_seconds() == 2 * 3600


@pytest.mark.parametrize("name", CHECK_FILES)
def test_quality_on_hidden_schemes(name):
    """Границы чуть ниже измеренного: тест ловит ухудшение правил."""
    quality = check(name)
    assert quality.recall >= 0.9
    assert quality.precision >= 0.8


def test_group_story_tells_scheme_instead_of_separate_transfers():
    transactions = make(
        [
            ("01:00", "A", "B", 400000),
            ("10:00", "B", "C", 340000),
            ("20:00", "C", "D", 290000),
        ]
    )
    scored, _ = score_file(transactions)
    groups = find_groups(scored, find_all(transactions))
    assert len(groups) == 1
    assert len(groups[0].story) == 1
    assert "прошли через 2 счёта" in groups[0].story[0]
