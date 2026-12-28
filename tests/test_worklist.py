"""Рабочий список для Excel."""

from datetime import datetime
from io import BytesIO

import pytest
from openpyxl import load_workbook

from tests.test_app import click, open_demo
from tests.test_groups_and_report import HISTORY
from tests.test_rules import DEMO_FILE
from trace_lite.groups import find_groups
from trace_lite.loader import load_transactions
from trace_lite.search import find_all
from trace_lite.worklist import build_worklist


@pytest.fixture
def book(demo_scores):
    scored, accounts = demo_scores
    findings = find_all(load_transactions(DEMO_FILE.read_bytes()).transactions)
    review = {
        "labels": {"ACC0207": "проверять дальше", "ACC0005": "отмечен"},
        "comments": {"ACC0207": "=1+1", "ACC0001": "Знакомый\x00"},
        "marked_transfers": {scored["transaction_id"].iloc[-1]},
        "history": HISTORY,
    }
    groups = find_groups(scored, findings)
    data = build_worklist(scored, accounts, groups, findings, review, "demo.csv")
    return load_workbook(BytesIO(data))


def rows_of(sheet):
    header, *rows = sheet.iter_rows(values_only=True)
    return [dict(zip(header, row)) for row in rows]


def test_all_risky_and_touched_accounts_are_listed(book, demo_scores):
    _, accounts = demo_scores
    rows = {row["Счёт"]: row for row in rows_of(book["Счета"])}
    risky = set(accounts.loc[accounts["risk_score"] >= 40, "account"])
    assert set(rows) == risky | {"ACC0207", "ACC0005", "ACC0001"}
    assert rows["ACC0207"]["Итог проверки"] == "Проверять дальше"
    assert rows["ACC0001"]["Комментарий"] == "Знакомый"
    assert rows["ACC0055"]["Осталось из схемы"] == 673100
    assert "Спросить владельца первого счёта" in rows["ACC0207"]["Что проверить"]
    risks = [row["Риск"] for row in rows_of(book["Счета"])]
    assert risks == sorted(risks, reverse=True)


def test_foreign_text_is_not_a_formula(book):
    for sheet in book:
        for row in sheet.iter_rows():
            assert all(cell.data_type != "f" for cell in row)


def test_transfers_and_groups_are_listed(book, demo_scores):
    scored, _ = demo_scores
    transfers = rows_of(book["Операции"])
    assert len(transfers) == int((scored["risk_score"] >= 40).sum()) + 1
    assert transfers[-1]["Отмечена"] == "да"
    assert len(rows_of(book["Группы"])) == 12


def test_history_is_listed(book):
    row = rows_of(book["История"])[0]
    assert row["Когда"] == datetime(2026, 12, 28, 19, 40, 5)
    assert row["Комментарий"] == HISTORY[0]["text"]


def test_button_builds_worklist():
    app = open_demo()
    app.session_state["screen"] = "Риски"
    app.run()
    click(app, "Рабочий список (Excel)")
    assert not app.exception
    assert not app.error
