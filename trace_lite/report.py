"""Отчёты в PDF: по одному счёту и по группе.

На первой странице всё для решения: главное, что проверить, место для подписи.
Дальше доказательства: рисунки схем и переводы.
"""

from trace_lite.money import money_text, trace_money
from trace_lite.pdf_page import ROOM_UNDER_TITLE, Report, draw_scheme, scheme_height
from trace_lite.reviews import MARKED, moment
from trace_lite.rules import RULE_NAMES
from trace_lite.scenarios import scenario_of
from trace_lite.text import format_money, plural

MAX_SCHEMES = 4
MAX_ROWS = 15
MAX_ACCOUNTS = 40


def build_report(
    account,
    schemes,
    transactions,
    scored,
    accounts,
    outcome,
    comment,
    history,
    source,
):
    """Отчёт по счёту.

    schemes: находки счёта, первая та, что открыта на экране. scored: оценки
    операций, accounts: оценки счетов. outcome: отметка или итог проверки,
    history: записи о счёте, source: имя файла и число операций.
    """
    row = accounts.loc[account]
    schemes = distinct_schemes(schemes, account)
    pdf = Report()
    pdf.start("Отчёт по счёту {}".format(account), source)

    main = [
        "Риск {} из 100, {}. Получено {}, отправлено {}.".format(
            row["risk_score"],
            row["level"],
            format_money(row["received"]),
            format_money(row["sent"]),
        )
    ]
    if schemes:
        names = ", ".join(RULE_NAMES[scheme.rule].lower() for scheme in schemes)
        ids = {name for scheme in schemes for name in scheme.reasons}
        main.append("Что найдено: {}.".format(names))
        main.append("Где деньги: {}".format(money_text(trace_money(transactions, ids))))
    main.append("Итог проверки: {}.".format(_outcome_text(outcome)))
    pdf.main_box(main)

    pdf.title_line("Почему такая оценка")
    pdf.bullets(row["reasons"].split("\n"))
    _add_checks(pdf, schemes)
    if comment.strip():
        pdf.title_line("Комментарий аналитика")
        pdf.comment_box(comment.strip())
    elif outcome and outcome != MARKED:
        pdf.title_line("Комментарий аналитика")
        pdf.text_line("Причина решения не записана.")
    pdf.decision(outcome)
    _add_schemes(pdf, schemes, account, scored, accounts)
    _add_scenarios(pdf, schemes)
    _add_transfers(pdf, account, scored)
    _add_history(pdf, history)
    return bytes(pdf.output())


def build_group_report(
    number, group, scored, accounts, labels, comments, history, source
):
    """Отчёт по группе: одно дело на все связанные счета.

    labels: счёт -> отметка или итог, comments: счёт -> слова аналитика.
    """
    pdf = Report()
    pdf.start("Отчёт по группе {}".format(number), source)
    people = "{} ({})".format(group.centre, group.centre_reason)
    if group.end and group.end != group.centre:
        people += " и {} (здесь осела большая часть денег)".format(group.end)
    pdf.main_box(
        [
            "Вошло {}. {} {}, {} {}.".format(
                format_money(group.amount),
                len(group.accounts),
                plural(len(group.accounts), "счёт", "счёта", "счетов"),
                len(group.core_ids),
                plural(len(group.core_ids), "операция", "операции", "операций"),
            ),
            "Где деньги: {}".format(money_text(group.money)),
            "С кого начать: {}.".format(people),
        ]
    )
    pdf.title_line("Что произошло")
    pdf.bullets(group.story)
    _add_accounts(pdf, group, accounts, labels)
    _add_checks(pdf, group.schemes)
    commented = [name for name in group.accounts if comments.get(name, "").strip()]
    if commented:
        pdf.title_line("Комментарии аналитика")
        for name in commented:
            pdf.comment_box("{}: {}".format(name, comments[name].strip()))
            pdf.ln(1)
    outcomes = {labels.get(name, "") for name in group.accounts}
    pdf.decision(outcomes.pop() if len(outcomes) == 1 else "")

    _add_schemes(pdf, group.schemes, group.centre, scored, accounts)
    _add_scenarios(pdf, group.schemes)
    if group.weak_story:
        pdf.title_line("Слабо связано, может быть случайно", room=14)
        pdf.bullets(group.weak_story)
    _add_history(pdf, history)
    return bytes(pdf.output())


def distinct_schemes(schemes, account):
    """Схемы без повторов: транзит внутри цепочки это та же самая история."""
    own = [scheme for scheme in schemes if account in scheme.accounts] or schemes[:1]
    # Открытая на экране схема идёт первой, даже если счёт в ней только заплатил.
    ordered = schemes[:1] + [scheme for scheme in own if scheme is not schemes[0]]
    shown, told = [], set()
    for scheme in ordered:
        if not set(scheme.reasons) <= told:
            shown.append(scheme)
            told |= set(scheme.reasons)
    return shown[:MAX_SCHEMES]


def _outcome_text(outcome):
    if outcome == MARKED:
        return "счёт отмечен для проверки, решения пока нет"
    return outcome.lower() or "счёт ещё не проверен"


def _add_schemes(pdf, schemes, account, scored, accounts):
    shown = schemes[:MAX_SCHEMES]
    for number, scheme in enumerate(shown, start=1):
        rows = scored[scored["transaction_id"].isin(set(scheme.reasons))]
        rows = rows.sort_values(["timestamp", "transaction_id"])
        transfers = list(rows.itertuples(index=False))
        name = RULE_NAMES[scheme.rule]
        title = "Схема {}: {}".format(number, name) if len(shown) > 1 else name
        members = {row.sender_account for row in transfers}
        members |= {row.receiver_account for row in transfers}
        centre = account if account in members else transfers[0].sender_account
        # Заголовок, рисунок и начало таблицы держатся вместе.
        pdf.title_line(title, scheme_height(transfers, centre) + ROOM_UNDER_TITLE)
        draw_scheme(pdf, centre, scheme, transfers, accounts)
        pdf.rows(
            ["Операция", "Дата и время", "Отправитель", "Получатель", "Сумма"],
            [
                [
                    row.transaction_id,
                    row.timestamp.strftime("%d.%m.%Y %H:%M"),
                    row.sender_account,
                    row.receiver_account,
                    format_money(row.amount),
                ]
                for row in transfers
            ],
            (22, 34, 28, 28, 30),
        )
    if len(schemes) > len(shown):
        pdf.text_line("Ещё схем: {}. Они есть на сайте.".format(len(schemes) - len(shown)))


def _add_scenarios(pdf, schemes):
    if schemes:
        pdf.title_line("Возможный сценарий")
        pdf.bullets(_without_repeats(scenario_of(scheme)[0] for scheme in schemes))


def _add_checks(pdf, schemes):
    if schemes:
        pdf.title_line("Что проверить")
        pdf.checks(checks_of(schemes))


def checks_of(schemes):
    """Что проверить по всем схемам сразу."""
    return _without_repeats(scenario_of(scheme)[1] for scheme in schemes)


def _without_repeats(parts):
    return list(dict.fromkeys(line for part in parts for line in part))


def _add_accounts(pdf, group, accounts, labels):
    left = {holder.account: holder.amount for holder in group.money.holders}
    order = sorted(
        group.accounts,
        key=lambda name: (-left.get(name, 0), -accounts.loc[name, "risk_score"], name),
    )
    pdf.title_line("Счета, сверху те, где осталось больше денег")
    pdf.rows(
        ["Счёт", "Риск", "Роль", "Осталось из схемы", "Итог проверки"],
        [
            [
                name,
                str(accounts.loc[name, "risk_score"]),
                group.role_of(name),
                format_money(left.get(name, 0)),
                labels.get(name, "не проверен"),
            ]
            for name in order[:MAX_ACCOUNTS]
        ],
        (24, 13, 40, 34, 35),
    )
    if len(order) > MAX_ACCOUNTS:
        pdf.text_line("И ещё счетов: {}.".format(len(order) - MAX_ACCOUNTS))


def _add_transfers(pdf, account, scored):
    own = scored[
        (scored["sender_account"] == account) | (scored["receiver_account"] == account)
    ]
    shown = own.head(MAX_ROWS)
    title = "Все операции счёта: {}".format(len(own))
    if len(shown) < len(own):
        title = "Операции счёта: {} самых рискованных из {}".format(len(shown), len(own))
    pdf.title_line(title)
    pdf.rows(
        ["Операция", "Дата и время", "Перевод", "Сумма", "Риск"],
        [
            [
                row.transaction_id,
                row.timestamp.strftime("%d.%m.%Y %H:%M"),
                "{} → {}".format(row.sender_account, row.receiver_account),
                format_money(row.amount),
                str(row.risk_score),
            ]
            for row in shown.itertuples(index=False)
        ],
        (22, 34, 48, 28, 12),
    )


def _add_history(pdf, history):
    """Кто угодно может восстановить, что и когда делал аналитик."""
    if not history:
        return
    pdf.title_line("История проверки")
    pdf.rows(
        ["Когда", "Что", "Действие", "Комментарий"],
        [
            [
                moment(record).strftime("%d.%m.%Y %H:%M"),
                ", ".join(record["names"]),
                record["action"],
                record["text"],
            ]
            for record in history
        ],
        (30, 26, 42, 56),
    )
