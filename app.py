"""Интерфейс TRACE Lite. Запуск: streamlit run app.py"""

from pathlib import Path

import streamlit as st

from trace_lite.loader import LoadError, load_transactions, summarize

DEMO_FILE = Path(__file__).parent / "data" / "transactions.csv"


def format_number(value):
    return "{:,.0f}".format(value).replace(",", " ")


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
    show_data(result)


main()
