"""Какой файл открыт. После обновления страницы (F5) он остаётся на месте.

Streamlit при обновлении страницы забывает загруженный файл. Поэтому его содержимое
лежит в памяти программы, а в адресе страницы записан короткий код файла. На диск
файл не пишется и пропадает, когда программу остановили.
"""

from hashlib import sha256
from pathlib import Path

import streamlit as st

DEMO_FILE = Path(__file__).parent.parent / "data" / "transactions.csv"
DEMO = "demo"
CODE_LENGTH = 12
MAX_FILES = 5


@st.cache_resource(show_spinner=False)
def _memory():
    """Код файла -> (имя, содержимое). Общая для всех вкладок."""
    return {}


def read_source():
    """Возвращает имя файла, его содержимое и код для адреса страницы."""
    state = st.session_state
    if "kept_file" not in state:
        # Страницу только что открыли или обновили: файл записан в адресе.
        state["kept_file"] = st.query_params.get("file", "")
        state["demo"] = state["kept_file"] == DEMO

    uploaded = st.file_uploader("CSV-файл с транзакциями", type=["csv"])
    if uploaded is not None:
        raw = uploaded.getvalue()
        code = sha256(raw).hexdigest()[:CODE_LENGTH]
        _remember(code, uploaded.name, raw)
        state["kept_file"] = ""
        return uploaded.name, raw, code

    kept = _memory().get(state["kept_file"])
    if kept is not None:
        name, raw = kept
        text, action = st.columns([6, 1], vertical_alignment="center")
        # Имя файла чужое, поэтому выводим его без разметки.
        text.text("Открыт файл {}".format(name))
        action.button("Закрыть файл", on_click=_close, use_container_width=True)
        return name, raw, state["kept_file"]
    if st.toggle("Показать демо-файл", key="demo"):
        return DEMO_FILE.name, DEMO_FILE.read_bytes(), DEMO
    if "file" in st.query_params:
        del st.query_params["file"]
    return None, None, None


def is_demo(raw):
    """Файл кейса. Git на Windows меняет концы строк, поэтому их не сравниваем."""
    return raw.splitlines() == DEMO_FILE.read_bytes().splitlines()


def _remember(code, name, raw):
    files = _memory()
    files[code] = (name, raw)
    while len(files) > MAX_FILES:
        del files[next(iter(files))]


def _close():
    st.session_state["kept_file"] = ""
