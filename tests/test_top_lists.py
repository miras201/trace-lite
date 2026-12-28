"""Списки в чате и продолжение разговора: «топ 10», «какой топ 2», «а третий?», «ещё»."""

import pytest

from tests.test_app import click, open_demo
from tests.test_chat import ask_in_chat
from trace_lite.local_answers import BY_PROGRAM
from trace_lite.top_lists import only_about


@pytest.fixture(params=[None, "key"], ids=["без ключа", "с ключом"])
def chat(request, monkeypatch):
    """Списки составляет программа, поэтому ответ не зависит от ключа."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    if request.param:
        monkeypatch.setenv("GEMINI_API_KEY", request.param)
    app = open_demo()
    click(app, "Спросить")

    def ask(question):
        reply = ask_in_chat(app, question)
        assert not app.exception
        assert reply.note == BY_PROGRAM
        return reply.text.replace("\u00a0", " ").split("\n")

    ask.app = app
    return ask


def open_screen(chat, screen, group=None):
    chat.app.session_state["screen"] = screen
    chat.app.session_state["group"] = group
    chat.app.run()


def test_top_ten_and_conversation(chat):
    lines = chat("топ 10 самых крупных переводов")
    assert lines[0] == "Самые крупные переводы:"
    assert len(lines) == 11
    assert lines[1].startswith("1. T000277: 4 200 000 ₸, ACC0204 → ACC0109")
    assert chat("какой топ 2") == lines[:3]
    assert chat("а третий?") == [lines[3] + ", 25.11.2026 13:14"]
    assert chat("ещё 2") == lines[4:6]
    assert chat("а по получателям?")[:2] == ["Больше всех получили:", "1. ACC0109: 4 582 050 ₸"]
    assert "Могу назвать первые 10" in chat("остальные")[-1]


def test_order_is_real(chat, demo_scores):
    table = demo_scores[0].sort_values("amount", ascending=False, kind="stable").head(10)
    lines = chat("топ-10 переводов")[1:]
    assert ["{:,.0f} ₸".format(value).replace(",", " ") for value in table["amount"]] == [
        line.split(": ")[1].split(",")[0] for line in lines
    ]


def test_second_after_the_largest(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app = open_demo()
    click(app, "Спросить")
    assert "T000277" in ask_in_chat(app, "Какой перевод самый крупный?").text
    assert ask_in_chat(app, "а второй?").text.startswith("2. T000357")


def test_lists_of_other_screens(chat):
    open_screen(chat, "Риски")
    assert chat("топ 3 самых опасных")[1].startswith("1. T000922: риск 100")
    open_screen(chat, "Группы")
    assert chat("топ 2 групп")[2].startswith("2. Группа 2: вошло 763 000 ₸")
    open_screen(chat, "Группы", group=3)
    assert chat("топ 3 крупных перевода")[1].startswith("1. T000755: 214 000 ₸")
    open_screen(chat, "Находки")
    assert len(chat("топ 3 правил")) == 4
    assert "Данные" in chat("топ 5 крупных переводов")[0]


def test_extra_condition_is_not_ignored(monkeypatch):
    """«В Алматы» программа считать не умеет и не выдаёт общий список за ответ."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app = open_demo()
    click(app, "Спросить")
    assert "Отдельно по городу" in ask_in_chat(app, "топ 5 переводов в Алматы").text
    assert only_about("топ 5 самых крупных переводов")
    assert not only_about("топ 5 фильмов")


def test_same_question_with_other_number(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app = open_demo()
    app.session_state["screen"] = "Группы"
    app.run()
    click(app, "Спросить")
    assert ask_in_chat(app, "Сколько денег в группе 3?").text.startswith("Группа 3")
    assert ask_in_chat(app, "а в 5?").text.startswith("Группа 5")
