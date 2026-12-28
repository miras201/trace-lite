"""Кнопка «Объясни этот счёт»: черновик записки от ИИ на экране графа."""

import os
from html import escape

import streamlit as st

from trace_lite.ai_client import AiError, KeyProblem, explain
from trace_lite.ai_facts import LABEL, collect_facts, find_label
from trace_lite.notes import note_button
from trace_lite.text import keep_numbers_whole

KEY_PAGE = "https://aistudio.google.com/apikey"
KEY_NAME = "GEMINI_API_KEY"


def explain_button(account, place):
    """Кнопка в карточке счёта. Ответ появляется под карточкой."""
    place.button(
        "Объясни этот счёт",
        key="explain",
        icon=":material/auto_awesome:",
        help="ИИ расскажет простыми словами, почему счёт получил такую оценку",
        on_click=_open,
        args=(account,),
    )


def _open(account):
    st.session_state["ai_account"] = account


def _close():
    st.session_state["ai_account"] = None


@st.fragment
def show_explanation(account, transactions, findings, scored, accounts, groups):
    """Фрагмент: пока ИИ думает, остальной экран работает."""
    if st.session_state.get("ai_account") != account:
        return
    facts = collect_facts(account, transactions, findings, scored, accounts, groups)
    with st.container(border=True, key="ai"):
        title, close = st.columns([8, 1.2], vertical_alignment="center")
        title.markdown("**Объяснение от ИИ** :orange-background[черновик]")
        if close.button("Скрыть", key="ai hide", type="tertiary", on_click=_close):
            st.rerun()
        key = find_key()
        if not key:
            ask_for_key("explain")
        else:
            _show_answer(facts, key)
        with st.expander("Что отправляется в ИИ"):
            st.write(
                "Только посчитанные признаки. Номера счетов и операций заменены метками, "
                "настоящие остаются на этом компьютере."
            )
            st.code(facts.text, language="json", height=320)
        note_button("Граф → объяснение от ИИ")


def _show_answer(facts, key):
    # Номер попытки: «Спросить ещё раз» просит новый ответ, а не прежний.
    counts = st.session_state.setdefault("ai_attempts", {})
    attempt = counts.get(facts.text, 0)
    try:
        answer = _explain(facts, attempt, key)
    except KeyProblem as problem:
        forget_key()
        st.error(str(problem))
        ask_for_key("explain")
        return
    except AiError as problem:
        st.warning(str(problem))
        if st.button("Попробовать ещё раз", key="ai retry"):
            st.rerun(scope="fragment")
        return

    st.html(_answer_html(answer, facts.names))
    st.caption(_check_text(answer))
    if st.button("Спросить ещё раз", key="ai again"):
        counts[facts.text] = attempt + 1
        st.rerun(scope="fragment")


@st.cache_data(show_spinner="ИИ читает признаки счёта", max_entries=300)
def _explain(facts, attempt, _key):
    """Одинаковый вопрос не тратит лимит дважды. Ключ в память не попадает."""
    return explain(facts, _key)


def _answer_html(answer, names):
    parts = ["<p>{}</p>".format(real_names(" ".join(answer.summary), names))]
    for title, texts in (
        ("На чём основано", answer.evidence),
        ("Возможно и честное объяснение", answer.innocent),
        ("Что проверить сначала", answer.checks),
    ):
        if texts:
            items = "".join(
                "<li>{}</li>".format(real_names(text, names)) for text in texts
            )
            parts.append("<b>{}</b><ul>{}</ul>".format(title, items))
    return '<div style="line-height: 1.6;">{}</div>'.format("".join(parts))


def real_names(text, names):
    """Возвращает номера на место меток. Чужой текст экранируется."""

    def replace(found):
        name = names.get(find_label(found))
        return "<b>{}</b>".format(escape(name)) if name else found.group()

    return LABEL.sub(replace, escape(keep_numbers_whole(text)))


def _check_text(answer):
    text = (
        "Написал {}. Программа сверила номера и числа с данными. "
        "Решение принимает человек.".format(answer.model)
    )
    if answer.hidden:
        text += " Скрыто предложений, которые не прошли проверку: {}.".format(
            answer.hidden
        )
    return text


def find_key():
    """Ключ из поля на экране, из переменной окружения или из secrets.toml."""
    key = st.session_state.get("ai_key") or os.environ.get(KEY_NAME)
    if key:
        return key
    try:
        return st.secrets.get(KEY_NAME)
    except FileNotFoundError:
        return None


def forget_key():
    st.session_state.pop("ai_key", None)


def ask_for_key(place):
    """place: где стоит поле, чтобы у каждой формы был свой ключ виджета."""
    st.write(
        "Нужен бесплатный ключ Gemini. Создайте его на [aistudio.google.com/apikey]({}) "
        "и вставьте сюда. Без ключа всё остальное работает как обычно.".format(KEY_PAGE)
    )
    with st.form("ai key {}".format(place), border=False):
        key = st.text_input("Ключ Gemini", type="password", autocomplete="off")
        sent = st.form_submit_button("Готово", type="primary")
    st.caption("Ключ хранится только до закрытия страницы и никуда не записывается.")
    if sent and key.strip():
        st.session_state["ai_key"] = key.strip()
        st.rerun(scope="fragment")
