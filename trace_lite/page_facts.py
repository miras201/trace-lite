"""Что видно на открытой странице, в виде фактов для чата.

Каждый экран при рисовании говорит, что на нём показано. Сами факты
собираются, только когда человек задал вопрос. Всё считает программа.
"""

import streamlit as st

from trace_lite.ai_facts import account_facts, collect_facts
from trace_lite.loader import REQUIRED_COLUMNS, summarize
from trace_lite.money import money_text, trace_money
from trace_lite.reviews import account_labels, moment
from trace_lite.rules import NIGHT_END_HOUR, RULE_NAMES
from trace_lite.scoring import HIGH, MEDIUM
from trace_lite.text import format_money, format_number

MAX_ROWS = 30
MAX_CITIES = 15
MAX_LARGEST = 10
MAX_LEADERS = 10
MAX_WORD = 30


def remember_page(title, collect, *args):
    """title: название экрана, collect: функция, которая вернёт его факты."""
    st.session_state["page"] = (title, collect, args)


def page_title():
    return st.session_state["page"][0]


def page_facts():
    _, collect, args = st.session_state["page"]
    return collect(*args)


def explanation_facts():
    """Факты об открытом на графе счёте для записки от ИИ, уже с метками."""
    account, _, *tables = st.session_state["page"][2]
    return collect_facts(account, *tables)


def start_facts():
    return {
        "файл": "ещё не загружен",
        "как начать": "загрузить свой CSV или включить «Показать демо-файл»",
        "нужные колонки в CSV": REQUIRED_COLUMNS,
        "что умеет система": [
            "ставит каждой операции и каждому счёту оценку риска от 0 до 100 с причинами",
            "рисует граф связей счёта и показывает путь денег",
            "собирает связанные схемы в группы",
            "считает, сколько денег схемы ещё лежит на счетах участников",
            "хранит отметки, итоги проверки и их историю",
            "делает сводку для руководителя, отчёты в PDF и рабочий список для Excel",
        ],
    }


def data_facts(result, scored):
    table = result.transactions
    summary = summarize(table)
    largest = table.nlargest(MAX_LARGEST, "amount")
    days = table["timestamp"].dt.strftime("%d.%m.%Y").value_counts()
    return {
        "операций": summary["transactions"],
        "счетов": summary["accounts"],
        "общая сумма": format_money(summary["total_amount"]),
        "период": "с {} по {}".format(
            summary["first"].strftime("%d.%m.%Y"), summary["last"].strftime("%d.%m.%Y")
        ),
        "операций с риском 70 и выше": int((scored["risk_score"] >= HIGH).sum()),
        "сколько операций со средним риском": _middle(scored),
        "пропущено строк с ошибками": len(result.problems),
        "средняя сумма": format_money(table["amount"].mean()),
        "обычная сумма (медиана)": format_money(table["amount"].median()),
        "самая маленькая сумма": format_money(table["amount"].min()),
        "операций ночью с 00:00 до 0{}:00".format(NIGHT_END_HOUR): int(
            (table["timestamp"].dt.hour < NIGHT_END_HOUR).sum()
        ),
        "самый загруженный день": "{}, операций: {}".format(days.index[0], days.iloc[0]),
        "по каналам": _by(table, "channel", "канал"),
        "по городам": _by(table, "city", "город")[:MAX_CITIES],
        "самые крупные переводы": _transfers(largest),
        "больше всех отправили": _leaders(table, "sender_account"),
        "больше всех получили": _leaders(table, "receiver_account"),
    }


def _by(table, column, title):
    totals = table.groupby(column)["amount"].agg(["size", "sum"])
    return [
        {
            title: str(row.Index)[:MAX_WORD],
            "операций": row.size,
            "сумма": format_money(row.sum),
        }
        for row in totals.sort_values("size", ascending=False).itertuples()
    ]


def _leaders(table, column):
    totals = table.groupby(column)["amount"].sum().nlargest(MAX_LEADERS)
    return [
        {"счёт": name, "сумма": format_money(total)} for name, total in totals.items()
    ]


def _transfers(rows):
    return [
        {
            "операция": row.transaction_id,
            "время": row.timestamp.strftime("%d.%m.%Y %H:%M"),
            "от": row.sender_account,
            "кому": row.receiver_account,
            "сумма": format_money(row.amount),
        }
        for row in rows.itertuples(index=False)
    ]


def risks_facts(scored, accounts, shown, position):
    """shown: карточки на экране, position: что выбрано и какая страница."""
    labels = account_labels()
    cards = []
    for number, row in enumerate(shown.itertuples(index=False), start=1):
        card = {"место на странице": number, "риск": int(row.risk_score)}
        if "transaction_id" in shown:
            card.update(
                {
                    "операция": row.transaction_id,
                    "время": row.timestamp.strftime("%d.%m.%Y %H:%M"),
                    "от": row.sender_account,
                    "кому": row.receiver_account,
                    "сумма": format_money(row.amount),
                }
            )
        else:
            card.update(
                {
                    "счёт": row.account,
                    "получил": format_money(row.received),
                    "отправил": format_money(row.sent),
                }
            )
        card["причины"] = row.reasons.split("\n")
        cards.append(card)
    return {
        "операций с риском 70 и выше": int((scored["risk_score"] >= HIGH).sum()),
        "счетов с риском 70 и выше": int((accounts["risk_score"] >= HIGH).sum()),
        "сколько операций со средним риском": _middle(scored),
        "сколько счетов со средним риском": _middle(accounts),
        "отмечено операций": len(st.session_state["marked_transfers"]),
        "счета с отметкой или итогом": labels,
        "операции со средним риском": _middle_rows(scored),
        "что делать дальше": "нажать «Граф» в карточке: там видно, куда ушли деньги, "
        "и написано, что проверить. Если операция важна, нажать «Отметить»",
        "что выбрано": position,
        "карточки на экране, сверху самые рискованные": cards,
    }


def _middle(table):
    return int(table["risk_score"].between(MEDIUM, HIGH - 1).sum())


def _middle_rows(scored):
    rows = scored[scored["risk_score"].between(MEDIUM, HIGH - 1)].head(MAX_LARGEST)
    return [
        {
            "операция": row.transaction_id,
            "риск": int(row.risk_score),
            "от": row.sender_account,
            "кому": row.receiver_account,
            "сумма": format_money(row.amount),
            "причина": row.reasons.split("\n")[0],
        }
        for row in rows.itertuples(index=False)
    ]


def groups_facts(groups):
    return {
        "что такое группа": "подозрительные схемы, в которых участвует один и тот же счёт",
        "групп": len(groups),
        "вошло денег во все группы": format_money(sum(group.amount for group in groups)),
        "во всех группах осталось на счетах участников не меньше": format_money(
            sum(group.money.left for group in groups)
        ),
        "группы, сверху самые крупные": [
            _group(number, group)
            for number, group in enumerate(groups[:MAX_ROWS], start=1)
        ],
    }


def _group(number, group):
    return {
        "группа": number,
        "вошло денег": format_money(group.amount),
        "где деньги сейчас": money_text(group.money),
        "счетов": len(group.accounts),
        "операций": len(group.transfers) - len(group.weak_ids),
        "что произошло": group.story,
        "слабо связано схем": len(group.weak_story),
    }


def group_facts(group, number, accounts):
    """accounts: таблица оценок с индексом по номеру счёта."""
    facts = _group(number + 1, group)
    facts["с кого начать"] = {"счёт": group.centre, "почему": group.centre_reason}
    if group.end:
        facts["где осела большая часть денег"] = group.end
    facts["счета"] = [
        {
            "счёт": name,
            "риск": int(accounts.loc[name, "risk_score"]),
            "роль": group.role_of(name),
        }
        for name in group.accounts[:MAX_ROWS]
    ]
    facts["переводы"] = _transfers(group.transfers.head(MAX_ROWS))
    facts["слабо связано, может быть случайно"] = group.weak_story
    return facts


def reports_facts(files, progress, history):
    """files: что можно скачать и для кого, progress: сколько счетов разобрано."""
    return {
        "какие файлы можно скачать": [
            {"файл": name, "для чего": about} for name, about in files.items()
        ],
        "счета с высоким риском": progress,
        "записей в истории проверки": len(history),
        "последние записи": [
            {
                "когда": moment(record).strftime("%d.%m.%Y %H:%M"),
                "что": ", ".join(record["names"][:MAX_ROWS]),
                "сделано": record["action"],
                "комментарий": record["text"],
            }
            for record in history[-MAX_LARGEST:]
        ],
    }


def findings_facts(findings, table, chosen, total):
    """table: строки на экране, chosen: выбранное правило."""
    counts = {
        name: sum(finding.rule == code for finding in findings)
        for code, name in RULE_NAMES.items()
    }
    return {
        "всего операций в файле": total,
        "операций отметили правила": len(
            {name for finding in findings for name in finding.reasons}
        ),
        "сколько раз сработало правило": counts,
        "выбрано правило": chosen,
        "строк в таблице": len(table),
        "первые строки таблицы": [
            {
                "операция": row.transaction_id,
                "от": row.sender_account,
                "кому": row.receiver_account,
                "сумма": format_money(row.amount),
                "правило": row.rule,
                "почему": row.reason,
            }
            for row in table.head(MAX_ROWS).itertuples(index=False)
        ],
    }


def quality_facts(title, quality, missed_why, false_why, limit):
    false_alarms = quality.marked - quality.found
    return {
        "что показано": title,
        "полнота (recall), доля найденных": "{:.0%}".format(quality.recall),
        "точность (precision), доля верных отметок": "{:.0%}".format(quality.precision),
        "операций из схем": quality.hidden,
        "из них система нашла": quality.found,
        "пропустила": quality.hidden - quality.found,
        "отметила зря": false_alarms,
        "верно не тронула": len(quality.table) - quality.hidden - false_alarms,
        "какие схемы искали": _kinds(quality.kinds(True)),
        "какие честные операции были похожи на схемы": _kinds(quality.kinds(False)),
        "почему пропустила": _only(missed_why, quality.missed),
        "почему отметила зря": _only(false_why, quality.false_alarms),
        "ограничение": limit,
    }


def _only(reasons, mistakes):
    """Объяснения только тех ошибок, которые в этом файле есть."""
    kinds = set(mistakes["kind"])
    return {kind: text for kind, text in reasons.items() if kind in kinds}


def _kinds(kinds):
    return {
        str(row.kind)[: 2 * MAX_WORD]: "отмечено {} из {}".format(
            row.marked, format_number(row.total)
        )
        for row in kinds.itertuples(index=False)
    }


def no_answers_facts():
    return {
        "что показано": "проверка загруженного файла",
        "результат": "посчитать нельзя: к этому файлу нет правильных ответов",
        "что сделать": "загрузить CSV с колонками transaction_id и is_fraud "
        "или выбрать «Оценка самой системы»",
    }


def graph_facts(account, scheme, transactions, findings, scored, accounts, groups):
    facts = account_facts(account, transactions, findings, scored, accounts, groups)
    return {
        "открыт счёт": account,
        "выбрана схема": RULE_NAMES[scheme.rule] if scheme else "схем нет",
        "отметка или итог проверки": account_labels().get(account, "нет"),
        "где деньги выбранной схемы сейчас": money_text(
            trace_money(transactions, scheme.reasons)
        )
        if scheme
        else "схем нет",
        **facts,
    }
