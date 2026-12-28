"""Списки в чате: «топ 10 крупных переводов», «какой топ 2», «а третий?», «ещё 5».

Список составляет программа по фактам страницы, поэтому он точный и с ИИ, и без него.
Что уже показали, записано в ответе (Reply.shown): так чат понимает продолжение.
"""

import re

from trace_lite.chat import GRAPH, Reply, place_reply
from trace_lite.page_facts import MAX_ROWS

USUAL_COUNT = 5
EVERYTHING = 10**6
NUMBERS = {
    "два": 2, "две": 2, "двух": 2, "три": 3, "трех": 3, "тройк": 3, "четыре": 4,
    "пять": 5, "пяти": 5, "пятерк": 5, "шесть": 6, "семь": 7, "восемь": 8, "девять": 9,
    "десять": 10, "десяти": 10, "десятк": 10,
}
ORDINALS = {
    "перв": 1, "втор": 2, "трет": 3, "четверт": 4, "пят": 5, "шест": 6, "седьм": 7,
    "восьм": 8, "девят": 9, "десят": 10,
}
ORDINAL = re.compile(r"\b({})(?:ый|ой|ий|ая|ья|ое|ье|ого|его|ую|ом|ем)\b".format("|".join(ORDINALS)))
ONE_PLACE = re.compile(r"\b(\d+)\s+(?:мест|номер)|(?:номер|место|месте)\s+(\d+)")
MORE = re.compile(r"\b(?:еще|дальше|далее|следующ\w*|остальн\w*|продолж\w*)\b")
BIGGEST = r"(?:сам\w+|крупн\w+|больш\w+|наибол\w+|рискован\w+|опасн\w+|подозрит\w+|перв\w+)"
SEVERAL = re.compile(r"\bсамы[ех]\s+" + BIGGEST + r"|\bкрупнейши[ех]\b|\bбольше всех\b")
ONE = re.compile(r"\bсам(?:ый|ая|ое|ую|ого|ой)\b")

# О чём список -> по каким словам это узнать. Порядок важен: «топ городов по сумме» о городах.
SUBJECTS = {
    "город": r"город\w*",
    "канал": r"канал\w*",
    "группа": r"групп\w*",
    "правило": r"правил\w*|схем\w*|признак\w*",
    "отправитель": r"отправ\w*",
    "получатель": r"получ\w*",
    "риск": r"риск\w*|опасн\w*|подозрит\w*|карточ\w*",
    "счет": r"счет\w*",
    "перевод": r"перевод\w*|перевел\w*|опер\w*|транз\w*|плат[ие]\w*",
}
# Слова, которые ничего не уточняют. Любое другое слово это условие вроде «в Алматы»:
# такого списка в фактах нет, и общий список был бы неверным ответом.
FILLER = re.compile(
    r"топ|\d+|а|и|ну|в|во|по|из|за|на|с|у|их|мне|нас|нам|это|тут|здесь|есть|был\w*|кто|что|"
    r"как\w+|покаж\w*|показ\w*|назов\w*|назв\w*|вывед\w*|дай|скаж\w*|перечисл\w*|спис\w*|"
    r"можешь|пожалуйста|сам\w+|наибол\w+|крупн\w*|больш\w*|денег|деньг\w*|деньж\w*|сумм\w*|"
    r"велич\w*|размер\w*|всех|все|всего|весь|файл\w*|страниц\w*|мест\w*|номер\w*|счету|"
    r"тогда|теперь|только|чаще|част\w*|количеств\w*|числ\w*|" + "|".join(
        [*SUBJECTS.values(), *NUMBERS, *("{}\\w*".format(stem) for stem in ORDINALS), MORE.pattern, "тройк\\w*",
         "пятерк\\w*", "десятк\\w*"]
    )
)


def top_reply(question, page, facts, shown=()):
    """Список, одно место из него или None, если спросили не об этом.

    shown: что было в прошлом ответе, (о чём, до какого места, сколько мест).
    """
    words = _words(question)
    wanted = _wanted(words, shown)
    if wanted is None or not only_about(words):
        return None
    lists = _lists(page, facts)
    if page == "Риски" and re.search(r"\bсчет(?:а|ов)\b", words) and _is_transfers(facts):
        return place_reply("risk_accounts", page)
    subject = _subject(words, lists, shown)
    if subject is None:
        return _other_page(words, page)
    first, last = wanted
    title, lines, total = lists[subject]
    is_one = first == last
    shown_lines = [
        "{}. {}".format(place, line + more if is_one else line)
        for place, (line, more) in enumerate(lines[first - 1 : last], start=first)
    ]
    text = "\n".join(shown_lines)
    if first == 1 and shown_lines:
        text = "{}:\n{}".format(title, text)
    if last > len(lines):
        text = (text + "\n" + _no_more(len(lines), total)).strip()
    last = max(1, min(last, len(lines)))
    return Reply(text, shown=(subject, last, max(1, last - first + 1)))


def first_place(question, page, facts):
    """«Самый крупный перевод» это первое место списка: дальше могут спросить «а второй?»."""
    words = _words(question)
    if not ONE.search(words) or not only_about(words):
        return ()
    subject = _subject(words, _lists(page, facts), ())
    return (subject, 1, 1) if subject else ()


def _other_page(words, page):
    """Список есть, но на другой странице: подсказываем, куда нажать."""
    for name, place, screen in (
        ("риск", "risks", "Риски"),
        ("группа", "groups", "Группы"),
        ("правило", "findings", "Находки"),
        ("перевод", "data", "Данные"),
        ("город", "data", "Данные"),
    ):
        if page != screen and re.search(r"\b(?:" + SUBJECTS[name] + ")", words):
            return place_reply(place, page)
    return None


def only_about(words):
    """Нет ли в вопросе уточнений, которых программа не учтёт."""
    return all(FILLER.fullmatch(word) for word in words.split())


def _words(question):
    text = question.lower().replace("ё", "е")
    text = re.sub(r"\btop\b|\bтоп(?=\d)", "топ ", text)
    return " ".join(re.findall(r"\w+", text))


def _wanted(words, shown):
    """С какого по какое место показать: (первое, последнее)."""
    if re.search(r"\bгрупп\w* \d|\d+ групп|карточк\w* \d|\d+ карточк", words) and not (
        "топ" in words.split() or re.search(BIGGEST, words)
    ):
        # «Группа 3» это номер одной группы, а не список из трёх.
        return None
    ordinal, place = ORDINAL.search(words), ONE_PLACE.search(words)
    if place and int(place.group(1) or place.group(2)):
        number = int(place.group(1) or place.group(2))
        return number, number
    if ordinal and (shown or re.search(r"крупн|больш|велич|сумм|мест|перевод", words)):
        number = ORDINALS[ordinal.group(1)]
        return number, number
    count = _count(words)
    if shown and MORE.search(words):
        if "остальн" in words:
            return shown[1] + 1, EVERYTHING
        return shown[1] + 1, shown[1] + (count or shown[2])
    if "топ" in words.split() or SEVERAL.search(words):
        return 1, count or USUAL_COUNT
    if count and re.search(BIGGEST, words):
        return 1, count
    if shown and (count or re.match(r"[аи] ", words)):
        # «А 3?» и «А по получателям?» после списка.
        return 1, count or shown[2]
    return None


def _count(words):
    number = re.search(r"\b\d+\b", words)
    if number:
        return min(int(number.group()), EVERYTHING) or None
    for word in words.split():
        for stem, value in NUMBERS.items():
            if word == stem or (stem.endswith("к") and word.startswith(stem)):
                return value
    return None


def _subject(words, lists, shown):
    """О чём список. Если не сказано, то о том же, что и прошлый."""
    named = [name for name, pattern in SUBJECTS.items() if re.search(r"\b(?:" + pattern + ")", words)]
    if named == ["счет"] and "получатель" in lists:
        return "получатель"
    if "риск" in lists and not re.search(r"крупн|больш|сумм", words):
        # На «Рисках» и операции, и счета стоят по риску.
        named = ["риск" if name in ("перевод", "счет") else name for name in named]
    if len(named) > 1:
        named = [name for name in named if name != "счет"]
    if named:
        return named[0] if named[0] in lists else None
    if shown and shown[0] in lists:
        return shown[0]
    return next(iter(lists), None)


def _no_more(count, total):
    if count == 0:
        return "Здесь такого списка нет."
    if total > count:
        return "Могу назвать первые {}, всего их {}.".format(count, total)
    return "Это все, больше нет: всего {}.".format(count)


def _lists(page, facts):
    """Списки страницы: о чём -> (название, строки, сколько всего).

    Строка это пара: коротко для списка и что добавить, когда спросили об одном месте.
    """
    if page == "Данные":
        return _data(facts)
    if page == "Риски":
        return _risks(facts)
    if page == "Находки":
        counts = facts["сколько раз сработало правило"]
        names = sorted(counts, key=counts.get, reverse=True)
        lines = [("{}: {}".format(name, counts[name]), "") for name in names]
        return {"правило": ("Чаще всего сработали правила", lines, len(lines))}
    if page == "Группы" and "группы, сверху самые крупные" in facts:
        lines = [
            (
                "Группа {группа}: вошло {вошло денег}, счетов {счетов}".format(**group),
                ", операций {операций}. Где деньги: {где деньги сейчас}".format(**group),
            )
            for group in facts["группы, сверху самые крупные"]
        ]
        return {"группа": ("Самые крупные группы", lines, facts["групп"])}
    if page == "Группы":
        is_whole = len(facts["переводы"]) < MAX_ROWS
        return _own_transfers(facts["переводы"], "группы") if is_whole else {}
    if page == GRAPH:
        rows = {}
        for scheme in facts["схемы"]:
            if len(scheme["переводы"]) < scheme["всего переводов"]:
                return {}
            rows.update({row["операция"]: row for row in scheme["переводы"]})
        return _own_transfers(list(rows.values()), "схем этого счёта")
    return {}


def _data(facts):
    lists = {
        "перевод": (
            "Самые крупные переводы",
            [_transfer(row) for row in facts["самые крупные переводы"]],
            facts["операций"],
        )
    }
    for subject, title in (
        ("отправитель", "больше всех отправили"),
        ("получатель", "больше всех получили"),
    ):
        lines = [("{счёт}: {сумма}".format(**row), "") for row in facts[title]]
        lists[subject] = (title.capitalize(), lines, facts["счетов"])
    for subject, title in (("город", "по городам"), ("канал", "по каналам")):
        lines = [
            ("{}: операций {}, на {}".format(row[subject], row["операций"], row["сумма"]), "")
            for row in facts[title]
        ]
        lists[subject] = ("Больше всего операций", lines, len(lines))
    return lists


def _is_transfers(facts):
    """Карточки на «Рисках» сейчас про операции, а не про счета."""
    return any("операция" in card for card in facts["карточки на экране, сверху самые рискованные"])


def _risks(facts):
    lines = []
    for card in facts["карточки на экране, сверху самые рискованные"]:
        if "операция" in card:
            text, more = "{операция}: риск {риск}, {сумма}", ", {от} → {кому}, {время}"
        else:
            text, more = "{счёт}: риск {риск}, получил {получил}", ", отправил {отправил}"
        reasons = ". Почему: {}".format("; ".join(card["причины"]))
        lines.append((text.format(**card), more.format(**card) + reasons))
    if not lines:
        return {}
    title = "Карточки на экране ({})".format(facts["что выбрано"])
    return {"риск": (title, lines, len(lines))}


def _own_transfers(rows, place):
    """Переводы открытой группы или счёта. rows: все до одного, иначе порядок неверный."""
    if not rows:
        return {}
    rows = sorted(rows, key=lambda row: int(re.sub(r"\D", "", row["сумма"])), reverse=True)
    title = "Самые крупные переводы {}".format(place)
    return {"перевод": (title, [_transfer(row) for row in rows], len(rows))}


def _transfer(row):
    return "{операция}: {сумма}, {от} → {кому}".format(**row), ", {время}".format(**row)
