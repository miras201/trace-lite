"""Обновление страницы (F5) не закрывает файл."""

import pytest
from streamlit.testing.v1 import AppTest

from tests.test_app import APP, click, open_demo
from trace_lite import opened_file


def value(app, name):
    found = app.query_params[name]
    return found[0] if isinstance(found, list) else found


def refresh(address):
    """Новая сессия с тем же адресом: так браузер обновляет страницу."""
    app = AppTest.from_file(APP, default_timeout=60)
    for name, text in address.items():
        app.query_params[name] = text
    return app.run()


@pytest.fixture
def kept_files(monkeypatch):
    files = {}
    monkeypatch.setattr(opened_file, "_memory", lambda: files)
    return files


def test_demo_file_stays_open():
    app = open_demo()
    assert value(app, "file") == opened_file.DEMO
    again = refresh({"file": "demo", "screen": "groups", "group": "2"})
    assert again.toggle[0].value
    assert again.header[0].value == "Группа 2"


def test_uploaded_file_stays_open_until_closed(kept_files):
    opened_file._remember("abc", "мой <b>.csv", opened_file.DEMO_FILE.read_bytes())
    app = refresh({"file": "abc", "screen": "risks"})
    assert any("мой <b>.csv" in item.value for item in app.text)
    assert app.session_state["screen"] == "Риски"
    click(app, "Закрыть файл")
    assert "file" not in app.query_params
    assert not app.toggle[0].value
    assert not app.exception


def test_forgotten_file_asks_to_load_again():
    app = refresh({"file": "нет такого"})
    assert any("**Загрузите файл.**" in item.value for item in app.markdown)
    assert not app.exception


def test_only_last_files_are_kept(kept_files):
    for number in range(opened_file.MAX_FILES + 3):
        opened_file._remember(str(number), "a.csv", b"")
    assert list(kept_files) == [str(number) for number in range(3, 8)]
