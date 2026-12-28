"""«Где деньги сейчас»: остаток на счетах участников схемы."""

from tests.test_rules import CHAIN, DEMO_FILE, ids, make
from trace_lite.groups import find_groups
from trace_lite.loader import load_transactions
from trace_lite.money import money_text, trace_money
from trace_lite.scoring import score_file
from trace_lite.search import find_all
from trace_lite.text import format_money


def trace(rows, scheme_size):
    """Схема: первые scheme_size строк, остальные переводы обычные."""
    return trace_money(make(rows), ids(scheme_size))


def left_on(money):
    return {holder.account: holder.amount for holder in money.holders}


def test_money_stays_on_last_account_and_with_middlemen():
    rows = [("10:00", "A", "B", 1000), ("10:20", "B", "C", 950), ("10:40", "C", "D", 900)]
    money = trace(rows, 3)
    assert (money.entered, money.left, money.gone) == (1000, 1000, 0)
    assert left_on(money) == {"D": 900, "B": 50, "C": 50}
    assert "900 ₸ на D" in money_text(money)


def test_later_transfers_spend_scheme_money_first():
    rows = [("10:00", "A", "B", 1000), ("11:00", "B", "SHOP", 300)]
    money = trace(rows, 1)
    assert (money.entered, money.left, money.gone) == (1000, 700, 300)
    rows.append(("12:00", "B", "SHOP2", 5000))
    money = trace(rows, 1)
    assert (money.left, money.gone, money.holders) == (0, 1000, [])
    assert "уже ушли" in money_text(money)


def test_transfer_before_scheme_does_not_touch_its_money():
    rows = [("10:00", "A", "B", 1000), ("09:00", "B", "SHOP", 300)]
    assert trace(rows, 1).left == 1000


def test_circle_counts_money_once():
    rows = [("10:00", "A", "B", 1000), ("10:20", "B", "C", 980), ("10:40", "C", "A", 960)]
    money = trace(rows, 3)
    assert (money.entered, money.left) == (1000, 1000)
    assert left_on(money)["A"] == 960


def test_nothing_is_lost_in_demo_file():
    transactions = load_transactions(DEMO_FILE.read_bytes()).transactions
    scored, _ = score_file(transactions)
    groups = find_groups(scored, find_all(transactions))
    assert len(groups) == 12
    for group in groups:
        money = group.money
        assert money.entered == group.amount
        assert abs(money.left + money.gone - money.entered) < 1
        assert format_money(money.left) in money_text(money) or not money.holders


def test_end_of_chain_holds_most_of_the_money():
    transactions = make(CHAIN)
    scored, _ = score_file(transactions)
    group = find_groups(scored, find_all(transactions))[0]
    assert group.money.holders[0].account == group.end
