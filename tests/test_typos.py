"""Чат понимает вопросы с опечатками и не принимает посторонние за свои."""

import pytest

from tests.test_app import click, open_demo
from tests.test_chat import SIMPLE_QUESTIONS, ask_in_chat
from trace_lite.chat import OFF_TOPIC
from trace_lite.typos import fix_typos


@pytest.mark.parametrize(
    "question, fixed",
    [
        ("что скадешь насчет результатов", "что скажешь насчет результатов"),
        ("топ 10 самых крпных перевдов", "топ 10 самых крупных переводов"),
        ("сколко груп", "сколько групп"),
        ("с чиго начать", "с чего начать"),
        ("какая обшая сума", "какая общая сумма"),
        ("куда ушли дeньги", "куда ушли деньги"),
        ("что произошло в третей группе", "что произошло в 3 группе"),
        ("почему у 5-й карточки такой риск", "почему у 5 карточки такой риск"),
        # Другие слова похожи, но это не опечатки.
        ("какой диск купить", "какой диск купить"),
        ("Какая погода в Астане?", "какая погода в астане?"),
        ("Кто такой ACC0055?", "кто такой acc0055?"),
        ("Неліктен тәуекел жоғары?", "Неліктен тәуекел жоғары?"),
    ],
)
def test_words_are_fixed(question, fixed):
    assert fix_typos(question) == fixed


def test_correct_questions_stay_the_same():
    for questions in SIMPLE_QUESTIONS.values():
        for question in questions:
            assert fix_typos(question) == question.lower().replace("ё", "е")


ANSWERS = [
    ("Качество", "что скадешь насчет результатов", "нашла 56 из 59"),
    ("Данные", "какие выводы", "С высоким риском 102"),
    ("Группы", "что скажешь про группы", "Связанных групп 12"),
    ("Группы", "что произошло в третей группе", "Группа 3. 15.11"),
    ("Группы", "где деньги во второй группе", "Группа 2. Где деньги"),
    ("Риски", "почему у пятой карточки такой риск", "T000438, риск 100"),
    ("Риски", "пятая операция", "T000438, риск 100"),
    ("Отчёты", "где скачать екзель", "Рабочий список"),
]


@pytest.mark.parametrize("screen, question, words", ANSWERS)
def test_answer_in_spite_of_typo(monkeypatch, screen, question, words):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app = open_demo()
    app.session_state["screen"] = screen
    app.run()
    click(app, "Спросить")
    text = ask_in_chat(app, question).text
    assert words in text.replace("\u00a0", " ")
    if "группе" in question:
        assert text.count("Группа") == 1
    assert ask_in_chat(app, "какой курс доллара сегодня").text == OFF_TOPIC
    assert not app.exception


def test_other_group_is_not_answered_inside_group(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app = open_demo()
    app.session_state["screen"] = "Группы"
    app.session_state["group"] = 3
    app.run()
    click(app, "Спросить")
    assert "открыта группа 4" in ask_in_chat(app, "что произошло в третьей группе").text
    assert "23.11 ночью" in ask_in_chat(app, "что тут произошло").text
