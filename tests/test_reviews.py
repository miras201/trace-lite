"""Итог проверки, сохранение работы аналитика и список для скачивания."""

import csv
import io

from trace_lite import VERSION, reviews
from tests.test_app import click, open_demo


def open_risky_account(app):
    app.session_state["screen"] = "Риски"
    app.run()
    click(app, "Граф")
    return app.session_state["account"]


def choose(app, outcome):
    app.get("button_group")[-1].set_value(outcome).run()


def test_outcome_changes_mark():
    app = open_demo()
    account = open_risky_account(app)
    choose(app, reviews.CONTINUE)
    assert app.session_state["outcomes"] == {account: reviews.CONTINUE}
    assert app.session_state["marked_accounts"] == {account}
    choose(app, reviews.ORDINARY)
    assert app.session_state["outcomes"] == {account: reviews.ORDINARY}
    assert app.session_state["marked_accounts"] == set()
    click(app, "Отметить для проверки")
    assert app.session_state["outcomes"] == {}
    assert app.session_state["marked_accounts"] == {account}
    assert not app.exception


def mark_buttons(app):
    """Подписи кнопок отметки на первой странице рисков."""
    return [button.label for button in app.button if button.key.startswith("mark ")]


def test_card_needs_only_one_mark():
    app = open_demo()
    account = open_risky_account(app)
    click(app, "Отметить для проверки")
    click(app, "← Назад к рискам")
    # Счёт отмечен на графе, поэтому карточка его операции уже отмечена.
    assert mark_buttons(app)[0] == "Снять отметку"
    click(app, "Снять отметку")
    assert app.session_state["marked_accounts"] == set()
    assert app.session_state["marked_transfers"] == set()
    assert set(mark_buttons(app)) == {"Отметить"}
    assert account in app.toast[0].value

    click(app, "Отметить")
    assert mark_buttons(app)[0] == "Снять отметку"
    click(app, "Снять отметку")
    assert set(mark_buttons(app)) == {"Отметить"}
    assert not app.toast
    assert not app.exception


def test_work_is_kept_after_page_reload():
    app = open_demo()
    account = open_risky_account(app)
    app.text_area[0].set_value("Позвонить владельцу").run()
    choose(app, reviews.NOT_ENOUGH)

    reloaded = open_demo()
    assert reloaded.session_state["outcomes"] == {account: reviews.NOT_ENOUGH}
    assert reloaded.session_state["marked_accounts"] == {account}
    assert reloaded.session_state["comments"] == {account: "Позвонить владельцу"}


def test_broken_review_file_does_not_stop_application():
    open_risky_account(open_demo())
    app = open_demo()
    reviews.FOLDER.mkdir(exist_ok=True)
    name = "{}.json".format(app.session_state["file_id"])
    (reviews.FOLDER / name).write_text("{", encoding="utf-8")
    app = open_demo()
    assert app.session_state["outcomes"] == {}
    assert not app.exception


def test_review_list(monkeypatch, demo_scores):
    scored, accounts = demo_scores
    state = {
        "marked_accounts": {"ACC0076"},
        "marked_transfers": {scored["transaction_id"].iloc[0]},
        "outcomes": {"ACC0076": reviews.CONTINUE},
        "comments": {"ACC0076": "=1+1", "ACC0005": "Знакомый"},
    }
    monkeypatch.setattr(reviews.st, "session_state", state)
    text = reviews.review_csv(scored, accounts, "demo.csv").decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text), delimiter=";"))
    assert len(rows) == 3
    by_name = {row["Номер"]: row for row in rows}
    assert by_name["ACC0076"]["Итог проверки"] == "проверять дальше"
    assert by_name["ACC0076"]["Комментарий"] == "'=1+1"
    assert by_name["ACC0005"]["Итог проверки"] == ""
    assert {row["Версия правил"] for row in rows} == {VERSION}
