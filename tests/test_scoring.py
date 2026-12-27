from pathlib import Path

import pytest

from tests.test_rules import CHAIN, make
from trace_lite.loader import load_transactions
from trace_lite.rules import RULE_NAMES
from trace_lite.scoring import (
    RULE_WEIGHTS,
    WEAK_AMOUNT,
    WEAK_NEW_ACCOUNT,
    WEAK_NIGHT,
    level_of,
    results_csv,
    score_file,
)

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def demo():
    raw = (ROOT / "data" / "transactions.csv").read_bytes()
    transactions = load_transactions(raw).transactions
    scored, accounts = score_file(transactions)
    return transactions, scored, accounts


def test_every_rule_has_weight():
    assert set(RULE_WEIGHTS) == set(RULE_NAMES)


def test_levels():
    assert [level_of(value) for value in (0, 39, 40, 69, 70, 100)] == [
        "низкий",
        "низкий",
        "средний",
        "средний",
        "высокий",
        "высокий",
    ]


def test_weak_signs_never_leave_low_level():
    assert level_of(WEAK_AMOUNT + WEAK_NIGHT + WEAK_NEW_ACCOUNT) == "низкий"


def test_chain_participants_are_high_and_background_is_low():
    scored, accounts = score_file(make(CHAIN))
    high = set(scored.loc[scored["risk_score"] >= 70, "transaction_id"])
    assert high == {"X0", "X1", "X2"}
    assert set(accounts.loc[accounts["risk_score"] >= 70, "account"]) == set("ABCD")


def test_scores_are_complete_sorted_and_explained(demo):
    transactions, scored, accounts = demo
    assert set(scored["transaction_id"]) == set(transactions["transaction_id"])
    for table in (scored, accounts):
        assert table["risk_score"].between(0, 100).all()
        assert table["risk_score"].is_monotonic_decreasing
        assert table["reasons"].str.len().min() > 0


def test_salary_and_gift_collection_are_not_high(demo):
    transactions, scored, _ = demo
    joined = scored.set_index("transaction_id")["risk_score"]
    salary = transactions[
        transactions["sender_account"].isin(["ACC0033", "ACC0056", "ACC0094"])
    ]
    gift = transactions[
        (transactions["receiver_account"] == "ACC0058")
        & (transactions["amount"] == 5000)
    ]
    assert len(salary) == 48 and len(gift) > 10
    assert joined[salary["transaction_id"]].max() < 40
    assert joined[gift["transaction_id"]].max() < 40


def test_results_file_matches_application(demo):
    _, scored, _ = demo
    saved = (ROOT / "results.csv").read_text(encoding="utf-8")
    assert saved == results_csv(scored)
    lines = saved.splitlines()
    assert lines[0] == "transaction_id,risk_score"
    assert len(lines) == 1001
