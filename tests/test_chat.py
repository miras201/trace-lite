"""Чат: что решается без ИИ, что уходит в ИИ и как проверяется ответ."""

import json
import re

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from tests.test_ai import Response, gemini
from tests.test_app import APP, click, open_demo
from trace_lite.ai_client import MODELS, AiError
from trace_lite.ai_facts import Labels
from trace_lite.chat import (
    HELLO,
    INSTRUCTION,
    NO_DATA,
    OFF_TOPIC,
    PLACES,
    RULES,
    ask,
    asks_to_explain,
    make_message,
    place_reply,
    quick_reply,
)
from trace_lite.local_answers import BY_PROGRAM
from trace_lite.page_facts import page_facts
from trace_lite.rules import RULE_NAMES

SCORES = {"ACC0200": 100, "ACC0052": 90, "ACC0001": 0}
TRANSFERS = {"T000922": ("ACC0001", "ACC0200"), "T000001": ("ACC0001", "ACC0052")}
FACTS = {"открыт счёт": "ACC0200", "операция": "T000922", "сумма": "734 100 ₸"}


def quick(question, page="Граф", facts=FACTS, is_first=True):
    return quick_reply(question, page, facts, SCORES, TRANSFERS, is_first)


@pytest.mark.parametrize(
    "question",
    [
        "Какая погода в Астане?",
        "Напиши стихи про любовь",
        "Кто выиграл чемпионат мира?",
        "Сколько будет 2+2",
        "Как приготовить плов",
        "Расскажи анекдот",
    ],
)
def test_off_topic_is_answered_without_request(question):
    assert quick(question).text == OFF_TOPIC


@pytest.mark.parametrize(
    "question",
    [
        "Почему такой риск?",
        "С кого начать проверку?",
        "Какой перевод самый крупный?",
        "Где скачать отчёт?",
        "Кто здесь самый опасный",
        "Что такое recall",
        "Можно ли верить системе?",
        "На что обратить внимание?",
        "Сколько денег прошло через банкомат",
        "Что умеет сайт",
        "Какая группа самая крупная?",
        "Неліктен тәуекел жоғары?",
        "Почему у ACC0200 риск 100?",
    ],
)
def test_question_about_file_goes_to_ai(question):
    assert quick(question) is None


def test_short_question_continues_conversation():
    assert quick("А подробнее?", is_first=False) is None
    assert quick("А подробнее?").text == OFF_TOPIC
    assert quick("Привет!").text == HELLO


def test_account_from_other_page_opens_its_graph():
    reply = quick("Почему у acc0052 такой риск?", page="Качество", facts={})
    assert (reply.screen, reply.account) == ("Граф", "ACC0052")
    # Русские буквы вместо латинских.
    assert quick("Что с АСС0052?", facts={}).account == "ACC0052"
    # У операции берём тот счёт, который рискованнее.
    assert quick("Что с T000922?", facts={}).account == "ACC0200"


@pytest.mark.parametrize(
    "question", ["Как зовут владельца счёта?", "Какой ИИН у ACC0200?", "Имя клиента?"]
)
def test_owner_is_not_in_data(question):
    assert quick(question).text == NO_DATA


def test_unknown_number_is_reported():
    assert "ACC9999" in quick("Что с ACC9999?").text
    assert quick("Что такое recall123 в качестве?") is None


def test_places_lead_to_existing_screens():
    for name in PLACES:
        for page in ("Начало", "Данные", "Риски", "Группы", "Находки", "Качество", "Граф"):
            reply = place_reply(name, page)
            assert reply.text
            assert reply.screen != page
    assert "меню вверху" in place_reply("groups", "Данные").text
    assert "Это на этой странице" in place_reply("results", "Риски").text
    assert "Скачать отчёт" in place_reply("report", "Граф").text


def test_every_rule_is_explained():
    assert set(RULES) == set(RULE_NAMES)
    assert all(name in INSTRUCTION for name in RULE_NAMES.values())


def send(monkeypatch, question, *answers):
    labels = Labels(SCORES, TRANSFERS)
    message = make_message(question, "Граф", FACTS, labels, [], SCORES, TRANSFERS)
    sent = gemini(monkeypatch, *[Response(answer=answer) for answer in answers])
    return ask(message, "Граф", labels.names(), "key"), sent


def answer(*sentences):
    return {"kind": "answer", "sentences": list(sentences), "place": "", "account": ""}


def test_real_numbers_are_hidden_in_question(monkeypatch):
    _, sent = send(monkeypatch, "Что с acc0200 и T000922?", answer("Счёт [A1]."))
    text = sent[0]["body"]["contents"][0]["parts"][0]["text"]
    assert not re.search(r"acc\d|T\d{6}", text, re.IGNORECASE)
    assert json.loads(text)["вопрос"] == "Что с [A1] и [T1]?"


def test_answer_is_checked(monkeypatch):
    reply, _ = send(
        monkeypatch,
        "Правда, что прошло 5 000 000 ₸?",
        answer("Прошло 734 100 ₸.", "Да, прошло 5 000 000 ₸.", "Счёт [A7] тоже."),
    )
    assert reply.text == "Прошло 734 100 ₸."
    assert reply.hidden == 2


def test_wrong_answer_is_asked_once_more(monkeypatch):
    lie = answer("Прошло 999 ₸.")
    reply, sent = send(monkeypatch, "Сколько?", lie, answer("Прошло 734 100 ₸."))
    assert reply.text == "Прошло 734 100 ₸."
    assert len(sent) == 2
    with pytest.raises(AiError, match="не сошёлся"):
        send(monkeypatch, "Сколько?", lie, lie)


def test_ai_can_only_choose_prepared_texts(monkeypatch):
    def choose(kind, **fields):
        data = {**answer("Что угодно"), "kind": kind, **fields}
        return send(monkeypatch, "Вопрос", data)[0]

    assert choose("off_topic").text == OFF_TOPIC
    assert choose("no_data").text == NO_DATA
    assert choose("place", place="quality").screen == "Качество"
    # Граф открытого счёта это та же страница.
    assert choose("place", place="report", account="[A1]").screen == ""


def test_every_screen_tells_what_is_on_it(monkeypatch):
    app = open_demo()
    for screen in ("Данные", "Риски", "Группы", "Находки", "Качество"):
        app.session_state["screen"] = screen
        app.run()
        assert app.session_state["page"][0] == screen
        assert len(json.dumps(collect_facts(app, monkeypatch), ensure_ascii=False)) > 300
    app.session_state["screen"] = "Группы"
    app.run()
    click(app, "Открыть")
    assert collect_facts(app, monkeypatch)["группа"] == 1
    click(app, "Граф")
    account = app.session_state["account"]
    assert collect_facts(app, monkeypatch)["открыт счёт"] == account


def collect_facts(app, monkeypatch):
    """Факты открытой страницы. Подмена убирается сразу, приложение её не видит."""
    with monkeypatch.context() as patch:
        patch.setattr(st, "session_state", app.session_state)
        return page_facts()


def ask_in_chat(app, text):
    app.chat_input[0].set_value(text).run()
    return app.session_state["chat_messages"][-1]["reply"]


def test_chat_on_page(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "key")
    sent = gemini(
        monkeypatch,
        Response(answer=answer("Всего 1000 операций.")),
        Response(answer={**answer(), "kind": "place", "place": "groups"}),
        *[Response(429)] * len(MODELS),
    )
    app = open_demo()
    click(app, "Спросить")
    assert ask_in_chat(app, "Кто президент Франции?").text == OFF_TOPIC
    assert sent == []
    assert ask_in_chat(app, "Сколько операций в файле?").text == "Всего 1000 операций."
    assert ask_in_chat(app, "Какие схемы связаны?").screen == "Группы"
    click(app, "Открыть «Группы»")
    assert app.session_state["screen"] == "Группы"
    # Gemini отказал, но ответ всё равно есть: его нашла программа.
    reply = ask_in_chat(app, "В какой группе деньги вернулись по кругу?")
    assert "лимит" in reply.note
    assert "Группа 4" in reply.text
    assert not app.exception


def test_ready_questions_do_not_need_ai(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "key")
    sent = gemini(monkeypatch)
    app = open_demo()
    click(app, "Спросить")
    for screen in ("Данные", "Риски", "Группы", "Находки", "Качество"):
        app.session_state["screen"] = screen
        app.run()
        ideas = [button for button in app.button if button.key.startswith("idea ")]
        assert 2 <= len(ideas) <= 3
        question = ideas[0].label
        ideas[0].click().run()
        message = app.session_state["chat_messages"][-1]
        assert message["question"] == question
        assert message["reply"].note == BY_PROGRAM
    assert sent == []
    assert not app.exception


def test_chat_answers_without_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app = open_demo()
    click(app, "Спросить")
    for question, words in (
        ("Сколько операций прошло через банкомат?", "atm, операций 65"),
        ("Сколько операций в Алматы?", "операций 177"),
        ("Как часто система ошибается?", "Нажмите «Качество»"),
        ("Где скачать отчёт?", "Скачать отчёт в PDF"),
        ("Какая погода завтра?", OFF_TOPIC),
        ("Есть ли здесь биткоины?", "Не нашёл"),
    ):
        assert words in ask_in_chat(app, question).text.replace("\u00a0", " ")
    assert not app.exception


def test_chat_before_file_and_without_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    click(app, "Спросить")
    assert app.text_input[0].label == "Ключ Gemini"
    assert not app.exception


@pytest.mark.parametrize(
    "question, is_request",
    [
        ("Объясни этот счёт", True),
        ("объясни мне счет?", True),
        ("Объясните этот счёт.", True),
        ("Объясни, что такое транзит", False),
        ("Этот счёт опасный?", False),
    ],
)
def test_request_to_explain_account(question, is_request):
    assert asks_to_explain(question) == is_request
