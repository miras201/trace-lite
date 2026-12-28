"""Адрес страницы, кнопки браузера «назад» и «вперёд», куда прокрутить."""

from tests.test_app import click, open_demo
from trace_lite.navigation import KEEP, RETURN, START


def address(app):
    """AppTest хранит каждый параметр адреса списком. Код файла проверяем отдельно."""
    return {
        name: value[0] if isinstance(value, list) else value
        for name, value in dict(app.query_params).items()
        if name != "file"
    }


def go(app, screen):
    app.session_state["screen"] = screen
    return app.run()


def press_browser_button(app, target):
    """Браузер меняет адрес сам и просит приложение перерисоваться."""
    for name in list(app.query_params):
        del app.query_params[name]
    for name, value in target.items():
        app.query_params[name] = value
    return app.run()


def test_every_step_changes_address():
    app = open_demo()
    assert address(app) == {}
    go(app, "Риски")
    assert address(app) == {"screen": "risks"}
    assert app.session_state["scroll"] == KEEP
    click(app, "Граф")
    account = app.session_state["account"]
    assert address(app) == {"screen": "risks", "account": account}
    assert app.session_state["scroll"] == START
    click(app, "← Назад к рискам")
    assert address(app) == {"screen": "risks"}
    assert app.session_state["scroll"] == RETURN


def test_button_under_numbers_leads_to_risks():
    app = open_demo()
    click(app, "Посмотреть 102 рискованные операции →")
    assert address(app) == {"screen": "risks"}
    assert app.session_state["scroll"] == START
    go(app, "Группы")
    assert app.session_state["scroll"] == KEEP
    assert not app.exception


def test_browser_buttons_open_previous_and_next_screen():
    app = go(open_demo(), "Группы")
    click(app, "Открыть")
    click(app, "Граф")
    graph = address(app)
    assert graph == {
        "screen": "groups",
        "group": "1",
        "account": app.session_state["account"],
    }
    press_browser_button(app, {"screen": "groups", "group": "1"})
    assert app.header[0].value == "Группа 1"
    assert app.session_state["scroll"] == RETURN
    press_browser_button(app, {})
    assert app.session_state["screen"] == "Данные"
    press_browser_button(app, graph)
    assert app.header[0].value == "Граф связей: {}".format(graph["account"])
    assert not app.exception


def test_wrong_address_does_not_break_application():
    app = open_demo()
    for target in (
        {"screen": "что угодно"},
        {"screen": "groups", "group": "999"},
        {"screen": "groups", "group": "-1"},
        {"screen": "risks", "account": "НЕТ ТАКОГО"},
    ):
        press_browser_button(app, target)
        assert not app.exception
        assert not app.session_state["graph_open"]
        assert "account" not in address(app)


def test_nothing_moves_while_screen_is_the_same():
    app = go(open_demo(), "Риски")
    visit = app.session_state["visit"]
    app.radio[0].set_value("Счета").run()
    assert app.session_state["visit"] == visit
