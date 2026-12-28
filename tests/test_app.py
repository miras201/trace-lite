"""Проходит путь аналитика: файл, список рисков, граф, отметка."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from trace_lite.source import EXAMPLE
from trace_lite.text import format_money

APP = Path(__file__).parent.parent / "app.py"


def open_demo():
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    click(app, "Открыть демо-файл")
    return app


def click(app, label):
    [button for button in app.button if button.label == label][0].click().run()


def test_analyst_path():
    app = open_demo()
    assert [metric.value for metric in app.metric] == [
        "1 000",
        "205",
        "52 570 190",
        "01.11.2026 – 30.11.2026",
    ]

    app.session_state["screen"] = "Риски"
    app.run()
    assert app.metric[0].value == "102"
    click(app, "Граф")
    assert app.session_state["graph_open"]
    account = app.session_state["account"]
    click(app, "Отметить для проверки")
    assert app.session_state["marked_accounts"] == {account}

    click(app, "← Назад к рискам")
    assert any("{}: отмечен".format(account) in text.proto.body for text in app.get("html"))
    click(app, "Отметить")
    assert len(app.session_state["marked_transfers"]) == 1

    app.session_state["screen"] = "Находки"
    app.run()
    assert not app.exception


def test_page_stays_in_range_after_fast_clicks():
    app = open_demo()
    app.session_state["screen"] = "Риски"
    app.run()
    app.session_state["page Операции высокий средний"] = -7
    app.run()
    assert any(text.value == "Страница 1 из 11" for text in app.markdown)


def test_empty_level_filter_stays_empty_until_choice():
    app = open_demo()
    app.session_state["screen"] = "Риски"
    app.run()
    app.pills[0].set_value([]).run()
    app.run()
    assert app.pills[0].value == []
    click(app, "Низкий")
    assert app.pills[0].value == ["низкий"]


def test_whole_group_can_be_marked_and_unmarked():
    app = open_demo()
    app.session_state["screen"] = "Группы"
    app.run()
    click(app, "Отметить всю группу")
    assert len(app.session_state["marked_accounts"]) == 6
    click(app, "Снять отметку")
    assert app.session_state["marked_accounts"] == set()
    click(app, "Открыть")
    click(app, "Граф")
    assert app.session_state["graph_open"]
    assert not app.exception


def test_example_on_first_screen_is_real(demo_scores):
    transactions, accounts = demo_scores
    scores = dict(zip(accounts["account"], accounts["risk_score"]))
    for (score, sender, _, amount, time), following in zip(EXAMPLE, EXAMPLE[1:]):
        assert scores[sender] == score
        rows = transactions[
            (transactions["sender_account"] == sender)
            & (transactions["receiver_account"] == following[1])
        ]
        row = rows[rows["amount"].map(format_money) == amount].iloc[0]
        assert row["timestamp"].strftime("%d.%m %H:%M") == time
    assert scores[EXAMPLE[-1][1]] == EXAMPLE[-1][0]


def test_demo_can_be_closed():
    app = open_demo()
    click(app, "Закрыть демо-файл")
    assert app.title[0].value == "Какие переводы проверить первыми?"
    assert not app.metric
    assert not app.exception
