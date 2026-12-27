"""Интерфейс TRACE Lite. Запуск: streamlit run app.py"""

from pathlib import Path

import pandas as pd
import streamlit as st

from trace_lite.loader import LoadError, load_transactions, summarize
from trace_lite.rules import RULE_NAMES, find_all
from trace_lite.text import format_number

DEMO_FILE = Path(__file__).parent / "data" / "transactions.csv"
# Ширина одной буквы в таблице, с небольшим запасом.
LETTER_WIDTH = 8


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


def show_findings(transactions):
    findings = find_all(transactions)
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
    # Колонка не уже самой длинной причины: если она не помещается на экран,
    # таблица прокручивается вбок, а номер операции остаётся на месте.
    reason_width = int(table["reason"].str.len().max()) * LETTER_WIDTH
    st.dataframe(
        table[columns],
        hide_index=True,
        column_config={
            "transaction_id": st.column_config.TextColumn("Операция", pinned=True),
            "sender_account": "Отправитель",
            "receiver_account": "Получатель",
            "amount": st.column_config.NumberColumn("Сумма, ₸", format="localized"),
            "rule": "Правило",
            "reason": st.column_config.TextColumn(
                "Почему отмечено", width=reason_width
            ),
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
    data_tab, findings_tab = st.tabs(["Данные", "Находки"])
    with data_tab:
        show_data(result)
    with findings_tab:
        show_findings(result.transactions)


main()
