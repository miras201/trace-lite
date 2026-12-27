"""Правила проверяются на придуманных данных, которых нет в демо-файле."""

from pathlib import Path

import pandas as pd
import pytest

from trace_lite.loader import load_transactions
from trace_lite.search import find_all

DEMO_FILE = Path(__file__).parent.parent / "data" / "transactions.csv"


def make(rows):
    """Добавляет к проверяемым операциям обычный фон по 10 000."""
    table = []
    for number in range(60):
        table.append(
            {
                "transaction_id": "N{}".format(number),
                "timestamp": "2026-01-{:02d} 12:00:00".format(number % 28 + 1),
                "sender_account": "S{}".format(number % 10),
                "receiver_account": "SHOP{}".format(number % 7),
                "amount": 10000.0,
            }
        )
    for number, row in enumerate(rows):
        moment, sender, receiver, amount = row[:4]
        extra = row[4] if len(row) > 4 else {}
        table.append(
            {
                "transaction_id": "X{}".format(number),
                "timestamp": "2026-01-15 {}:00".format(moment),
                "sender_account": sender,
                "receiver_account": receiver,
                "amount": float(amount),
                **extra,
            }
        )
    frame = pd.DataFrame(table)
    defaults = {"channel": "mobile", "city": "Актобе", "sender_account_age_days": 500.0}
    for name, value in defaults.items():
        if name not in frame:
            frame[name] = value
        frame[name] = frame[name].fillna(value)
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    return frame.sort_values("timestamp").reset_index(drop=True)


def marked(rows, rule):
    ids = set()
    for finding in find_all(make(rows)):
        if finding.rule == rule:
            ids.update(finding.reasons)
    return ids


def ids(count):
    return {"X{}".format(number) for number in range(count)}


CHAIN = [
    ("10:00", "A", "B", 300000),
    ("10:20", "B", "C", 290000),
    ("10:50", "C", "D", 280000),
]


def test_unusual_amount():
    assert marked([("12:00", "S1", "Z", 150000)], "unusual_amount") == ids(1)
    assert marked([("12:00", "S1", "Z", 60000)], "unusual_amount") == set()


def test_large_payment_with_ordinary_explanation_is_weaker():
    to_shop = [("1{}:00".format(n % 10), "P{}".format(n), "MALL", 9000) for n in range(10)]
    to_shop.append(("20:00", "S1", "MALL", 150000))
    familiar = [("11:00", "S1", "Z", 9000), ("20:00", "S1", "Z", 150000)]
    no_history = [("12:00", "LONE", "Z", 150000)]
    for rows in (to_shop, familiar, no_history):
        assert marked(rows, "unusual_amount") == set()
        assert len(marked(rows, "large_familiar")) == 1


def test_night_series():
    night = [("03:0{}".format(n), "A", "B{}".format(n), 20000) for n in range(4)]
    day = [("13:0{}".format(n), "A", "B{}".format(n), 20000) for n in range(4)]
    assert marked(night, "night_series") == ids(4)
    assert marked(day, "night_series") == set()


def test_transit():
    assert marked(CHAIN[:2], "transit") == ids(2)
    kept_half = [CHAIN[0], ("10:20", "B", "C", 150000)]
    assert marked(kept_half, "transit") == set()


def test_chain():
    assert marked(CHAIN, "chain") == ids(3)
    assert marked(CHAIN[:2], "chain") == set()
    assert marked(CHAIN, "cycle") == set()


def test_cycle_does_not_include_transfer_before_it():
    rows = [("09:30", "Z", "A", 310000)] + CHAIN[:2] + [("10:50", "C", "A", 280000)]
    assert marked(rows, "cycle") == {"X1", "X2", "X3"}


def test_collector_needs_money_to_leave():
    income = [("1{}:00".format(n), "P{}".format(n), "BOX", 30000) for n in range(6)]
    assert marked(income, "collector") == set()
    assert marked(income + [("18:00", "BOX", "Z", 170000)], "collector") == ids(7)


def test_below_limit():
    rows = [("1{}:00".format(n), "A", "B", 49500) for n in range(3)]
    assert marked(rows, "below_limit") == ids(3)
    assert marked(rows[:2], "below_limit") == set()


def test_age_alone_is_not_a_reason():
    young = {"sender_account_age_days": 5.0}
    assert marked([("12:00", "NEW", "Z", 90000, young)], "new_account") == set()
    rows = [("11:00", "A", "NEW", 95000), ("18:00", "NEW", "Z", 90000, young)]
    assert marked(rows, "new_account") == {"X1"}


def test_two_cities():
    card = {"channel": "card"}
    away = {"channel": "card", "city": "Алматы"}
    phone = {"channel": "mobile", "city": "Алматы"}
    home = ("12:10", "S1", "SHOP1", 5000, card)
    assert marked([home, ("12:30", "S1", "SHOP2", 5000, away)], "two_cities") == {"X1"}
    assert marked([home, ("12:30", "S1", "SHOP2", 5000, phone)], "two_cities") == set()
    assert marked([home, ("18:30", "S1", "SHOP2", 5000, away)], "two_cities") == set()


def test_split_merge():
    rows = [
        ("10:00", "A", "B1", 100000),
        ("10:05", "A", "B2", 120000),
        ("10:30", "B1", "Z", 97000),
        ("10:40", "B2", "Z", 115000),
    ]
    assert marked(rows, "split_merge") == ids(4)


def test_salary_day_is_not_suspicious():
    rows = [
        ("10:{:02d}".format(n), "FIRM", "W{}".format(n), 200000 + 7000 * n)
        for n in range(16)
    ]
    assert find_all(make(rows)) == []


@pytest.mark.parametrize(
    "rule, schemes",
    [
        ("night_series", 3),
        ("chain", 5),
        ("collector", 2),
        ("below_limit", 3),
        ("cycle", 2),
        ("two_cities", 4),
        ("split_merge", 1),
    ],
)
def test_demo_file_schemes(rule, schemes):
    transactions = load_transactions(DEMO_FILE.read_bytes()).transactions
    found = [item for item in find_all(transactions) if item.rule == rule]
    assert len(found) == schemes
