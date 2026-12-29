"""Проходит путь аналитика: файл, список рисков, граф, отметка."""

import re
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).parent.parent / "app.py"


def open_demo():
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    return app.toggle[0].set_value(True).run()


def click(app, label):
    [button for button in app.button if button.label == label][0].click().run()


def test_analyst_path():
    app = open_demo()
    assert [metric.value for metric in app.metric] == ["1 000", "205", "52 570 190"]
    levels = "Низкий <b>895</b>", "Средний <b>3</b>", "Высокий <b>102</b>"
    pages = [text.proto.body for text in app.get("html")]
    assert any(all(level in page for level in levels) for page in pages)

    app.session_state["screen"] = "Риски"
    app.run()
    assert app.metric[0].value == "102"
    assert app.checkbox[0].disabled
    click(app, "Граф")
    assert app.session_state["graph_open"]
    account = app.session_state["account"]
    click(app, "Отметить для проверки")
    assert app.session_state["marked_accounts"] == {account}

    click(app, "← Назад к рискам")
    assert any("{}: отмечен".format(account) in text.proto.body for text in app.get("html"))
    click(app, "Отметить")
    assert len(app.session_state["marked_transfers"]) == 1
    app.checkbox[0].check().run()
    assert len([button for button in app.button if button.label == "Граф"]) < 10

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
    app.multiselect[0].set_value([]).run()
    app.run()
    assert app.multiselect[0].value == []
    click(app, "Низкий")
    assert app.multiselect[0].value == ["низкий"]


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


def test_styles_do_not_share_place_with_messages():
    """Блок из одних стилей Streamlit кладёт к st.toast, и сообщение его стирает."""
    pages = [text.proto.body for text in open_demo().get("html")]
    assert any("st-key-marked-card" in page for page in pages)
    for page in pages:
        assert re.sub(r"<style>.*?</style>", "", page, flags=re.DOTALL).strip()
