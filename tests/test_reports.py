"""Экран «Отчёты» и сводка для руководителя."""

import re

import pytest

from tests.test_app import click, open_demo
from tests.test_rules import DEMO_FILE, make
from trace_lite.groups import find_groups
from trace_lite.loader import load_transactions
from trace_lite.quality import check
from trace_lite.reports_screen import FILES
from trace_lite.scoring import score_file
from trace_lite.search import find_all
from trace_lite.summary import build_summary, count_schemes, review_progress


def open_reports():
    app = open_demo()
    app.session_state["screen"] = "Отчёты"
    return app.run()


def test_every_file_has_a_button():
    app = open_reports()
    buttons = [button.key for button in app.button if (button.key or "").startswith("file ")]
    # results.csv отдаёт обычная кнопка скачивания.
    assert len(buttons) == len(FILES) - 1
    for key in buttons:
        app.button(key=key).click().run()
        assert not app.exception
        assert not app.error
        assert any("traceLiteDownload" in item.proto.body for item in app.get("html"))


def test_history_appears_on_reports_screen():
    app = open_reports()
    assert not app.dataframe
    app.session_state["screen"] = "Риски"
    app.run()
    click(app, "Отметить")
    app.session_state["screen"] = "Отчёты"
    app.run()
    table = app.dataframe[0].value
    assert list(table["Что сделано"]) == ["отметка поставлена"]
    assert re.fullmatch(r"\d\d\.\d\d\.\d{4} \d\d:\d\d", table["Когда"].iloc[0])


def test_progress_adds_up(demo_scores):
    _, accounts = demo_scores
    first, second, third = accounts["account"].iloc[:3]
    labels = {first: "отмечен", second: "обычные операции", third: "проверять дальше"}
    calm = accounts["account"].iloc[-1]
    progress = review_progress(
        accounts, {**labels, calm: "обычные операции"}, {second: "Семья"}
    )
    assert progress["всего"] == 61
    # Счёт с низким риском в этот счёт не входит.
    assert progress["с итогом"] == 2
    assert progress["отмечены, итога нет"] == 1
    assert progress["ещё не смотрели"] == 58
    assert progress["итог без причины"] == 1


def test_every_risky_transfer_is_counted_once():
    transactions = load_transactions(DEMO_FILE.read_bytes()).transactions
    scored, _ = score_file(transactions)
    schemes = count_schemes(scored, find_all(transactions))
    assert sum(count for _, count in schemes.values()) == 102
    assert all(cases <= count for cases, count in schemes.values())


@pytest.mark.parametrize("name", ["demo", "calm"])
def test_summary_is_one_page(name):
    transactions = make([])
    if name == "demo":
        transactions = load_transactions(DEMO_FILE.read_bytes()).transactions
    findings = find_all(transactions)
    scored, accounts = score_file(transactions)
    labels = {accounts["account"].iloc[0]: "обычные операции"}
    summary = build_summary(
        transactions,
        scored,
        accounts,
        find_groups(scored, findings),
        findings,
        labels,
        {},
        check("control"),
        "demo.csv",
    )
    assert len(re.findall(rb"/Type /Page\b", summary)) == 1
