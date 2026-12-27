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
    assert app.session_state["screen"] == "Граф"
    account = app.session_state["account"]
    click(app, "Отметить для проверки")
    assert app.session_state["marked"] == {account}

    app.session_state["screen"] = "Находки"
    app.run()
    assert not app.exception
