"""Интерфейс TRACE Lite. Запуск: streamlit run app.py"""

from html import escape
from math import ceil
from pathlib import Path

import pandas as pd
import streamlit as st

from trace_lite.loader import LoadError, load_transactions, summarize
from trace_lite.rules import RULE_NAMES, find_all
from trace_lite.scoring import HIGH, results_csv, score_accounts, score_transactions
from trace_lite.text import format_money, format_number

DEMO_FILE = Path(__file__).parent / "data" / "transactions.csv"
# Ширина одной буквы в таблице, с небольшим запасом.
LETTER_WIDTH = 8
ROWS_PER_PAGE = 10
LEVEL_COLORS = {"высокий": "red", "средний": "orange", "низкий": "green"}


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
    width = int(reasons.str.len().max()) * LETTER_WIDTH
    return st.column_config.TextColumn(title, width=width)


def reasons_html(text):
    """Каждая причина на своей строке, между причинами линия."""
    lines = []
    for number, reason in enumerate(text.split("\n")):
        border = "" if number == 0 else "border-top: 1px solid rgba(128, 128, 128, 0.35);"
        # Номера счетов приходят из чужого файла, поэтому текст экранируется.
        lines.append(
            '<div style="padding: 6px 0; {}">{}</div>'.format(border, escape(reason))
        )
    return "".join(lines)


def show_risk_row(row, is_transfer):
    with st.container(border=True):
        score, subject, money, reasons = st.columns([1.1, 2, 1.8, 6])
        score.markdown(
            ":{}[**{}**]  \n{}".format(LEVEL_COLORS[row.level], row.risk_score, row.level)
        )
        if is_transfer:
            subject.text(
                "{}\n{} → {}".format(
                    row.transaction_id, row.sender_account, row.receiver_account
                )
            )
            money.text(
                "{}\n{}".format(
                    format_money(row.amount), row.timestamp.strftime("%d.%m.%Y %H:%M")
                )
            )
        else:
            subject.text(row.account)
            money.text(
                "получил {}\nотправил {}".format(
                    format_money(row.received), format_money(row.sent)
                )
            )
        reasons.html(reasons_html(row.reasons))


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

    subject = st.radio(
        "Что показать",
        ["Операции", "Счета"],
        captions=[
            "один перевод: кто, кому и сколько отправил",
            "участник: все его переводы вместе",
        ],
        horizontal=True,
    )
    levels = st.multiselect(
        "Уровень риска",
        ["высокий", "средний", "низкий"],
        default=["высокий", "средний"],
        placeholder="Выберите уровень",
    )
    is_transfer = subject == "Операции"
    table = scored if is_transfer else accounts
    table = table[table["level"].isin(levels)]
    if table.empty:
        st.info("Нет записей с таким уровнем риска.")
        return

    pages = ceil(len(table) / ROWS_PER_PAGE)
    page = 1
    if pages > 1:
        # Ключ зависит от фильтра: новый выбор снова начинается с первой страницы.
        page = st.number_input(
            "Страница, всего {}".format(pages),
            min_value=1,
            max_value=pages,
            key="page {} {}".format(subject, " ".join(levels)),
        )
    start = (page - 1) * ROWS_PER_PAGE
    for row in table.iloc[start : start + ROWS_PER_PAGE].itertuples(index=False):
        show_risk_row(row, is_transfer)


def show_findings(transactions, findings):
    if not findings:
        st.info("Правила не нашли в файле подозрительных схем.")
        return
    marked = set()
    for finding in findings:
        marked.update(finding.reasons)
    st.write(
        "Правила отметили операций: {} из {}.".format(
            format_number(len(marked)), format_number(len(transactions))
        )
    )
    st.write(
        "Суммы, время и счета взяты из файла. Название схемы и слова вроде "
        "«похож на магазин» — предположение системы, его проверяет аналитик."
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
