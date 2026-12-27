"""Заметки команды прямо в приложении, только для разработки.

Включаются отдельно: streamlit run app.py -- --notes
Без этого параметра кнопок нет, пользователь их не видит.
Заметки лежат в notes.json рядом с app.py и не попадают в репозиторий.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

import streamlit as st

from trace_lite import VERSION

NOTES_FILE = Path(__file__).parent.parent / "notes.json"


def notes_enabled():
    return "--notes" in sys.argv


def load_notes():
    if not NOTES_FILE.exists():
        return []
    try:
        return json.loads(NOTES_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        # Испорченный файл не трогаем, чтобы его можно было спасти вручную.
        backup = NOTES_FILE.with_suffix(".broken.json")
        NOTES_FILE.replace(backup)
        return []


def save_notes(notes):
    text = json.dumps(notes, ensure_ascii=False, indent=2)
    NOTES_FILE.write_text(text, encoding="utf-8")


def add_note(place, text):
    notes = load_notes()
    notes.append(
        {
            "place": place,
            "text": text.strip(),
            "time": datetime.now().strftime("%d.%m %H:%M"),
        }
    )
    save_notes(notes)


def delete_note(position):
    notes = load_notes()
    if position < len(notes):
        del notes[position]
        save_notes(notes)


def notes_as_text(notes):
    """Текст для отправки: место в приложении и что исправить."""
    lines = []
    for number, note in enumerate(notes, start=1):
        lines.append("{}. Где: {}".format(number, note["place"]))
        lines.append("   Что: {}".format(note["text"].replace("\n", "\n   ")))
    return "\n".join(lines)


def note_button(place, container=st):
    """Кнопка заметки у блока. place описывает место словами."""
    if not notes_enabled():
        return
    count = st.session_state.get("note_places", []).count(place)
    label = "Заметка" if count == 0 else "Заметка: {}".format(count)
    if container.button(label, key="note {}".format(place), type="tertiary"):
        write_note(place)


@st.dialog("Заметка")
def write_note(place):
    st.caption(place)
    text = st.text_area("Что поправить")
    if st.button("Сохранить", type="primary") and text.strip():
        add_note(place, text)
        st.rerun()


def show_notes_panel():
    """Все заметки в боковой панели и текст, который можно скопировать."""
    if not notes_enabled():
        return
    notes = load_notes()
    # Места запоминаем один раз, чтобы не читать файл у каждой кнопки.
    st.session_state["note_places"] = [note["place"] for note in notes]
    with st.sidebar:
        st.header("Заметки: {}".format(len(notes)))
        st.caption("Версия {}".format(VERSION))
        if not notes:
            st.write("Нажмите «Заметка» у места, которое нужно поправить.")
            return
        st.write("Скопируйте всё кнопкой справа вверху и отправьте Claude:")
        st.code(notes_as_text(notes), language=None, wrap_lines=True)
        st.button("Удалить все", on_click=save_notes, args=([],))
        for position, note in enumerate(notes):
            with st.container(border=True):
                st.caption("{}, {}".format(note["place"], note["time"]))
                st.text(note["text"])
                st.button(
                    "Удалить",
                    key="delete note {}".format(position),
                    on_click=delete_note,
                    args=(position,),
                )
