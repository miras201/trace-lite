"""Реестр операций показывает те же оценки, что results.csv."""

from pathlib import Path

import pandas as pd

from tests.conftest import DEMO_FILE
from trace_lite import transaction_table
from trace_lite.loader import load_transactions
from trace_lite.transaction_table import show_registry, table_rows

RESULTS_FILE = Path(__file__).parent.parent / "results.csv"


def test_scores_match_exported_file(demo_scores):
    transactions = load_transactions(DEMO_FILE.read_bytes()).transactions
    rows = table_rows(transactions, demo_scores[0])
    exported = pd.read_csv(RESULTS_FILE)
    expected = dict(zip(exported["transaction_id"], exported["risk_score"]))
    assert {row["id"]: row["score"] for row in rows} == expected
    assert rows[0]["score"] == 100
    assert all(1 <= len(row["reasons"]) <= 3 for row in rows)


def test_only_accounts_of_this_transfer_can_be_opened(demo_scores, monkeypatch):
    transactions = load_transactions(DEMO_FILE.read_bytes()).transactions
    first = demo_scores[0].iloc[0]
    good = {
        "dataset": "file",
        "transaction": first["transaction_id"],
        "account": first["sender_account"],
    }
    clicks = [
        ({**good, "click": "1"}, first["sender_account"]),
        # То же нажатие второй раз ничего не открывает.
        ({**good, "click": "1"}, None),
        ({**good, "click": "2", "account": "чужой счёт"}, None),
        ({**good, "click": "3", "dataset": "другой файл"}, None),
        ({**good, "click": "4", "transaction": "нет такой"}, None),
        (None, None),
    ]
    for click, expected in clicks:
        monkeypatch.setattr(
            transaction_table, "_registry", lambda click=click, **_: click
        )
        assert show_registry(transactions, demo_scores[0], "file") == expected
