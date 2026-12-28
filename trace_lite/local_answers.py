"""Ответы чата без ИИ: сразу и без ключа.

Готовые вопросы программа разбирает сама. На остальные она отвечает, когда нет
ключа или Gemini молчит: находит в фактах страницы строки с теми же словами.
"""

import re

from trace_lite.chat import (
    GRAPH,
    MAX_SENTENCES,
    PLACES,
    RULES,
    Reply,
    find_names,
    place_reply,
)
from trace_lite.known_questions import about_card, known_answer
from trace_lite.rules import RULE_NAMES
from trace_lite.text import first_up, format_number, plural

BY_PROGRAM = "Ответ программы, без ИИ."
EXPLAIN = "Объясни этот счёт"
NOT_CLEAR = (
    "Без ИИ я понимаю только простые вопросы, этот не понял. Спросите короче или выберите "
    "готовый вопрос."
)
# Спрашивают не о данных, а куда нажать.
WHERE = re.compile(
    r"\bгде\b|"
    r"как\s+(?:скач|отмет|постав|запис|загруз|открыт|сохран|увелич|посмотр|найти|сделать)|"
    r"куда\s+(?:нажать|зайти|перейти)|скачать|открыть|загрузить|получить|excel",
    re.IGNORECASE,
)

STEM = 5
STOP_WORDS = set(
    "как какой какая какое какие каких что это эта этот эти кто где или при про для над "
    "под все всё всего был была было были есть нет мне меня можно нужно надо тут там "
    "здесь его она они ещё еще уже чем чего почему зачем когда сколько скажи покажи "
    "расскажи такой такое такая такие через между очень этой этом этого самый самая "
    "самое самые самую вообще файл файле файла скачать".split()
)
# Слова вопроса -> слова, которыми то же самое названо в фактах.
SAME = {
    "банко": "atm", "карто": "card", "карта": "card", "карте": "card", "мобил": "mobile",
    "телеф": "mobile", "интер": "web", "транз": "опера", "перев": "опера",
    "деньг": "сумма", "денег": "сумма", "ошиба": "зря", "ошибк": "зря",
    "мошен": "схемы", "начат": "место", "главн": "место", "опасн": "риск",
    "больш": "крупн", "напра": "отпра", "зараб": "получ", "ночны": "ночь",
    "ночью": "ночь", "ночна": "ночь", "ночно": "ночь", "конце": "последн",
    "счето": "счет", "счета": "счет", "счете": "счет", "счету": "счет",
    "людей": "счет", "клиен": "счет",
}


def ready_questions(page, facts):
    """Готовые вопросы страницы: вопрос -> ответ, посчитанный программой."""
    answers = READY.get(page)
    return answers(facts) if answers else {}


def _start(facts):
    return {
        "Что умеет система?": "Система {}.".format("; ".join(facts["что умеет система"])),
        "Какой файл нужен?": "CSV с колонками: {}.".format(
            ", ".join(facts["нужные колонки в CSV"])
        ),
    }


def _data(facts):
    largest = facts["самые крупные переводы"][0]
    channel = facts["по каналам"][0]
    return {
        "Какой перевод самый крупный?": (
            "{операция}: {сумма}. {от} отправил на {кому}, {время}."
        ).format(**largest),
        "Через какой канал переводят чаще?": (
            "Чаще всего {канал}: операций {операций}, на сумму {сумма}."
        ).format(**channel),
    }


def _risks(facts):
    cards = facts["карточки на экране, сверху самые рискованные"]
    if not cards:
        return {}
    card = cards[0]
    name = card.get("операция") or card["счёт"]
    amount = card.get("сумма") or card["получил"]
    return {
        "С кого начать проверку?": (
            "С верхней карточки: {}, риск {} из 100, сумма {}. Карточки уже стоят "
            "от самых рискованных. Почему такой риск: {}."
        ).format(name, card["риск"], amount, card["причины"][0]),
        "Почему у первой карточки такой риск?": "{}, риск {} из 100: {}.".format(
            name, card["риск"], "; ".join(card["причины"])
        ),
    }


def _groups(facts):
    if "с кого начать" in facts:
        first = facts["с кого начать"]
        return {
            "Что произошло в этой группе?": " ".join(facts["что произошло"]),
            "С кого начать в этой группе?": "Со счёта {}: {}.".format(
                first["счёт"], first["почему"]
            ),
            "Где деньги сейчас?": first_up(facts["где деньги сейчас"]),
        }
    groups = facts["группы, сверху самые крупные"]
    if not groups:
        return {}
    group = groups[0]
    return {
        "Какая группа самая крупная?": (
            "Группа 1: вошло {}, счетов {}, операций {}."
        ).format(group["вошло денег"], group["счетов"], group["операций"]),
        "Что произошло в первой группе?": " ".join(group["что произошло"]),
        "Где деньги сейчас?": (
            "Во все группы вошло {}. На счетах участников осталось не меньше {}. "
            "Самая крупная группа 1: {}"
        ).format(
            facts["вошло денег во все группы"],
            facts["во всех группах осталось на счетах участников не меньше"],
            group["где деньги сейчас"],
        ),
    }


def _findings(facts):
    counts = facts["сколько раз сработало правило"]
    name = max(counts, key=counts.get)
    times = counts[name]
    return {
        "Какое правило сработало чаще всего?": "«{}», {} {}.".format(
            name, times, plural(times, "раз", "раза", "раз")
        ),
        "Что такое транзитный счёт?": "{}: {}.".format(
            RULE_NAMES["transit"], RULES["transit"]
        ),
    }


def _quality(facts):
    if "операций из схем" not in facts:
        return {}
    answers = {
        "Как часто система ошибается?": (
            "На этой проверке система нашла {} из {} операций из схем, пропустила {} и "
            "зря отметила {}. Спокойные операции не тронула: {}."
        ).format(
            facts["из них система нашла"],
            facts["операций из схем"],
            facts["пропустила"],
            facts["отметила зря"],
            format_number(facts["верно не тронула"]),
        )
    }
    reasons = facts["почему отметила зря"]
    if reasons:
        answers["Почему система отмечает зря?"] = " ".join(
            "{}: {}".format(kind, text) for kind, text in reasons.items()
        )
    return answers


def _reports(facts):
    progress = facts["счета с высоким риском"]
    return {
        "Какой файл кому нужен?": " ".join(
            "{}. {}".format(file["файл"], file["для чего"])
            for file in facts["какие файлы можно скачать"]
        ),
        "Сколько счетов уже разобрано?": (
            "С высоким риском {}. Итог есть у {}, отмечены без итога {}, ещё не "
            "смотрели {}."
        ).format(
            progress["всего"],
            progress["с итогом"],
            progress["отмечены, итога нет"],
            progress["ещё не смотрели"],
        ),
    }


def _graph(facts):
    answers = {
        EXPLAIN: "{}, риск {} из 100: {}.".format(
            facts["открыт счёт"], facts["оценка риска из 100"], "; ".join(facts["признаки"])
        )
    }
    if facts["схемы"]:
        answers["Что проверить сначала?"] = " ".join(
            "{}. {}".format(number, text.rstrip("."))
            + ("." if text[-1] not in "?!" else "")
            for number, text in enumerate(facts["схемы"][0]["что проверить"], start=1)
        )
        answers["Где деньги сейчас?"] = first_up(facts["где деньги выбранной схемы сейчас"])
    return answers


READY = {
    "Начало": _start,
    "Данные": _data,
    "Риски": _risks,
    "Группы": _groups,
    "Находки": _findings,
    "Качество": _quality,
    "Отчёты": _reports,
    GRAPH: _graph,
}


def local_reply(question, page, facts, scores, transfers, before=""):
    """Лучшее, что можно ответить без ИИ.

    Сначала частые вопросы, потом место на сайте, потом строки страницы с теми же
    словами. Если совпало мало, честно говорим, что не поняли.
    scores: счёт -> оценка, transfers: операция -> её два счёта.
    before: прошлый вопрос. «А в 5?» после «Сколько денег в группе 3?» это та же
    просьба с другим числом.
    """
    named = find_names(question, scores, transfers)[1]
    reply = _about_name(named[0], page, facts, scores, transfers) if named else None
    if reply is None:
        text = known_answer(question, page, facts, ready_questions(page, facts))
        reply = Reply(text) if text else _find_answer(question, page, facts)
    number = re.search(r"\b\d+\b", question)
    if reply.unclear and number and re.search(r"\b\d+\b", before):
        again = re.sub(r"\b\d+\b", number.group(), before, count=1)
        return local_reply(again, page, facts, scores, transfers)
    reply.note = BY_PROGRAM
    return reply


def _about_name(name, page, facts, scores, transfers):
    """Спросили о счёте или операции, номер которых есть на странице."""
    if page == GRAPH and name == facts["открыт счёт"]:
        return None
    if page == "Риски":
        for card in facts["карточки на экране, сверху самые рискованные"]:
            if name in (card.get("операция"), card.get("счёт")):
                return Reply(about_card(card))
    account = name if name in scores else max(transfers[name], key=scores.get)
    if page == GRAPH and account == facts["открыт счёт"]:
        return None
    reply = place_reply("graph", page, account)
    reply.text = "{}: риск {} из 100. {}".format(account, scores[account], reply.text)
    return reply


def _find_answer(question, page, facts):
    words = _stems(question)
    place, place_score = _best_place(words, page)
    if place_score and WHERE.search(question):
        return place_reply(place, page)
    ranked = []
    for title, text in _lines(facts):
        score = _score(words, "{} {}".format(title, text))
        # Из равных лучше строка без лишних слов: «Операций: 1000», а не «Операций ночью».
        ranked.append(((score, -len(_stems(title) - words)), title, text))
    best = max((line[0] for line in ranked), default=(0, 0))
    if best[0] > len(words) / 2:
        found = [line[1:] for line in ranked if line[0] == best]
        return Reply(_join(found[:MAX_SENTENCES]))
    if place_score > best[0]:
        return place_reply(place, page)
    return Reply(NOT_CLEAR, unclear=True)


def _join(lines):
    """Строки с одним названием пишем вместе, чтобы его не повторять."""
    together = {}
    for title, text in lines:
        together.setdefault(title, []).append(text.rstrip("."))
    return " ".join(
        "{}: {}.".format(title, "; ".join(texts)) for title, texts in together.items()
    )


def _best_place(words, page):
    """Место на другом экране или кнопка, о которой спрашивают."""
    scores = {
        name: _score(words, "{} {}".format(place.screen, place.about))
        for name, place in PLACES.items()
        if place.screen != page or place.step
    }
    name = max(scores, key=scores.get)
    return name, scores[name]


def _stems(text):
    stems = set()
    for word in re.findall(r"[\w+]+", text.lower().replace("ё", "е")):
        if len(word) > 2 and word not in STOP_WORDS:
            stem = word[:STEM]
            stems.add(SAME.get(stem, stem))
    return stems


def _score(words, line):
    return len(words & _stems(line))


def _lines(value, title=""):
    """Факты отдельными строками: (название, текст)."""
    if isinstance(value, dict):
        lines = []
        for key, item in value.items():
            name = "{}, {}".format(title, key) if title else key[:1].upper() + key[1:]
            lines += _lines(item, name)
        return lines
    if not isinstance(value, list):
        return [(title, format_number(value) if isinstance(value, int) else str(value))]
    lines = []
    for item in value:
        if not isinstance(item, dict):
            lines.append((title, str(item)))
        elif any(isinstance(part, (dict, list)) for part in item.values()):
            # «Группа 4, что произошло»: первое поле называет саму запись.
            (key, name), *rest = item.items()
            if key != "название":
                name = "{} {}".format(key.capitalize(), name)
            lines += _lines(dict(rest), name)
        else:
            parts = ("{} {}".format(key, part) for key, part in item.items())
            lines.append((title, ", ".join(parts)))
    return lines
