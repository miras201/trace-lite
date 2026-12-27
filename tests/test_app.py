"""Проходит путь аналитика: файл, список рисков, граф, отметка."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).parent.parent / "app.py"


def click(app, label):
    [button for button in app.button if button.label == label][0].click().run()


def test_analyst_path():
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    app.toggle[0].set_value(True).run()
    assert [metric.value for metric in app.metric] == ["1 000", "205", "52 570 190"]

    app.session_state["screen"] = "Риски"
    app.run()
    assert app.metric[0].value == "102"
    click(app, "Граф")
    assert app.session_state["graph_open"]
    account = app.session_state["account"]
    click(app, "Отметить для проверки")
    assert app.session_state["marked_accounts"] == {account}

    click(app, "← Назад к рискам")
    assert any("{} отмечен".format(account) in text.proto.body for text in app.get("html"))
    click(app, "Отметить")
    assert len(app.session_state["marked_transfers"]) == 1

    app.session_state["screen"] = "Находки"
    app.run()
    assert not app.exception


def test_page_stays_in_range_after_fast_clicks():
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    app.toggle[0].set_value(True).run()
    app.session_state["screen"] = "Риски"
    app.run()
    app.session_state["page Операции высокий средний"] = -7
    app.run()
    assert any(text.value == "Страница 1 из 11" for text in app.markdown)


def test_empty_level_filter_stays_empty_until_choice():
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    app.toggle[0].set_value(True).run()
    app.session_state["screen"] = "Риски"
    app.run()
    app.multiselect[0].set_value([]).run()
    app.run()
    assert app.multiselect[0].value == []
    click(app, "Низкий")
    assert app.multiselect[0].value == ["низкий"]


def test_whole_group_can_be_marked_and_unmarked():
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    app.toggle[0].set_value(True).run()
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
