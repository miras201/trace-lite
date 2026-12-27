"""Интерфейс TRACE Lite. Запуск: streamlit run app.py"""

from hashlib import sha256
from math import ceil
from pathlib import Path

import pandas as pd
import streamlit as st

from trace_lite.graph_screen import show_graph
from trace_lite.groups import find_groups
from trace_lite.groups_screen import show_groups
from trace_lite.loader import LoadError, load_transactions, summarize
from trace_lite.notes import note_button, show_notes_panel
from trace_lite.rules import RULE_NAMES
from trace_lite.scoring import HIGH, results_csv, score_accounts, score_transactions
from trace_lite.search import find_all
from trace_lite.text import format_money, format_number
from trace_lite.ui import (
    apply_styles,
    card_html,
    scroll_to_top_on_new_screen,
    toggle_mark,
)

DEMO_FILE = Path(__file__).parent / "data" / "transactions.csv"
# Ширина одной буквы в таблице, с небольшим запасом.
LETTER_WIDTH = 8
ROWS_PER_PAGE = 10
SCREENS = ["Данные", "Риски", "Группы", "Находки"]
LEVELS = ["высокий", "средний", "низкий"]


def read_source():
    uploaded = st.file_uploader("CSV-файл с транзакциями", type=["csv"])
    if uploaded is not None:
        return uploaded.getvalue()
    if st.toggle("Показать демо-файл"):
        return DEMO_FILE.read_bytes()
    return None


def show_data(result):
    note_button("Данные")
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


def open_graph(account):
    st.session_state["account"] = account
    st.session_state["graph_open"] = True


def close_graph():
    """Возвращает туда, откуда граф открыли: к рискам или к группе."""
    st.session_state["graph_open"] = False


def change_screen():
    # Повторное нажатие на выбранный экран снимает выбор: остаёмся на нём же.
    if st.session_state["screen"] is None:
        st.session_state["screen"] = st.session_state["last_screen"]
    st.session_state["graph_open"] = False
    st.session_state["group"] = None


def choose_levels(levels):
    st.session_state["levels"] = levels


def change_page(page_key, step, pages):
    """Клики могут прийти быстрее, чем обновится экран, поэтому есть границы."""
    page = st.session_state[page_key] + step
    st.session_state[page_key] = min(max(page, 1), pages)


def choose_page(page_key, pages):
    """Стрелки ‹ и › с номером страницы между ними."""
    page = min(max(st.session_state.setdefault(page_key, 1), 1), pages)
    if pages == 1:
        return page
    back, label, forward, _ = st.columns([1, 2, 1, 10], vertical_alignment="center")
    back.button(
        ":material/chevron_left:",
        key="back",
        help="Предыдущая страница",
        disabled=page == 1,
        on_click=change_page,
        args=(page_key, -1, pages),
        use_container_width=True,
    )
    label.write("Страница {} из {}".format(page, pages))
    forward.button(
        ":material/chevron_right:",
        key="forward",
        help="Следующая страница",
        disabled=page == pages,
        on_click=change_page,
        args=(page_key, 1, pages),
        use_container_width=True,
    )
    return page


def marked_names(row, is_transfer):
    """Что в карточке уже отмечено: сама операция, её счета или счёт."""
    accounts = st.session_state["marked_accounts"]
    if not is_transfer:
        return ["Отмечен"] if row.account in accounts else []
    names = []
    if row.transaction_id in st.session_state["marked_transfers"]:
        names.append("Операция отмечена")
    for account in dict.fromkeys([row.sender_account, row.receiver_account]):
        if account in accounts:
            names.append("{} отмечен".format(account))
    return names


def show_risk_row(row, is_transfer, account_scores):
    if is_transfer:
        # Из двух счетов открываем тот, который сам рискованнее.
        account = max(
            [row.sender_account, row.receiver_account], key=account_scores.get
        )
        subject = [
            row.transaction_id,
            "{} → {}".format(row.sender_account, row.receiver_account),
        ]
        money = [format_money(row.amount), row.timestamp.strftime("%d.%m.%Y %H:%M")]
        kind = "marked_transfers"
    else:
        account = row.account
        subject = [account]
        money = [
            "получил {}".format(format_money(row.received)),
            "отправил {}".format(format_money(row.sent)),
        ]
        kind = "marked_accounts"

    marks = marked_names(row, is_transfer)
    # По ключу карточка получает класс CSS: отмеченные выделены красным.
    card_key = "{} {}".format("marked card" if marks else "card", row[0])
    with st.container(border=True, key=card_key):
        info, action = st.columns([9, 1.6])
        info.html(card_html(row, subject, money, marks))
        opened = action.button(
            "Граф",
            key="open {}".format(row[0]),
            on_click=open_graph,
            args=(account,),
            use_container_width=True,
        )
        action.button(
            "Снять отметку" if row[0] in st.session_state[kind] else "Отметить",
            key="mark {}".format(row[0]),
            on_click=toggle_mark,
            args=(kind, row[0]),
            use_container_width=True,
        )
        note_button("Риски → карточка {}".format(row[0]), action)
        if opened:
            # Список обновляется отдельно от страницы, а граф это новый экран.
            st.rerun()


@st.fragment
def show_risks(scored, accounts):
    """Фрагмент: при листании обновляется только список, а не вся страница."""
    note_button("Риски → весь экран")
    left, middle, checked, right = st.columns(4)
    left.metric("Операций с высоким риском", int((scored["risk_score"] >= HIGH).sum()))
    middle.metric("Счетов с высоким риском", int((accounts["risk_score"] >= HIGH).sum()))
    checked.metric(
        "Отмечено для проверки",
        len(st.session_state["marked_transfers"])
        + len(st.session_state["marked_accounts"]),
    )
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
        key="subject",
    )
    levels = st.multiselect(
        "Уровень риска",
        LEVELS,
        key="levels",
        placeholder="Выберите уровень",
    )
    if not levels:
        ask_for_level()
        return
    is_transfer = subject == "Операции"
    table = scored if is_transfer else accounts
    table = table[table["level"].isin(levels)]
    marked = choose_marked(scored if is_transfer else accounts, is_transfer)
    if marked is not None:
        table = marked
    if table.empty:
        st.info("Нет записей с таким уровнем риска.")
        return

    pages = ceil(len(table) / ROWS_PER_PAGE)
    # Ключ зависит от фильтра: новый выбор снова начинается с первой страницы.
    page = choose_page("page {} {}".format(subject, " ".join(levels)), pages)
    start = (page - 1) * ROWS_PER_PAGE
    account_scores = dict(zip(accounts["account"], accounts["risk_score"]))
    for row in table.iloc[start : start + ROWS_PER_PAGE].itertuples(index=False):
        show_risk_row(row, is_transfer, account_scores)


def ask_for_level():
    """Все уровни убраны: список пуст, пока аналитик не выберет, что показать."""
    with st.container(border=True):
        st.subheader("Какой уровень риска показать?")
        for column, level in zip(st.columns(len(LEVELS)), LEVELS):
            column.button(
                level.capitalize(),
                key="choose {}".format(level),
                on_click=choose_levels,
                args=([level],),
                use_container_width=True,
            )


def choose_marked(table, is_transfer):
    """Отмеченные операции или счета, если аналитик хочет видеть только их."""
    accounts = st.session_state["marked_accounts"]
    if is_transfer:
        chosen = table["transaction_id"].isin(st.session_state["marked_transfers"])
        chosen |= table["sender_account"].isin(accounts)
        chosen |= table["receiver_account"].isin(accounts)
    else:
        chosen = table["account"].isin(accounts)
    if not chosen.any():
        return None
    if st.checkbox("Показать только отмеченные", key="only marked {}".format(is_transfer)):
        return table[chosen]
    return None


def show_findings(transactions, findings):
    note_button("Находки")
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


@st.cache_data(show_spinner="Проверяю переводы", max_entries=5)
def analyse(raw):
    """Считается один раз для каждого файла, а не при каждом нажатии."""
    result = load_transactions(raw)
    findings = find_all(result.transactions)
    scored = score_transactions(result.transactions, findings)
    accounts = score_accounts(result.transactions, findings)
    groups = find_groups(scored, findings)
    return result, findings, scored, accounts, groups


def prepare_state(raw):
    """Начальные значения. Новый файл сбрасывает отметки и выбранный счёт."""
    file_id = sha256(raw).hexdigest()
    if st.session_state.get("file_id") != file_id:
        st.session_state["file_id"] = file_id
        st.session_state["marked_accounts"] = set()
        st.session_state["marked_transfers"] = set()
        st.session_state.pop("account", None)
        st.session_state["graph_open"] = False
        st.session_state["group"] = None
        st.session_state["comments"] = {}
    defaults = {
        "screen": SCREENS[0],
        "subject": "Операции",
        "levels": ["высокий", "средний"],
    }
    for name, value in defaults.items():
        # Streamlit забывает выбор на скрытом экране, поэтому сохраняем его сами.
        st.session_state[name] = st.session_state.get(name, value)
    st.session_state["last_screen"] = st.session_state["screen"]


def main():
    st.set_page_config(page_title="TRACE Lite", layout="wide")
    apply_styles()
    st.title("TRACE Lite")
    st.write("Помощник аналитика: подсказывает, что проверить. Решение принимает человек.")

    show_notes_panel()
    note_button("Верх страницы → заголовок и загрузка файла")
    raw = read_source()
    if raw is None:
        st.info("Загрузите CSV-файл или включите демо-файл.")
        return
    try:
        result, findings, scored, accounts, groups = analyse(raw)
    except LoadError as error:
        st.error(str(error))
        return
    transactions = result.transactions

    prepare_state(raw)
    screen = st.segmented_control(
        "Экран",
        SCREENS,
        key="screen",
        label_visibility="collapsed",
        on_change=change_screen,
    )
    if st.session_state["graph_open"]:
        back = "← Назад к группе" if screen == "Группы" else "← Назад к рискам"
        screen = "Граф"
        st.button(back, on_click=close_graph)
        show_graph(transactions, findings, scored, accounts)
    elif screen == "Риски":
        show_risks(scored, accounts)
    elif screen == "Группы":
        show_groups(transactions, groups, accounts)
        screen = "Группы {}".format(st.session_state["group"])
    elif screen == "Находки":
        show_findings(transactions, findings)
    else:
        show_data(result)
    scroll_to_top_on_new_screen(screen)


main()
