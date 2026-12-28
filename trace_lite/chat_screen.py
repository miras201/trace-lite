"""Окно чата справа внизу. Есть на каждой странице."""

from html import escape

import streamlit as st

from trace_lite.ai_client import AiError, KeyProblem
from trace_lite.ai_facts import LABEL, Labels, find_label
from trace_lite.ai_screen import ask_for_key, find_key, forget_key, real_names
from trace_lite.chat import (
    GRAPH,
    MAX_QUESTION,
    Reply,
    ask,
    make_message,
    quick_reply,
)
from trace_lite.page_facts import page_facts, page_title

HEIGHT = 330
# Готовые вопросы: по ним видно, о чём здесь можно спросить.
IDEAS = {
    "Начало": ["Что умеет система?", "Какой файл нужен?"],
    "Данные": ["Какой перевод самый крупный?", "Через какой канал переводят чаще?"],
    "Риски": ["С кого начать проверку?", "Почему у первой операции такой риск?"],
    "Группы": ["Какая группа самая крупная?", "Что произошло в первой группе?"],
    "Находки": ["Какое правило сработало чаще всего?", "Что такое транзитный счёт?"],
    "Качество": ["Как часто система ошибается?", "Почему система отмечает зря?"],
    GRAPH: ["Почему такой риск?", "Что проверить сначала?"],
}

STYLES = """
<style>
.st-key-chat { position: fixed; right: 24px; bottom: 24px; width: auto; z-index: 1000; }
.st-key-chat-panel {
    width: min(400px, calc(100vw - 32px));
    padding: 14px 16px;
    border: 1px solid #D5DAE1;
    border-radius: 12px;
    background: white;
    box-shadow: 0 8px 28px rgba(31, 41, 55, 0.18);
}
.trace-question, .trace-answer {
    width: fit-content;
    max-width: 92%;
    padding: 8px 12px;
    border-radius: 10px;
    font-size: 0.95rem;
    line-height: 1.5;
    overflow-wrap: anywhere;
}
.trace-question { margin-left: auto; background: #C62F3B; color: white; }
.trace-answer { background: #F1F3F6; }
</style>
"""


def show_chat(scores, transfers):
    """scores: счёт -> оценка, transfers: операция -> её два счёта."""
    st.html(STYLES)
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
        horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"
    )
    title = "**Помощник** :gray[страница «{}»]".format(page)
    head.markdown(title, width="content")
    head.button("Закрыть", key="chat hide", type="tertiary", on_click=_toggle)

    key = find_key()
    if not key:
        ask_for_key("chat")
        return
    _start_over_with_new_file(scores, transfers)
    messages = st.session_state["chat_messages"]
    talk = st.container(height=HEIGHT, border=False, autoscroll=True)
    with talk:
        if not messages:
            st.write(
                "Отвечаю по открытой странице. Если ответ на другой, подскажу, "
                "куда нажать."
            )
        for number, message in enumerate(messages):
            _show_message(number, message)
        if all(message["page"] != page for message in messages):
            for idea in IDEAS[page]:
                st.button(idea, key="idea {}".format(idea), on_click=_pick, args=(idea,))

    typed = st.chat_input(
        "Вопрос об этой странице", key="chat input", max_chars=MAX_QUESTION
    )
    st.caption("Черновик ИИ. Номера и числа сверены с данными.")
    question = st.session_state.pop("chat_question", None) or typed
    if not question:
        return
    with talk:
        _bubble("trace-question", escape(question))
        with st.spinner("Смотрю на страницу"):
            reply = _answer(question, page, scores, transfers, messages, key)
    messages.append({"page": page, "question": question, "reply": reply})
    st.rerun(scope="fragment")


def _answer(question, page, scores, transfers, messages, key):
    facts = page_facts()
    is_first = not messages
    reply = quick_reply(question, page, facts, scores, transfers, is_first)
    if reply is not None:
        return reply
    labels = st.session_state["chat_labels"]
    history = [
        {"вопрос": message["question"], "ответ": _plain(message["reply"])}
        for message in messages
    ]
    message = make_message(question, page, facts, labels, history, scores, transfers)
    try:
        return _ask(message, page, labels.names(), key)
    except KeyProblem as problem:
        forget_key()
        return Reply(str(problem))
    except AiError as problem:
        return Reply(str(problem))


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
    _bubble("trace-answer", real_names(reply.text, reply.names))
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


def _bubble(kind, text):
    st.html('<div class="{}">{}</div>'.format(kind, text))
