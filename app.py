"""Интерфейс TRACE Lite. Запуск: streamlit run app.py"""

from pathlib import Path

import pandas as pd
import streamlit as st

from trace_lite.loader import LoadError, load_transactions, summarize
from trace_lite.rules import RULE_NAMES, find_all
from trace_lite.scoring import HIGH, results_csv, score_accounts, score_transactions
from trace_lite.text import format_number

DEMO_FILE = Path(__file__).parent / "data" / "transactions.csv"
# Ширина одной буквы в таблице, с небольшим запасом.
LETTER_WIDTH = 8
# Высота строки, в которую помещаются три причины одна под другой.
THREE_LINES = 76


def read_source():
    uploaded = st.file_uploader("CSV-файл с транзакциями", type=["csv"])
    if uploaded is not None:
        return uploaded.getvalue()
    if st.toggle("Показать демо-файл"):
        return DEMO_FILE.read_bytes()
    return None


def show_data(result):
    summary = summarize(result.transactions)
    left, middle, right = st.columns(3)
    left.metric("Транзакций", format_number(summary["transactions"]))
    middle.metric("Счетов", format_number(summary["accounts"]))
    right.metric("Общая сумма, ₸", format_number(summary["total_amount"]))
    st.write(
        "Период: с {} по {}".format(
            summary["first"].strftime("%d.%m.%Y"),
            summary["last"].strftime("%d.%m.%Y"),
        )
    )

    if len(result.problems) > 0:
        st.warning("Пропущено строк с ошибками: {}".format(len(result.problems)))
        st.dataframe(
            result.problems,
            hide_index=True,
            column_config={"line": "Строка файла", "reason": "Что не так"},
        )

    st.dataframe(
        result.transactions,
        hide_index=True,
        column_config={
            "transaction_id": "Операция",
            "timestamp": st.column_config.DatetimeColumn(
                "Дата и время", format="DD.MM.YYYY HH:mm:ss"
            ),
            "sender_account": "Отправитель",
            "receiver_account": "Получатель",
            "amount": st.column_config.NumberColumn("Сумма, ₸", format="localized"),
            "channel": "Канал",
            "city": "Город",
            "sender_account_age_days": st.column_config.NumberColumn(
                "Возраст счёта отправителя, дней", format="%d"
            ),
        },
    )


def reason_column(title, reasons):
    """Колонка не уже самой длинной причины, иначе таблица прокручивается вбок."""
    longest = max(len(line) for text in reasons for line in text.split("\n"))
    width = longest * LETTER_WIDTH
    return st.column_config.TextColumn(title, width=width)


def number_reasons(text):
    """Таблица не показывает переводы строк, поэтому причины нумеруются."""
    reasons = text.split("\n")
    if len(reasons) == 1:
        return text
    return "   ".join(
        "{}) {}".format(number, reason) for number, reason in enumerate(reasons, start=1)
    )


def show_risks(transactions, findings):
    scored = score_transactions(transactions, findings)
    accounts = score_accounts(transactions, findings)

    left, middle, right = st.columns([1, 1, 1])
    left.metric("Операций с высоким риском", int((scored["risk_score"] >= HIGH).sum()))
    middle.metric("Счетов с высоким риском", int((accounts["risk_score"] >= HIGH).sum()))
    right.download_button(
        "Скачать results.csv", results_csv(scored), "results.csv", "text/csv"
    )
    st.write(
        "Оценка показывает, что проверить первым. Она не доказывает вину: "
        "владелец счёта с высоким риском сам может быть жертвой."
    )

    subject = st.radio("Что показать", ["Операции", "Счета"], horizontal=True)
    levels = st.multiselect(
        "Уровень риска",
        ["высокий", "средний", "низкий"],
        default=["высокий", "средний"],
        placeholder="Выберите уровень",
    )
    table = scored if subject == "Операции" else accounts
    table = table[table["level"].isin(levels)]
    if table.empty:
        st.info("Нет записей с таким уровнем риска.")
        return
    money = {
        "amount": "Сумма, ₸",
        "sent": "Отправлено, ₸",
        "received": "Получено, ₸",
    }
    config = {
        "transaction_id": st.column_config.TextColumn("Операция", pinned=True),
        "account": st.column_config.TextColumn("Счёт", pinned=True),
        "risk_score": st.column_config.NumberColumn("Риск, 0–100", format="%d"),
        "level": "Уровень",
        "reasons": reason_column("Почему", table["reasons"]),
        "timestamp": st.column_config.DatetimeColumn(
            "Дата и время", format="DD.MM.YYYY HH:mm"
        ),
        "sender_account": "Отправитель",
        "receiver_account": "Получатель",
    }
    for name, title in money.items():
        config[name] = st.column_config.NumberColumn(title, format="localized")
    # Причины длинные, поэтому они стоят последними.
    order = [name for name in table.columns if name != "reasons"] + ["reasons"]
    table = table[order].assign(reasons=table["reasons"].map(number_reasons))
    st.dataframe(
        table, hide_index=True, column_config=config, row_height=THREE_LINES
    )


def show_findings(transactions, findings):
    if not findings:
        st.info("Правила не нашли в файле подозрительных схем.")
        return
    marked = set()
    for finding in findings:
        marked.update(finding.reasons)
    st.write(
        "Правила отметили операций: {} из {}. Это повод проверить, а не обвинение.".format(
            format_number(len(marked)), format_number(len(transactions))
        )
    )

    found_names = [
        name
        for code, name in RULE_NAMES.items()
        if any(finding.rule == code for finding in findings)
    ]
    chosen = st.selectbox("Правило", ["Все правила"] + found_names)
    rows = []
    for finding in findings:
        name = RULE_NAMES[finding.rule]
        if chosen not in ("Все правила", name):
            continue
        for transaction_id, reason in finding.reasons.items():
            rows.append(
                {"transaction_id": transaction_id, "rule": name, "reason": reason}
            )
    table = pd.DataFrame(rows).merge(
        transactions[
            ["transaction_id", "sender_account", "receiver_account", "amount"]
        ],
        on="transaction_id",
    )
    columns = ["transaction_id", "sender_account", "receiver_account", "amount"]
    if chosen == "Все правила":
        columns.append("rule")
    columns.append("reason")
    st.dataframe(
        table[columns],
        hide_index=True,
        column_config={
            "transaction_id": st.column_config.TextColumn("Операция", pinned=True),
            "sender_account": "Отправитель",
            "receiver_account": "Получатель",
            "amount": st.column_config.NumberColumn("Сумма, ₸", format="localized"),
            "rule": "Правило",
            "reason": reason_column("Почему отмечено", table["reason"]),
        },
    )


def main():
    st.set_page_config(page_title="TRACE Lite", layout="wide")
    st.title("TRACE Lite")
    st.write("Помощник аналитика: подсказывает, что проверить. Решение принимает человек.")

    raw = read_source()
    if raw is None:
        st.info("Загрузите CSV-файл или включите демо-файл.")
        return
    try:
        result = load_transactions(raw)
    except LoadError as error:
        st.error(str(error))
        return
    findings = find_all(result.transactions)
    data_tab, risks_tab, findings_tab = st.tabs(["Данные", "Риски", "Находки"])
    with data_tab:
        show_data(result)
    with risks_tab:
        show_risks(result.transactions, findings)
    with findings_tab:
        show_findings(result.transactions, findings)


main()
