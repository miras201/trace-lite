"""Работа аналитика: отметки, итоги проверки и комментарии.

Всё сохраняется в папку reviews рядом с app.py, отдельный файл на каждый
CSV. Поэтому после перезагрузки страницы работа не пропадает.
В репозиторий папка не попадает.
"""

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from trace_lite import VERSION
from trace_lite.text import excel_csv

FOLDER = Path(__file__).parent.parent / "reviews"

CONTINUE = "Проверять дальше"
ORDINARY = "Обычные операции"
NOT_ENOUGH = "Не хватает данных"
OUTCOMES = [CONTINUE, ORDINARY, NOT_ENOUGH]

MARKED = "отмечен"


def open_review(file_id):
    """Загружает прошлую работу с этим же файлом, если она была."""
    saved = _read(FOLDER / "{}.json".format(file_id))
    st.session_state["file_id"] = file_id
    st.session_state["marked_accounts"] = set(saved.get("marked_accounts", []))
    st.session_state["marked_transfers"] = set(saved.get("marked_transfers", []))
    st.session_state["outcomes"] = dict(saved.get("outcomes", {}))
    st.session_state["comments"] = dict(saved.get("comments", {}))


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
    }
    text = json.dumps(review, ensure_ascii=False, indent=2)
    path = FOLDER / "{}.json".format(st.session_state["file_id"])
    try:
        FOLDER.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except OSError:
        st.toast("Не удалось сохранить отметки на диск. Скачайте итоги проверки.")


def toggle_transfer(name):
    st.session_state["marked_transfers"] ^= {name}
    _save()


def toggle_accounts(accounts):
    """Отмечает все счета, а если отмечены уже все, снимает отметки.

    Прежний итог проверки у таких счетов убираем: он больше не верен.
    """
    marked = st.session_state["marked_accounts"]
    changed = set(accounts) - marked
    if changed:
        marked |= changed
    else:
        changed = set(accounts)
        marked -= changed
    for account in changed:
        st.session_state["outcomes"].pop(account, None)
    _save()


def unmark_transfer(name, accounts):
    """Снимает всё, из-за чего выделена карточка операции: одно нажатие, и она белая.

    Отметка счёта видна и на других карточках, поэтому о ней говорим отдельно.
    """
    st.session_state["marked_transfers"].discard(name)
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
    else:
        st.session_state["outcomes"][account] = outcome
        if outcome == ORDINARY:
            st.session_state["marked_accounts"].discard(account)
        else:
            st.session_state["marked_accounts"].add(account)
    _save()


def set_comment(account, text):
    if text.strip():
        st.session_state["comments"][account] = text
    else:
        st.session_state["comments"].pop(account, None)
    _save()


def account_labels():
    """Что известно о счёте: итог проверки или просто отметка."""
    labels = {name: MARKED for name in st.session_state["marked_accounts"]}
    for name, outcome in st.session_state["outcomes"].items():
        labels[name] = outcome.lower()
    return labels


def has_review():
    names = ("marked_accounts", "marked_transfers", "outcomes", "comments")
    return any(st.session_state[name] for name in names)


def review_csv(scored, accounts, file_name):
    """Список для работы: что отмечено, итог, комментарий и причины."""
    labels = account_labels()
    comments = st.session_state["comments"]
    rows = []
    for row in accounts.itertuples(index=False):
        if row.account in labels or row.account in comments:
            rows.append(
                {
                    "Что": "счёт",
                    "Номер": row.account,
                    "Риск": row.risk_score,
                    "Итог проверки": labels.get(row.account, ""),
                    "Комментарий": comments.get(row.account, ""),
                    "Причины": row.reasons,
                }
            )
    for row in scored.itertuples(index=False):
        if row.transaction_id in st.session_state["marked_transfers"]:
            rows.append(
                {
                    "Что": "операция",
                    "Номер": row.transaction_id,
                    "Риск": row.risk_score,
                    "Итог проверки": "отмечена",
                    "Комментарий": "",
                    "Причины": row.reasons,
                }
            )
    table = pd.DataFrame(rows)
    table["Причины"] = table["Причины"].str.replace("\n", "; ")
    table["Файл"] = file_name
    table["Версия правил"] = VERSION
    return excel_csv(table, ("Номер", "Комментарий", "Файл"))
