"""Окно чата справа внизу. Есть на каждой странице."""

import time
from html import escape

import streamlit as st

from trace_lite.ai_client import AiError, KeyProblem, explain
from trace_lite.ai_facts import LABEL, Labels, find_label
from trace_lite.ai_key import ask_for_key, find_key, forget_key
from trace_lite.chat import (
    GRAPH,
    MAX_QUESTION,
    Reply,
    ask,
    asks_to_explain,
    explanation_text,
    make_message,
    quick_reply,
)
from trace_lite.chat_window import prepare_window
from trace_lite.local_answers import (
    BY_PROGRAM,
    EXPLAIN,
    local_reply,
    ready_questions,
)
from trace_lite.page_facts import explanation_facts, page_facts, page_title
from trace_lite.text import keep_numbers_whole

HEIGHT = 330


def show_chat(scores, transfers):
    """scores: счёт -> оценка, transfers: операция -> её два счёта."""
    prepare_window()
    _show(scores, transfers)


def _toggle():
    st.session_state["chat_open"] = not st.session_state.get("chat_open", False)


def _pick(question):
    st.session_state["chat_question"] = question


def _go(screen, account):
    """Открывает нужный экран. Работает как нажатия самого человека."""
    st.session_state["graph_open"] = screen == GRAPH
    if screen == GRAPH:
        st.session_state["account"] = account
        # Граф открывается поверх рисков или групп, туда же ведёт «Назад».
        if st.session_state["screen"] in ("Риски", "Группы"):
            return
        screen = "Риски"
    st.session_state["screen"] = screen
    st.session_state["group"] = None


@st.fragment
def _show(scores, transfers):
    """Фрагмент: пока чат думает, страница не перерисовывается."""
    with st.container(key="chat"):
        if not st.session_state.get("chat_open"):
            st.button(
                "Спросить",
                key="chat show",
                type="primary",
                icon=":material/chat:",
                on_click=_toggle,
            )
            return
        with st.container(key="chat panel"):
            _show_panel(scores, transfers)


def _show_panel(scores, transfers):
    page = page_title()
    head = st.container(
        horizontal=True,
        horizontal_alignment="distribute",
        vertical_alignment="center",
        key="chat head",
    )
    title = "**Помощник** :gray[страница «{}»]".format(page)
    head.markdown(title, width="content")
    head.button("Закрыть", key="chat hide", type="tertiary", on_click=_toggle)

    key = find_key()
    _start_over_with_new_file(scores, transfers)
    messages = st.session_state["chat_messages"]
    talk = st.container(height=HEIGHT, border=False, autoscroll=True, key="chat talk")
    with talk:
        if not messages:
            st.write(
                "Отвечаю по открытой странице. Если ответ на другой, подскажу, "
                "куда нажать. Окно можно двигать за заголовок и растягивать за края."
            )
        for number, message in enumerate(messages):
            _show_message(number, message)
        # Готовые вопросы: по ним видно, о чём здесь можно спросить.
        if _needs_ideas(messages, page):
            for idea in ready_questions(page, page_facts()):
                st.button(idea, key="idea {}".format(idea), on_click=_pick, args=(idea,))

    typed = st.chat_input(
        "Вопрос об этой странице", key="chat input", max_chars=MAX_QUESTION
    )
    if key:
        st.caption("Черновик ИИ. Номера и числа сверены с данными.")
    else:
        with st.expander("Сейчас отвечает программа. Подключить ИИ"):
            ask_for_key()
    question = st.session_state.pop("chat_question", None) or typed
    if not question:
        return
    with talk:
        _bubble("trace-question", escape(question))
        with st.spinner("Смотрю на страницу"):
            reply = _answer(question, page, scores, transfers, messages, key)
    messages.append(
        {
            "place": _place(page),
            "question": question,
            "reply": reply,
            "id": time.time_ns(),
        }
    )
    st.rerun(scope="fragment")


def _needs_ideas(messages, page):
    if messages and messages[-1]["reply"].unclear:
        return True
    return all(message["place"] != _place(page) for message in messages)


def _place(page):
    """У каждого счёта и каждой группы готовые вопросы предлагаем заново."""
    if page == GRAPH:
        return page, st.session_state["account"]
    return page, st.session_state.get("group")


def _answer(question, page, scores, transfers, messages, key):
    facts = page_facts()
    is_first = not messages
    if page == GRAPH and asks_to_explain(question):
        question = EXPLAIN
        if key:
            return _explain_account(ready_questions(page, facts)[EXPLAIN], key)
    ready = ready_questions(page, facts).get(question)
    if ready:
        return Reply(ready, note=BY_PROGRAM)
    reply = quick_reply(question, page, facts, scores, transfers, is_first)
    if reply is not None:
        return reply
    if not key:
        return local_reply(question, page, facts, scores, transfers)
    labels = st.session_state["chat_labels"]
    history = [
        {"вопрос": message["question"], "ответ": _plain(message["reply"])}
        for message in messages
    ]
    message = make_message(question, page, facts, labels, history, scores, transfers)
    try:
        return _ask(message, page, labels.names(), key)
    except AiError as problem:
        return _instead_of_ai(local_reply(question, page, facts, scores, transfers), problem)


def _explain_account(ready, key):
    """Записка об открытом счёте. ready: что ответить, если ИИ молчит."""
    facts = explanation_facts()
    try:
        answer = _explain(facts, key)
    except AiError as problem:
        return _instead_of_ai(Reply(ready), problem)
    return Reply(
        explanation_text(answer),
        names=facts.names,
        hidden=answer.hidden,
        model=answer.model,
    )


def _instead_of_ai(reply, problem):
    if isinstance(problem, KeyProblem):
        forget_key()
    reply.note = "{} Пока ответила программа.".format(problem)
    return reply


@st.cache_data(show_spinner=False, max_entries=300)
def _explain(facts, _key):
    return explain(facts, _key)


@st.cache_data(show_spinner=False, max_entries=500)
def _ask(message, page, names, _key):
    """Одинаковый вопрос на той же странице не тратит лимит дважды."""
    return ask(message, page, names, _key)


def _start_over_with_new_file(scores, transfers):
    """Разговор относится к одному файлу. Метки в нём не меняются."""
    file_id = st.session_state["file_id"] if scores else None
    if "chat_messages" in st.session_state and st.session_state["chat_file"] == file_id:
        return
    st.session_state["chat_file"] = file_id
    st.session_state["chat_messages"] = []
    st.session_state["chat_labels"] = Labels(scores, transfers)


def _plain(reply):
    """Ответ с настоящими номерами: перед отправкой они снова станут метками."""
    return LABEL.sub(
        lambda found: reply.names.get(find_label(found), found.group()), reply.text
    )


def _show_message(number, message):
    reply = message["reply"]
    _bubble("trace-question", escape(message["question"]))
    _bubble("trace-answer", real_names(reply.text, reply.names), message["id"])
    if reply.note:
        st.caption(reply.note)
    if reply.hidden and reply.names:
        st.caption("Скрыто непроверенных предложений: {}".format(reply.hidden))
    if reply.screen:
        target = "граф {}".format(reply.account) if reply.account else reply.screen
        if st.button(
            "Открыть {}".format(target if reply.account else "«{}»".format(target)),
            key="chat go {}".format(number),
            on_click=_go,
            args=(reply.screen, reply.account),
        ):
            st.rerun()


def real_names(text, names):
    """Возвращает номера на место меток. Чужой текст экранируется."""

    def replace(found):
        name = names.get(find_label(found))
        return "<b>{}</b>".format(escape(name)) if name else found.group()

    return LABEL.sub(replace, escape(keep_numbers_whole(text)))


def _bubble(kind, text, answer=""):
    """answer: номер ответа. Браузер печатает каждый номер только один раз."""
    st.html('<div class="{}" data-answer="{}">{}</div>'.format(kind, answer, text))
