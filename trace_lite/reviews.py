"""Работа аналитика: отметки, итоги проверки, комментарии и их история.

Всё сохраняется в папку reviews рядом с app.py, отдельный файл на каждый
CSV. Поэтому после перезагрузки страницы работа не пропадает.
В репозиторий папка не попадает.
"""

import json
from datetime import datetime
from pathlib import Path

import streamlit as st

FOLDER = Path(__file__).parent.parent / "reviews"

CONTINUE = "Проверять дальше"
ORDINARY = "Обычные операции"
NOT_ENOUGH = "Не хватает данных"
OUTCOMES = [CONTINUE, ORDINARY, NOT_ENOUGH]

MARKED = "отмечен"
# Что пишется в историю.
MARK = "отметка поставлена"
UNMARK = "отметка снята"
NO_OUTCOME = "итог убран"
COMMENT = "комментарий"
NO_COMMENT = "комментарий удалён"


def open_review(file_id):
    """Загружает прошлую работу с этим же файлом, если она была."""
    saved = _read(FOLDER / "{}.json".format(file_id))
    st.session_state["file_id"] = file_id
    st.session_state["marked_accounts"] = set(saved.get("marked_accounts", []))
    st.session_state["marked_transfers"] = set(saved.get("marked_transfers", []))
    st.session_state["outcomes"] = dict(saved.get("outcomes", {}))
    st.session_state["comments"] = dict(saved.get("comments", {}))
    st.session_state["history"] = list(saved.get("history", []))


def _read(path):
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return saved if isinstance(saved, dict) else {}


def _save():
    review = {
        "marked_accounts": sorted(st.session_state["marked_accounts"]),
        "marked_transfers": sorted(st.session_state["marked_transfers"]),
        "outcomes": st.session_state["outcomes"],
        "comments": st.session_state["comments"],
        "history": st.session_state["history"],
    }
    text = json.dumps(review, ensure_ascii=False, indent=2)
    path = FOLDER / "{}.json".format(st.session_state["file_id"])
    try:
        FOLDER.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except OSError:
        st.toast("Не удалось сохранить отметки на диск. Скачайте рабочий список.")


def _remember(names, action, text=""):
    """Запись в историю: когда, с чем, что сделано и что написано."""
    st.session_state["history"].append(
        {
            "time": datetime.now().isoformat(timespec="seconds"),
            "names": sorted(names),
            "action": action,
            "text": text,
        }
    )


def history_of(names=None):
    """Записи по порядку. names: только об этих счетах и операциях."""
    records = st.session_state["history"]
    if names is None:
        return records
    names = set(names)
    return [
        {**record, "names": [name for name in record["names"] if name in names]}
        for record in records
        if names.intersection(record["names"])
    ]


def moment(record):
    return datetime.fromisoformat(record["time"])


def toggle_transfer(name):
    marked = st.session_state["marked_transfers"]
    marked ^= {name}
    _remember([name], MARK if name in marked else UNMARK)
    _save()


def toggle_accounts(accounts):
    """Отмечает все счета, а если отмечены уже все, снимает отметки.

    Прежний итог проверки у таких счетов убираем: он больше не верен.
    """
    marked = st.session_state["marked_accounts"]
    changed = set(accounts) - marked
    action = MARK if changed else UNMARK
    if changed:
        marked |= changed
    else:
        changed = set(accounts)
        marked -= changed
    _remember(changed, action)
    decided = changed.intersection(st.session_state["outcomes"])
    if decided:
        _remember(decided, NO_OUTCOME)
    for account in decided:
        del st.session_state["outcomes"][account]
    _save()


def unmark_transfer(name, accounts):
    """Снимает всё, из-за чего выделена карточка операции: одно нажатие, и она белая.

    Отметка счёта видна и на других карточках, поэтому о ней говорим отдельно.
    """
    if name in st.session_state["marked_transfers"]:
        st.session_state["marked_transfers"].discard(name)
        _remember([name], UNMARK)
    marked = sorted(st.session_state["marked_accounts"].intersection(accounts))
    if not marked:
        _save()
        return
    toggle_accounts(marked)
    st.toast("Отметка снята и со счёта: {}".format(", ".join(marked)))


def set_outcome(account, outcome):
    """Обычные операции больше проверять не нужно, поэтому отметка снимается."""
    if outcome is None:
        st.session_state["outcomes"].pop(account, None)
        _remember([account], NO_OUTCOME)
    else:
        _remember([account], "итог: {}".format(outcome.lower()))
        st.session_state["outcomes"][account] = outcome
        if outcome == ORDINARY:
            st.session_state["marked_accounts"].discard(account)
        else:
            st.session_state["marked_accounts"].add(account)
    _save()


def set_comment(account, text):
    if text == st.session_state["comments"].get(account, ""):
        return
    if text.strip():
        st.session_state["comments"][account] = text
        _remember([account], COMMENT, text.strip())
    else:
        st.session_state["comments"].pop(account, None)
        _remember([account], NO_COMMENT)
    _save()


def account_labels():
    """Что известно о счёте: итог проверки или просто отметка."""
    labels = {name: MARKED for name in st.session_state["marked_accounts"]}
    for name, outcome in st.session_state["outcomes"].items():
        labels[name] = outcome.lower()
    return labels
