"""Частые вопросы, на которые программа отвечает точно, без ИИ.

Каждое правило: по каким словам узнать вопрос и как ответить по фактам страницы.
Если ни одно не подошло, ответ ищет local_answers.
"""

import re

from trace_lite.chat import RULES
from trace_lite.rules import RULE_NAMES
from trace_lite.text import first_up, format_number, plural
from trace_lite.top_lists import ORDINAL, ORDINALS, only_about

NOT_A_JUDGE = (
    "Система не решает, кто виноват. Она находит переводы, похожие на известные схемы, "
    "и подсказывает, что проверить первым. Владелец счёта с высоким риском сам может "
    "быть жертвой. Решение принимает человек."
)
NO_BLOCKING = (
    "Система никого не блокирует. Счёт можно отметить для проверки, а внизу его графа "
    "записать итог."
)
RISK = (
    "Оценка от 0 до 100 показывает, что проверить первым: до 39 низкий риск, от 40 до 69 "
    "средний, от 70 высокий. Основа оценки это самое сильное сработавшее правило, каждое "
    "следующее добавляет 5 баллов. Это подсказка, а не доказательство."
)
NEXT = {
    "Начало": "Загрузите свой CSV или включите «Показать демо-файл».",
    "Данные": "Проверьте, что файл прочитан верно, и откройте «Риски» в меню вверху: там "
    "операции от самых рискованных.",
    "Группы": "Откройте группу 1: в ней больше всего денег. Внутри написано, с какого "
    "счёта начать, а кнопка «Отчёт в PDF» соберёт дело.",
    "Находки": "Откройте «Риски» в меню вверху и нажмите «Граф» у верхней операции.",
    "Качество": "Посмотрите, где система ошибается, и откройте «Риски» в меню вверху.",
    "Отчёты": "Скачайте рабочий список и идите по нему сверху вниз. Для руководителя есть "
    "сводка на одну страницу.",
}
ABOUT = {
    "Начало": "Здесь загружают CSV с переводами или включают демо-файл.",
    "Данные": "Здесь видно, что прочитано из файла: сколько операций и счетов, на какую "
    "сумму, за какой период. Ниже вся таблица.",
    "Риски": "Здесь операции и счета от самых рискованных. У каждой карточки оценка и "
    "причины, кнопка «Граф» показывает, куда ушли деньги.",
    "Группы": "Здесь подозрительные схемы, связанные общими счетами: сколько денег вошло, "
    "сколько осталось и с кого начать.",
    "Находки": "Здесь видно, какое правило сработало и на каких операциях.",
    "Качество": "Здесь проверка самой системы: сколько схем она нашла, пропустила и что "
    "отметила зря.",
    "Отчёты": "Здесь все файлы для скачивания, ход проверки и её история.",
    "Граф": "Здесь всё об одном счёте: рисунок схемы, путь денег, где деньги сейчас, что "
    "проверить и место для итога.",
}
# Начало слова в вопросе -> объяснение.
TERMS = {
    r"слаб": "Слабая связь: общий счёт участвует только в одной схеме, а в другой просто "
    "заплатил или получил деньги. Такое бывает и случайно.",
    r"групп": "Группа: подозрительные схемы, в которых участвует один и тот же счёт.",
    r"посредник": "Посредник: счёт в середине цепочки. Деньги пришли на него и почти "
    "сразу ушли дальше.",
    r"полнот|recall": "Полнота (recall): какую долю операций из схем система нашла.",
    r"точност|precision": "Точность (precision): какая доля отметок системы верна.",
    r"граф": "Граф показывает счета кружками, а переводы стрелками. Число в кружке это "
    "риск счёта, красные стрелки это найденная схема.",
    r"красн|оранж|серы|цвет": "Красный кружок или число: высокий риск, оранжевый: средний, "
    "серый: низкий. Красная рамка карточки значит, что вы её отметили.",
    r"результат|results": "results.csv: номер каждой операции и её оценка от 0 до 100.",
    r"риск|оценк|балл|скор|70|100|высок|средн|низк": RISK,
}
RULE_WORDS = {
    "unusual_amount": r"необычн|крупн",
    "large_familiar": r"обычн\w+ жизн",
    "night_series": r"ночн",
    "transit": r"транзит",
    "chain": r"цепоч",
    "collector": r"сборщик|сбор\b",
    "below_limit": r"порог|дробл",
    "new_account": r"нов\w+ сч",
    "cycle": r"круг",
    "two_cities": r"город",
    "split_merge": r"раздел",
    "fan_out": r"раздал",
}
MEANING = re.compile(r"что (?:такое|значит|означа|дела\w+ кноп)|кто так(?:ой|ие)|как счита|зачем")


def known_answer(question, page, facts, ready):
    """Точный ответ или None. ready: готовые вопросы страницы и ответы на них."""
    question = question.lower().replace("ё", "е")
    if re.search(
        r"(?:что|зачем|для чего) .*(?:страниц|экран|здесь|тут)", question
    ) and not re.search(r"произош|случил", question):
        return ABOUT[page]
    if MEANING.search(question):
        meaning = _meaning(question)
        if meaning:
            return _with_number(question, page, facts, meaning)
    for words, answer in PAGES.get(_kind(page, facts), []) + COMMON:
        if re.search(words, question):
            text = answer(facts, ready, question) if callable(answer) else answer
            if text:
                return text
    if re.search(r"что делать|что дальше|с чего нач|с кого нач|как нача", question):
        return NEXT.get(page)
    return None


def _kind(page, facts):
    """Список групп и одна открытая группа отвечают по-разному."""
    return "Группа" if "с кого начать" in facts else page


def _rule_of(question):
    for code, words in RULE_WORDS.items():
        if re.search(words.replace("ё", "е"), question):
            return code
    return None


def _meaning(question):
    code = _rule_of(question)
    if code:
        return "«{}»: {}.".format(RULE_NAMES[code], RULES[code])
    for words, text in TERMS.items():
        if re.search(words, question):
            return text
    return None


def _with_number(question, page, facts, meaning):
    """На «Качестве» к объяснению точности и полноты добавляем само число."""
    if page != "Качество":
        return meaning
    for words, name in (("точност|precision", "точность"), ("полнот|recall", "полнота")):
        for title, value in facts.items():
            if re.search(words, question) and title.startswith(name):
                return "{} Сейчас {}.".format(meaning, value)
    return meaning


def _fact(name, text):
    """Ответ из одного факта. text: предложение с местом для числа."""
    def answer(facts, ready, question):
        value = facts.get(name)
        if isinstance(value, int):
            value = format_number(value)
        return None if value is None else text.format(value)

    return answer


def _ready(name):
    return lambda facts, ready, question: ready.get(name)


def _count_risky(facts, ready, question):
    kind = "счетов" if "счет" in question else "операций"
    if kind == "счетов" and "счетов с риском 70 и выше" not in facts:
        return "Это на странице «Риски»: там сверху видно, сколько счетов с риском 70+."
    if "средн" in question:
        number = facts["сколько {} со средним риском".format(kind)]
        return "Со средним риском (40–69) {}: {}.".format(kind, number)
    number = facts["{} с риском 70 и выше".format(kind)]
    return "С высоким риском (70 и выше) {}: {}.".format(kind, number)


def _one_group(facts, ready, question):
    number = int(re.search(r"\d+", question).group())
    for group in facts["группы, сверху самые крупные"]:
        if group["группа"] == number:
            story = " ".join(group["что произошло"])
            if re.search(r"произош|случил", question):
                return "Группа {}. {}".format(number, story)
            if re.search(r"где|осталось|осел", question):
                return "Группа {}. Где деньги: {}".format(number, group["где деньги сейчас"])
            return (
                "Группа {группа}: вошло {вошло денег}, счетов {счетов}, операций "
                "{операций}. {story} Где деньги: {где деньги сейчас}"
            ).format(story=story, **group)
    return "Группы {} нет. Всего групп: {}.".format(number, facts["групп"])


def _other_group(facts, ready, question):
    """Внутри группы спросили о другой: её данных на странице нет."""
    number = int(re.search(r"\d+", question).group())
    if number == facts["группа"]:
        return None
    return "Сейчас открыта группа {}. Чтобы узнать о группе {}, вернитесь к списку групп.".format(
        facts["группа"], number
    )


def _one_card(facts, ready, question):
    """Карточка по номеру: «карточка 5», «пятая операция»."""
    digits = re.search(r"\b\d+\b", question)
    named = ORDINAL.search(question)
    number = int(digits.group()) if digits else ORDINALS[named.group(1)]
    cards = facts["карточки на экране, сверху самые рискованные"]
    if 0 < number <= len(cards):
        return about_card(cards[number - 1])
    return "На экране карточек: {}.".format(len(cards))


def _rules(facts, ready, question):
    counts = facts["сколько раз сработало правило"]
    return "Правил {}, рядом сколько раз сработало: {}.".format(
        len(counts), "; ".join("{} {}".format(*item) for item in counts.items())
    )


def _rule_count(facts, ready, question):
    code = _rule_of(question)
    if not code:
        return None
    times = facts["сколько раз сработало правило"].get(RULE_NAMES[code], 0)
    return "«{}»: {} {}.".format(
        RULE_NAMES[code], times, plural(times, "раз", "раза", "раз")
    )


def _missed(facts, ready, question):
    reasons = facts.get("почему пропустила")
    if not reasons:
        return None
    return " ".join("{}: {}".format(*item) for item in reasons.items())


def _file(facts, ready, question):
    """Что внутри файла, о котором спросили."""
    words = {"сводк": "Сводка", "список|списк": "Рабочий", "ответ": "Таблица"}
    words.update({"групп": "Отчёт по группе", "счет": "Отчёт по счёту"})
    words["results|csv"] = "results"
    for pattern, name in words.items():
        if re.search(pattern, question):
            for file in facts["какие файлы можно скачать"]:
                if file["файл"].startswith(name):
                    return "{}. {}".format(file["файл"], file["для чего"])
    return ready.get("Какой файл кому нужен?")


def _came_from(facts, ready, question):
    return _moves(facts, "кому", "от", "На {} пришло: {}.", "получил всего")


def _went_to(facts, ready, question):
    text = _moves(facts, "от", "кому", "{} отправил: {}.", "отправил всего")
    where = facts["где деньги выбранной схемы сейчас"]
    if where == "схем нет":
        return text
    return "{} Где деньги схемы сейчас: {}".format(text, where)


def _moves(facts, own, other, text, total):
    """Переводы открытого счёта внутри найденных схем."""
    account, moves = facts["открыт счёт"], {}
    for scheme in facts["схемы"]:
        for row in scheme["переводы"]:
            if row[own] == account:
                moves[row["операция"]] = "{} {} {}, {}".format(
                    row["сумма"], "от" if other == "от" else "на", row[other], row["время"]
                )
    if not moves:
        return "В схемах таких переводов у {} нет. Он {}: {}.".format(
            account, total, facts[total]
        )
    return text.format(account, "; ".join(moves.values()))


def _linked(facts, ready, question):
    account = facts["открыт счёт"]
    others = {}
    for scheme in facts["схемы"]:
        others.update(scheme["роли"])
    others.pop(account, None)
    text = "Других участников в схемах этого счёта нет."
    if others:
        text = "В одной схеме с {}: {}.".format(
            account, ", ".join("{} ({})".format(*item) for item in others.items())
        )
    return text + " Остальные связи покажут «Соседи на 1 шаг» над рисунком."


def _role(facts, ready, question):
    account = facts["открыт счёт"]
    roles = {scheme["роли"].get(account): None for scheme in facts["схемы"]}
    roles.pop(None, None)
    if not roles:
        return None
    return "Роль {} в схемах: {}.".format(account, ", ".join(roles))


def _story(facts, ready, question):
    """Что произошло и как это можно объяснить."""
    if not facts["схемы"]:
        return "Подозрительных схем с этим счётом программа не нашла."
    scheme = facts["схемы"][0]
    return "{} Возможные объяснения: {}.".format(
        scheme["что произошло"], "; ".join(scheme["возможные объяснения"])
    )


def _when(facts, ready, question):
    if not facts["схемы"]:
        return None
    rows = facts["схемы"][0]["переводы"]
    return "Схема «{}»: с {} по {}.".format(
        facts["схемы"][0]["название"], rows[0]["время"], rows[-1]["время"]
    )


def _scheme_size(facts, ready, question):
    if not facts["схемы"]:
        return None
    return "; ".join(
        "«{название}»: операций {всего переводов}".format(**scheme)
        for scheme in facts["схемы"]
    ) + "."


def _marked(facts, ready, question):
    return "Отмечено операций: {}. Счетов с отметкой или итогом: {}.".format(
        facts["отмечено операций"], len(facts["счета с отметкой или итогом"])
    )


def _not_found(facts, ready, question):
    """Виды схем, где найдено не всё: «отмечено 0 из 3»."""
    kinds = []
    for name, text in facts.get("какие схемы искали", {}).items():
        found, total = re.findall(r"\d+", text.replace("\u00a0", ""))[:2]
        if found != total:
            kinds.append("{}: {}".format(name, text))
    return "Нашла не всё: {}.".format("; ".join(kinds)) if kinds else None


def _top_city(facts, ready, question):
    city = facts["по городам"][0]
    return "Больше всего операций в городе {город}: {операций}, на {сумма}.".format(**city)


def _largest(facts, ready, question):
    """Самый крупный по всему файлу. «Самый крупный в Алматы» это другой вопрос."""
    answer = ready["Какой перевод самый крупный?"]
    if only_about(" ".join(re.findall(r"\w+", question))):
        return answer
    return "Отдельно по городу, дате или счёту крупные переводы не считаю. По всему файлу: " + answer


def _night(facts, ready, question):
    for title, value in facts.items():
        if title.startswith("операций ночью"):
            return "{}: {}.".format(first_up(title), value)
    return None


def _passed(facts, ready, question):
    return "{} получил {}, отправил {}.".format(
        facts["открыт счёт"], facts["получил всего"], facts["отправил всего"]
    )


def page_summary(question, page, facts, ready):
    """Коротко о странице на вопрос вроде «что скажешь о результатах?» или None."""
    question = question.lower().replace("ё", "е")
    words = re.findall(r"\w+", question)
    if not SUMMARY.search(question) or re.search(r"\d", question):
        return None
    if not all(ABOUT_PAGE.fullmatch(word) or word in OWN_WORDS.get(page, ()) for word in words):
        return None
    collect = SUMMARIES.get(_kind(page, facts))
    return collect(facts, ready) if collect else ABOUT[page]


def _data_summary(facts, ready):
    return (
        "В файле {} операций между {} счетами на {}, {}. С высоким риском {}, со средним {}. "
        "Причины каждой оценки на странице «Риски»."
    ).format(
        format_number(facts["операций"]),
        facts["счетов"],
        facts["общая сумма"],
        facts["период"],
        facts["операций с риском 70 и выше"],
        facts["сколько операций со средним риском"],
    )


def _risks_summary(facts, ready):
    text = "С высоким риском операций {}, счетов {}. Отмечено для проверки операций: {}.".format(
        facts["операций с риском 70 и выше"],
        facts["счетов с риском 70 и выше"],
        facts["отмечено операций"],
    )
    return " ".join([text, ready.get("С кого начать проверку?", "")]).strip()


def _groups_summary(facts, ready):
    return "Связанных групп {}. {}".format(
        facts["групп"], ready.get("Где деньги сейчас?", "")
    ).strip()


def _findings_summary(facts, ready):
    return "Правила отметили {} из {} операций. Чаще всего сработало {}".format(
        facts["операций отметили правила"],
        format_number(facts["всего операций в файле"]),
        ready["Какое правило сработало чаще всего?"],
    )


def _quality_summary(facts, ready):
    if not ready:
        return ABOUT["Качество"]
    rates = [
        "{}: {}.".format(first_up(title), value)
        for title, value in facts.items()
        if title.startswith(("полнота", "точность"))
    ]
    return " ".join([ready["Как часто система ошибается?"], *rates])


SUMMARIES = {
    "Данные": _data_summary,
    "Риски": _risks_summary,
    "Группы": _groups_summary,
    "Группа": lambda facts, ready: "{} {}".format(
        ready["Что произошло в этой группе?"], ready["Где деньги сейчас?"]
    ),
    "Находки": _findings_summary,
    "Качество": _quality_summary,
    "Отчёты": lambda facts, ready: ready["Сколько счетов уже разобрано?"],
    "Граф": lambda facts, ready: ready["Объясни этот счёт"],
}
SUMMARY = re.compile(
    r"\b(?:результат|итог|вывод|целом|общем|кратко|коротко|расскаж|опиши|"
    r"что (?:\w+ ){0,2}(?:скаж|дума|вид|интересн))"
)
# Слова общего вопроса о странице. С любым другим словом это вопрос о чём-то отдельном.
ABOUT_PAGE = re.compile(
    r"что|как\w*|ты|мне|нам|о|об|про|по|в|на|и|а|ну|у|нас|насчет|вообще|целом|общем|кратко|"
    r"коротко|подробн\w*|результат\w*|итог\w*|вывод\w*|скаж\w*|сказать|можешь|дума\w*|"
    r"вид\w*|интересн\w*|расскаж\w*|рассказать|опиши|объясни|подведи|сделай|дай|есть|тут|"
    r"здесь|эт\w+|страниц\w*|экран\w*|файл\w*|данны\w*|проверк\w*|систем\w*|работ\w*|"
    r"анализ\w*|наш\w*|все\w*|получил\w*|вышло|пожалуйста"
)
OWN_WORDS = {
    "Риски": ("риски", "рисках", "операции", "операциях", "счета", "счетах"),
    "Группы": ("группы", "группах", "группа", "группе", "группу"),
    "Находки": ("находки", "находках", "правила", "правилах"),
    "Качество": ("качество", "качестве", "качества", "ошибки", "ошибках"),
    "Отчёты": ("отчеты", "отчетах"),
    "Граф": ("счет", "счете", "графе", "граф"),
}

COMMON = [
    (r"мошенн|преступ|винов|украл|жулик", NOT_A_JUDGE),
    (r"блокир|арест", NO_BLOCKING),
    (
        r"снять .*отмет|убрать .*отмет",
        "Нажмите «Снять отметку» в карточке на странице «Риски» или на графе счёта.",
    ),
    (
        r"как .*отмет",
        "Нажмите «Отметить» в карточке на странице «Риски» или «Отметить для проверки» на "
        "графе счёта.",
    ),
    (r"скача\w* (?:все|файл)", "Все файлы лежат на экране «Отчёты», он последний в меню."),
    (
        r"сам\w+ (?:подозрит|опасн|рискован)|кого .*(?:провер|перв)|кто .*подозрит|"
        r"есть .*подозрит",
        "Откройте «Риски» в меню вверху: операции и счета там стоят от самых рискованных.",
    ),
    (
        r"что ты умее|что умеет|как пользоват|чем .*помо|что .*за (?:сайт|програм)",
        "Я отвечаю по открытой странице и подсказываю, куда нажать. Начните с экрана "
        "«Риски»: сверху самые рискованные операции, кнопка «Граф» покажет, куда ушли "
        "деньги.",
    ),
]
HISTORY = "Внизу этой страницы раздел «История проверки». Записей в нём: {}."
PAGES = {
    "Данные": [
        (r"сколько .*ноч|ноч\w* (?:опер|перев|транз)", _night),
        (r"сколько .*(?:высок|средн\w+ риск|70|опасн|рискован|подозрит)", _count_risky),
        (
            r"сколько (?:\w+ )?(?:опер|транз|перев)\w*"
            r"(?: (?:загру\w*|всего|в файле|здесь|тут|прошло|было))*\W*$",
            _fact("операций", "Операций в файле: {}."),
        ),
        (r"маленьк|наименьш", _fact("самая маленькая сумма", "Самая маленькая сумма: {}.")),
        (
            r"как\w+ (?:общ\w+ )?сумм\w*(?: (?:перевод|операц)\w*)?\W*$",
            _fact("общая сумма", "Общая сумма: {}."),
        ),
        (r"(?:сколько|сумма) .*(?:денег|деньг|всего)", _fact("общая сумма", "Общая сумма: {}.")),
        (
            r"сам\w+ (?:крупн|больш)|(?:крупн|больш|\bтоп\b)\w*(?: \d+)? (?:перев|опер|транз|сумм)",
            _largest,
        ),
        (r"(?=.*канал)(?=.*(?:чаще|попул|актив|больш))", _ready("Через какой канал переводят чаще?")),
        (r"(?=.*город)(?=.*(?:чаще|попул|актив|больш))", _top_city),
        (r"период|как\w+ (?:дат|месяц|дни)|за какое|когда", _fact("период", "Операции {}.")),
    ],
    "Риски": [
        (r"карточк\w* \d+|\d+ карточк", _one_card),
        (ORDINAL.pattern + r" (?:опер|перев|транз|сч[её]т)", _one_card),
        (
            r"(?:с чего|с кого|что|кого) .*(?:нач|перв|сначала)|сам\w+ (?:опасн|рискован)",
            _ready("С кого начать проверку?"),
        ),
        (r"сколько .*отме", _marked),
        (
            r"(?:покаж|остав|только|фильтр).*(?:высок|средн|низк|уров)",
            "Над карточками есть поле «Уровень риска»: лишний уровень уберите крестиком.",
        ),
        (r"сколько .*провер", _count_risky),
        (r"перв\w+ (?:карточк|опер|перев|сч)", _ready("Почему у первой карточки такой риск?")),
        (r"сколько .*(?:высок|средн|70|опасн|рискован|подозрит)", _count_risky),
    ],
    "Группы": [
        (r"групп\w* *(?:№ *)?\d+|\d+\S* групп", _one_group),
        (r"сколько (?:всего |тут |здесь )*групп", _fact("групп", "Групп: {}.")),
        (r"(?:где|куда) .*деньг|осталось|осел", _ready("Где деньги сейчас?")),
        (r"почему .*(?:одной|вместе)", TERMS[r"групп"]),
        (
            r"сам\w+ (?:крупн|больш)|главн|важн|с чего|с кого|перв|с как\w+ .*нач",
            _ready("Какая группа самая крупная?"),
        ),
    ],
    "Группа": [
        (r"групп\w* *(?:№ *)?\d+|\d+\S* групп", _other_group),
        (r"с чего|с кого|кого .*перв", _ready("С кого начать в этой группе?")),
        (r"где .*деньг|осталось|осел", _ready("Где деньги сейчас?")),
        (r"что .*(?:произош|случил|тут|здесь)", _ready("Что произошло в этой группе?")),
        (r"сколько .*счет", _fact("счетов", "Счетов в группе: {}.")),
        (r"сколько .*(?:опер|перев)", _fact("операций", "Операций в группе: {}.")),
        (r"сколько .*(?:ден|вошло)", _fact("вошло денег", "В группу вошло {}.")),
    ],
    "Находки": [
        (r"как\w+ .*правил.*(?:част|чащ|больше)", _ready("Какое правило сработало чаще всего?")),
        (
            r"сколько .*опер\w* .*отмет",
            _fact("операций отметили правила", "Правила отметили операций: {}."),
        ),
        (r"сколько|скольк\w+ раз", _rule_count),
        (r"как\w+ .*(?:правил|схем)|сколько .*правил", _rules),
    ],
    "Качество": [
        (r"почему .*(?:пропус|не наш)", _missed),
        (r"как\w+ .*(?:пропус|не наш|не увид)", _not_found),
        (r"почему", _ready("Почему система отмечает зря?")),
        (r"ошиб|права\b|верить|довер|ложн|зря|точная|тревог|надежн", _ready("Как часто система ошибается?")),
    ],
    "Отчёты": [
        (r"истори", _fact("записей в истории проверки", HISTORY)),
        (r"сколько|разобра|провере", _ready("Сколько счетов уже разобрано?")),
        (r"что .*(?:в|внутри|такое)\b|как\w+ (?:файл|отчет)|для (?:чего|кого)", _file),
    ],
    "Граф": [
        (r"расскаж|опиши|подробн", _ready("Объясни этот счёт")),
        (r"сколько .*(?:прош|приш|получ|отправ|ушло)", _passed),
        (r"как\w+ .*(?:риск|оценк)|опас", _ready("Объясни этот счёт")),
        (r"откуда|от кого|кто .*(?:присл|перев|отправ)", _came_from),
        (r"куда|кому", _went_to),
        (r"где .*деньг", _ready("Где деньги сейчас?")),
        (r"с кем|связан|связ[иь]|участник|сообщник", _linked),
        (r"почему|из-за чего|за что|причин|подозрит", _ready("Объясни этот счёт")),
        (r"что .*(?:проверить|делать|сначала|дальше)|с чего", _ready("Что проверить сначала?")),
        (r"роль|кто это|посредник|сборщик|транзит", _role),
        (r"что .*(?:могло|произош|случил)|объяснен|честн|сценар", _story),
        (r"когда", _when),
        (r"сколько .*(?:опер|перев)", _scheme_size),
    ],
}


def about_card(card):
    """Ответ о карточке на экране «Риски»."""
    name = card.get("операция") or card["счёт"]
    return "{}, риск {} из 100. {}.".format(
        name, card["риск"], first_up("; ".join(card["причины"]))
    )
