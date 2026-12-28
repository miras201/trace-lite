"""Сводка для руководителя: весь файл на одной странице PDF."""

from collections import Counter, defaultdict

from trace_lite.loader import summarize
from trace_lite.pdf_page import Report
from trace_lite.reviews import MARKED, OUTCOMES
from trace_lite.rules import RULE_NAMES
from trace_lite.scoring import HIGH, MEDIUM, weight_of
from trace_lite.text import format_money, format_number, plural

MAX_GROUPS = 6


def review_progress(accounts, labels, comments):
    """Сколько счетов с высоким риском уже разобрано. Только их, чтобы сошлось с итогом."""
    risky = accounts.loc[accounts["risk_score"] >= HIGH, "account"]
    found = Counter(labels.get(name, "") for name in risky)
    decided = {name: found[name.lower()] for name in OUTCOMES}
    known = {name.lower() for name in OUTCOMES}
    return {
        "всего": len(risky),
        "с итогом": sum(decided.values()),
        **decided,
        "отмечены, итога нет": found[MARKED],
        "ещё не смотрели": found[""],
        "итог без причины": sum(
            labels.get(name) in known and not comments.get(name, "").strip()
            for name in risky
        ),
    }


def count_schemes(scored, findings):
    """Правило -> (сколько случаев, сколько операций).

    Операцию считаем один раз, по самой сильной находке. Поэтому сумма
    операций равна числу операций с высоким риском.
    """
    best = {}
    for finding in findings:
        strength = (weight_of(finding), len(finding.reasons))
        for name in finding.reasons:
            if name not in best or strength > best[name][0]:
                best[name] = (strength, finding)
    cases, transfers = defaultdict(set), Counter()
    for name in scored.loc[scored["risk_score"] >= HIGH, "transaction_id"]:
        finding = best[name][1]
        cases[finding.rule].add(id(finding))
        transfers[finding.rule] += 1
    return {
        rule: (len(cases[rule]), count) for rule, count in transfers.most_common()
    }


def build_summary(
    transactions, scored, accounts, groups, findings, labels, comments, quality, source
):
    """labels: счёт -> отметка или итог, quality: результат контрольной."""
    total = summarize(transactions)
    progress = review_progress(accounts, labels, comments)
    pdf = Report()
    pdf.start("Сводка по файлу", source)
    middle = scored["risk_score"].between(MEDIUM, HIGH - 1).sum()
    risky = int((scored["risk_score"] >= HIGH).sum())
    pdf.main_box(
        [
            "Проверено {} {} на {}, с {} по {}.".format(
                format_number(total["transactions"]),
                plural(total["transactions"], "операция", "операции", "операций"),
                format_money(total["total_amount"]),
                total["first"].strftime("%d.%m.%Y"),
                total["last"].strftime("%d.%m.%Y"),
            ),
            "Высокий риск: операций {}, счетов {}. Средний риск: операций {}.".format(
                risky, progress["всего"], middle
            ),
            "Деньги: в {} {} вошло {}, на счетах участников осталось не меньше {}.".format(
                len(groups),
                plural(len(groups), "группу", "группы", "групп"),
                format_money(sum(group.amount for group in groups)),
                format_money(sum(group.money.left for group in groups)),
            ),
            "Разобрано счетов с высоким риском: {} из {}.".format(
                progress["с итогом"], progress["всего"]
            ),
        ]
    )

    pdf.title_line("Какие схемы нашлись")
    pdf.rows(
        ["Схема", "Случаев", "Операций с высоким риском"],
        [
            [RULE_NAMES[rule], str(cases), str(count)]
            for rule, (cases, count) in count_schemes(scored, findings).items()
        ]
        or [["Подозрительных схем нет", "0", "0"]],
        (80, 25, 50),
    )
    if groups:
        _add_groups(pdf, groups, labels)

    pdf.title_line("Как идёт проверка счетов с высоким риском")
    pdf.rows(
        OUTCOMES + ["Отмечены, итога нет", "Ещё не смотрели"],
        [
            [
                str(progress[name])
                for name in OUTCOMES + ["отмечены, итога нет", "ещё не смотрели"]
            ]
        ],
        (36, 36, 36, 36, 36),
    )
    if progress["итог без причины"]:
        pdf.text_line("Итогов без причины: {}.".format(progress["итог без причины"]))

    pdf.title_line("Насколько можно верить системе", room=20)
    pdf.text_line(
        "На контрольном файле с известными ответами система нашла {:.0%} операций из "
        "схем, и {:.0%} её отметок были верными. Данные там придумала команда, поэтому "
        "на настоящих результат может быть хуже.".format(quality.recall, quality.precision)
    )
    pdf.text_line(
        "Высокий риск это подозрение, а не вина. Суммы в сводке подозрительные, это не "
        "ущерб: его система не знает. Остаток посчитан только по переводам из файла."
    )
    return bytes(pdf.output())


def _add_groups(pdf, groups, labels):
    numbered = list(enumerate(groups, start=1))
    numbered.sort(key=lambda pair: -pair[1].money.left)
    known = {name.lower() for name in OUTCOMES}
    pdf.title_line("Где осталось больше всего денег")
    pdf.rows(
        ["Группа", "Счетов", "Вошло", "Осталось", "С кого начать", "С итогом"],
        [
            [
                str(number),
                str(len(group.accounts)),
                format_money(group.amount),
                format_money(group.money.left),
                group.centre,
                "{} из {}".format(
                    sum(labels.get(name) in known for name in group.accounts),
                    len(group.accounts),
                ),
            ]
            for number, group in numbered[:MAX_GROUPS]
        ],
        (18, 18, 30, 30, 30, 24),
    )
    if len(groups) > MAX_GROUPS:
        pdf.text_line(
            "Показаны {} групп из {}, остальные в рабочем списке.".format(
                MAX_GROUPS, len(groups)
            ),
            9,
        )
