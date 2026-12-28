"""ИИ-ассистент: что отправляем, как проверяем ответ и что бывает при ошибках.

Настоящих запросов нет: вместо Gemini отвечает подставная функция.
"""

import json
import re
import threading
import time

import pytest
import requests

from tests.conftest import DEMO_FILE
from tests.test_app import click, open_demo
from trace_lite import ai_client
from trace_lite.ai_client import AiError, KeyProblem, check_answer, explain
from trace_lite.local_answers import BY_PROGRAM
from trace_lite.ai_facts import Facts, Labels, collect_facts
from trace_lite.groups import find_groups
from trace_lite.loader import load_transactions
from trace_lite.search import find_all

GOOD = {
    "summary": "Через счёт [A1] за 23 мин прошли деньги: пришло 763 000 ₸, ушло 734 100 ₸.",
    "evidence": ["[T1]: [A2] отправил на [A1] 763 000 ₸.", "[T2]: дальше ушло 96%."],
    "innocent": "Возможно, это перевод между своими счетами.",
    "checks": ["Спросить владельца [A2], сам ли он сделал перевод."],
}


class Response:
    def __init__(self, code=200, answer=None, message=""):
        self.status_code = code
        text = "```json\n{}\n```".format(json.dumps(answer, ensure_ascii=False))
        self.body = {"candidates": [{"content": {"parts": [{"text": text}]}}]}
        if code != 200:
            self.body = {"error": {"message": message}}

    def json(self):
        return self.body


@pytest.fixture
def facts(demo_scores):
    transactions = load_transactions(DEMO_FILE.read_bytes()).transactions
    findings = find_all(transactions)
    scored, accounts = demo_scores
    groups = find_groups(scored, findings)
    accounts = accounts.set_index("account")

    def collect(account):
        return collect_facts(
            account, transactions, findings, scored, accounts, groups
        )

    return collect


def gemini(monkeypatch, *responses):
    """Отвечает по очереди и запоминает запросы."""
    queue, sent = list(responses), []

    def post(url, headers, json, timeout):
        sent.append({"url": url, "headers": headers, "body": json})
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(requests, "post", post)
    return sent


def test_real_numbers_never_leave_computer(facts, demo_scores):
    for account in demo_scores[1]["account"]:
        text = facts(account).text
        assert not re.search(r"ACC\d|T\d{6}", text)
        assert json.loads(text)["счёт"] == "[A1]"


def test_labels_survive_strange_account_names():
    labels = Labels(["A1", "A12", "счёт 7", "12"], ["T1"])
    hidden = labels.hide("A12 → A1 → счёт 7: T1, 12 000 ₸")
    names = labels.names()
    assert re.sub(r"\[\w+\]", lambda found: names[found.group()], hidden) == (
        "A12 → A1 → счёт 7: T1, 12 000 ₸"
    )


def test_good_answer_is_kept_whole(facts):
    answer = check_answer(GOOD, facts("ACC0200"), "модель")
    assert answer.hidden == 0
    assert answer.evidence == GOOD["evidence"]


@pytest.mark.parametrize(
    "lie",
    [
        "Операция [T99] тоже подозрительна.",
        "Счёт [A77] связан с ней.",
        "Всего прошло 1 497 100 ₸.",
        "Это случилось за 45 мин.",
        "Владелец счёта виновен.",
        "Счёт нужно заблокировать.",
    ],
)
def test_invented_sentence_is_hidden(facts, lie):
    data = dict(GOOD, summary="{} {}".format(GOOD["summary"], lie))
    answer = check_answer(data, facts("ACC0200"), "модель")
    assert answer.hidden == 1
    assert answer.summary == [GOOD["summary"]]


def test_labels_are_understood_without_brackets_and_in_russian_letters():
    facts = Facts('"[A1]" "[T1]" 500 ₸', {"[A1]": "X", "[T1]": "Y"}, True)
    data = {"summary": "Счёт А1 отправил 500 ₸.", "evidence": ["Операция Т1."]}
    assert check_answer(data, facts, "модель").hidden == 0
    data["evidence"] = ["Операция Т2."]
    assert check_answer(data, facts, "модель") is None


def test_only_facts_and_key_header_are_sent(monkeypatch, facts):
    sent = gemini(monkeypatch, Response(answer=GOOD))
    asked = facts("ACC0200")
    assert explain(asked, "secret").summary == [GOOD["summary"]]
    assert "secret" not in sent[0]["url"]
    assert sent[0]["headers"] == {"x-goog-api-key": "secret"}
    assert sent[0]["body"]["contents"][0]["parts"] == [{"text": asked.text}]


def test_spare_model_answers_when_first_is_busy(monkeypatch, facts):
    busy = Response(503)
    gemini(monkeypatch, busy, busy, Response(answer=GOOD))
    assert explain(facts("ACC0200"), "key").model == ai_client.MODELS[-1]


def test_spare_model_is_asked_when_first_is_silent(monkeypatch, facts):
    monkeypatch.setattr(ai_client, "HEAD_START", 0.05)
    silence = threading.Event()

    def post(url, **_):
        if ai_client.MODELS[0] in url:
            silence.wait(10)
            raise requests.Timeout
        return Response(answer=GOOD)

    monkeypatch.setattr(requests, "post", post)
    started = time.monotonic()
    try:
        assert explain(facts("ACC0200"), "key").model == ai_client.MODELS[-1]
        assert time.monotonic() - started < 2
    finally:
        silence.set()


def test_silence_ends_with_message(monkeypatch, facts):
    monkeypatch.setattr(ai_client, "HEAD_START", 0.05)
    monkeypatch.setattr(ai_client, "DEADLINE", 0.2)
    silence = threading.Event()

    def post(url, **_):
        silence.wait(10)
        raise requests.Timeout

    monkeypatch.setattr(requests, "post", post)
    try:
        with pytest.raises(AiError, match="долго"):
            explain(facts("ACC0200"), "key")
    finally:
        silence.set()


def test_settings_are_dropped_if_model_does_not_know_them(monkeypatch, facts):
    sent = gemini(monkeypatch, Response(400, message="Unknown name"), Response(answer=GOOD))
    explain(facts("ACC0200"), "key")
    assert "generationConfig" in sent[0]["body"]
    assert "generationConfig" not in sent[1]["body"]


def test_lying_answer_is_asked_again_and_then_refused(monkeypatch, facts):
    lie = dict(GOOD, summary="Прошло 999 ₸.")
    gemini(monkeypatch, Response(answer=lie), Response(answer=GOOD))
    assert explain(facts("ACC0200"), "key").hidden == 0
    gemini(monkeypatch, Response(answer=lie), Response(answer={}))
    with pytest.raises(AiError, match="дважды"):
        explain(facts("ACC0200"), "key")


@pytest.mark.parametrize(
    "response, error, words",
    [
        (Response(401), KeyProblem, "ключ"),
        (Response(400, message="API key not valid"), KeyProblem, "ключ"),
        (Response(400, message="User location is not supported"), AiError, "стране"),
        (requests.ConnectionError("key=my-own-key"), AiError, "интернет"),
        (requests.Timeout(), AiError, "долго"),
    ],
)
def test_errors_are_explained(monkeypatch, facts, response, error, words):
    gemini(monkeypatch, *[response] * len(ai_client.MODELS))
    with pytest.raises(error, match=words) as caught:
        explain(facts("ACC0200"), "my-own-key")
    assert "my-own-key" not in str(caught.value)


def test_limit_is_reported_after_both_models(monkeypatch, facts):
    gemini(monkeypatch, *[Response(429)] * len(ai_client.MODELS))
    with pytest.raises(AiError, match="лимит"):
        explain(facts("ACC0200"), "key")


def open_explanation():
    app = open_demo()
    app.session_state["screen"] = "Риски"
    app.run()
    click(app, "Граф")
    click(app, "Спросить")
    click(app, "Объясни этот счёт")
    return app


def last_reply(app):
    return app.session_state["chat_messages"][-1]["reply"]


def test_application_works_without_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app = open_explanation()
    assert "риск 100 из 100" in last_reply(app).text
    assert last_reply(app).note == BY_PROGRAM
    assert not app.text_input
    assert not any("ключ" in text.value.lower() for text in [*app.markdown, *app.caption])
    assert not app.exception


def test_program_explains_account_when_ai_is_busy(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "key")
    gemini(monkeypatch, *[Response(503)] * len(ai_client.MODELS))
    app = open_explanation()
    assert "риск 100 из 100" in last_reply(app).text
    assert "Пока ответила программа" in last_reply(app).note
    assert not app.exception


def test_every_account_gets_its_own_questions(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app = open_explanation()
    labels = [button.label for button in app.button]
    assert "Объясни этот счёт" not in labels
    app.selectbox[0].select_index(3).run()
    assert "Объясни этот счёт" in [button.label for button in app.button]


def test_answer_shows_real_numbers(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "key")
    gemini(monkeypatch, Response(answer=GOOD))
    app = open_explanation()
    pages = " ".join(item.proto.body for item in app.get("html"))
    assert "<b>T000922</b>" in pages
    assert "[A1]" not in pages
    assert "Возможно и честное объяснение" in pages
    assert any("Черновик ИИ" in item.value for item in app.caption)
    assert not app.exception
