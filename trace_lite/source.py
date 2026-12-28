"""Откуда взяты операции: свой CSV или демо-файл, и начальный экран."""

import re
from pathlib import Path

import streamlit as st

from trace_lite.loader import REQUIRED_COLUMNS
from trace_lite.notes import note_button

DEMO_FILE = Path(__file__).parent.parent / "data" / "transactions.csv"
MAX_NAME = 30

# Настоящая цепочка из демо-файла: оценка, счёт, роль и перевод следующему.
# Тест сверяет её с расчётом, чтобы пример не разошёлся с системой.
EXAMPLE = [
    (90, "ACC0207", "начало цепочки", "763 000 ₸", "28.11 19:38"),
    (100, "ACC0200", "посредник", "734 100 ₸", "28.11 20:02"),
    (100, "ACC0052", "посредник", "702 600 ₸", "28.11 20:26"),
    (100, "ACC0192", "посредник", "673 100 ₸", "28.11 20:55"),
    (85, "ACC0055", "конец цепочки", "", ""),
]


def current_file():
    """Имя и содержимое выбранного файла или (None, None)."""
    uploaded = st.session_state.get("upload")
    if uploaded is not None:
        return uploaded.name, uploaded.getvalue()
    if st.session_state.get("demo"):
        return DEMO_FILE.name, DEMO_FILE.read_bytes()
    return None, None


def is_demo(raw):
    """Файл кейса. Git на Windows меняет концы строк, поэтому их не сравниваем."""
    return raw.splitlines() == DEMO_FILE.read_bytes().splitlines()


def _open_demo():
    st.session_state["demo"] = True


def _close_demo():
    st.session_state["demo"] = False


def show_start(problem):
    """Начальный экран: что умеет система и откуда взять операции."""
    text, choice = st.columns([1.1, 1], gap="large", vertical_alignment="center")
    text.title("Какие переводы проверить первыми?")
    text.markdown(
        "Загрузите CSV с операциями. Система поставит каждой оценку риска от 0 до 100, "
        "объяснит причину и покажет путь денег. Решение принимает человек."
    )
    with choice.container(key="start"):
        _uploader()
        st.button(
            "Открыть демо-файл", type="primary", on_click=_open_demo, width="stretch"
        )
    if problem:
        st.error(problem)
    st.caption("Нужные колонки: {}.".format(", ".join(REQUIRED_COLUMNS)))
    st.space("small")
    st.write(
        "Пример из демо-файла: 763 000 ₸ прошли через трёх посредников за 1 ч 16 мин. "
        "Число в круге это риск счёта."
    )
    st.html(_example_html())
    note_button("Начальный экран")


def _example_html():
    parts = []
    for score, account, role, amount, time in EXAMPLE:
        parts.append(
            '<div class="trace-node"><b>{}</b>{}<br>{}</div>'.format(score, account, role)
        )
        if amount:
            parts.append(
                '<div class="trace-arrow"><span>{}<br>{}</span></div>'.format(amount, time)
            )
    return '<div class="trace-path">{}</div>'.format("".join(parts))


def show_source(place, file_name):
    """Имя открытого файла в верхней строке, по нажатию можно взять другой."""
    with place.popover(_label(file_name), icon=":material/description:"):
        _uploader()
        if st.session_state.get("upload") is None:
            st.button("Закрыть демо-файл", on_click=_close_demo, width="stretch")
        note_button("Верхняя строка")


def _uploader():
    # Свой файл заменяет демо: если его убрать, откроется начальный экран.
    st.file_uploader(
        "CSV-файл с транзакциями", type=["csv"], key="upload", on_change=_close_demo
    )


def _label(file_name):
    """Чужое имя файла: короткое и без разметки."""
    if len(file_name) > MAX_NAME:
        file_name = "{}…".format(file_name[: MAX_NAME - 1])
    return re.sub(r"([\\`*_{}\[\]()#+\-.!:$~<>|])", r"\\\1", file_name)
