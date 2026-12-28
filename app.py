"""Интерфейс TRACE Lite. Запуск: streamlit run app.py"""

from hashlib import sha256
from math import ceil
from pathlib import Path

import pandas as pd
import streamlit as st

from trace_lite import VERSION
from trace_lite.chat_screen import show_chat
from trace_lite.graph_screen import show_graph
from trace_lite.groups import find_groups
from trace_lite.groups_screen import show_groups
from trace_lite.loader import LoadError, load_transactions, summarize
from trace_lite.navigation import (
    FIRST_SCREEN,
    SCREENS,
    keep_scroll,
    navigate,
    warm_up_charts,
)
from trace_lite.notes import note_button, show_notes_panel
from trace_lite.page_facts import (
    data_facts,
    findings_facts,
    remember_page,
    risks_facts,
    start_facts,
)
from trace_lite.quality_screen import show_quality
from trace_lite.reviews import (
    ORDINARY,
    account_labels,
    open_review,
    toggle_accounts,
    toggle_transfer,
    unmark_transfer,
)
from trace_lite.rules import RULE_NAMES
from trace_lite.scoring import HIGH, results_csv, score_accounts, score_transactions
from trace_lite.search import find_all
from trace_lite.text import format_money, format_number
from trace_lite.ui import apply_styles, card_html, start_download
from trace_lite.worklist import build_worklist

DEMO_FILE = Path(__file__).parent / "data" / "transactions.csv"
# Ширина одной буквы в таблице, с небольшим запасом.
LETTER_WIDTH = 8
ROWS_PER_PAGE = 10
EXCEL_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
LEVELS = ["высокий", "средний", "низкий"]


def read_source():
    """Возвращает имя файла и его содержимое."""
    uploaded = st.file_uploader("CSV-файл с транзакциями", type=["csv"])
    if uploaded is not None:
        return uploaded.name, uploaded.getvalue()
    if st.toggle("Показать демо-файл"):
        return DEMO_FILE.name, DEMO_FILE.read_bytes()
    return None, None


def show_data(result):
    remember_page("Данные", data_facts, result)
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
    back, label, forward, _ = st.columns([1, 2.6, 1, 9.4], vertical_alignment="center")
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


def review_labels(row, is_transfer):
    """Подписи в карточке: отметки и итоги проверки операции и её счетов."""
    labels = account_labels()
    if not is_transfer:
        return [labels[row.account].capitalize()] if row.account in labels else []
    names = []
    if row.transaction_id in st.session_state["marked_transfers"]:
        names.append("Операция отмечена")
    for account in dict.fromkeys([row.sender_account, row.receiver_account]):
        if account in labels:
            names.append("{}: {}".format(account, labels[account]))
    return names


def is_marked(row, is_transfer):
    accounts = st.session_state["marked_accounts"]
    if not is_transfer:
        return row.account in accounts
    return (
        row.transaction_id in st.session_state["marked_transfers"]
        or row.sender_account in accounts
        or row.receiver_account in accounts
    )


def show_risk_row(row, is_transfer, account_scores):
    # Кнопка всегда совпадает с цветом: красная карточка значит «Снять отметку».
    marked = is_marked(row, is_transfer)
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
        change, args = toggle_transfer, (row.transaction_id,)
        if marked:
            change = unmark_transfer
            args += ([row.sender_account, row.receiver_account],)
    else:
        account = row.account
        subject = [account]
        money = [
            "получил {}".format(format_money(row.received)),
            "отправил {}".format(format_money(row.sent)),
        ]
        change, args = toggle_accounts, ([account],)

    labels = review_labels(row, is_transfer)
    # По ключу карточка получает класс CSS: отмеченные выделены красным.
    style = "marked card" if marked else "card"
    card_key = "{} {}".format(style, row[0])
    with st.container(border=True, key=card_key):
        info, action = st.columns([9, 1.6])
        info.html(card_html(row, subject, money, labels, ORDINARY.lower()))
        opened = action.button(
            "Граф",
            key="open {}".format(row[0]),
            on_click=open_graph,
            args=(account,),
            use_container_width=True,
        )
        action.button(
            "Снять отметку" if marked else "Отметить",
            key="mark {}".format(row[0]),
            on_click=change,
            args=args,
            use_container_width=True,
        )
        note_button("Риски → карточка {}".format(row[0]), action)
        if opened:
            # Список обновляется отдельно от страницы, а граф это новый экран.
            st.rerun()


def download_worklist(scored, accounts, groups, findings, file_name):
    review = {
        "labels": account_labels(),
        "comments": st.session_state["comments"],
        "marked_transfers": st.session_state["marked_transfers"],
    }
    source = "{}, операций: {}".format(file_name, format_number(len(scored)))
    try:
        data = build_worklist(scored, accounts, groups, findings, review, source)
    except ImportError:
        st.error(
            "Нет библиотеки для Excel. В папке проекта выполните команду "
            "pip install -r requirements.txt и запустите сайт заново."
        )
        return
    start_download(data, "worklist.xlsx", EXCEL_TYPE)


@st.fragment
def show_risks(scored, accounts, groups, findings, file_name):
    """Фрагмент: при листании обновляется только список, а не вся страница."""
    remember_page("Риски", risks_facts, scored, accounts, scored.head(0), "ничего")
    note_button("Риски → весь экран")
    left, middle, checked, done, right = st.columns([1, 1, 1, 1, 1.2])
    left.metric("Операций 70+", int((scored["risk_score"] >= HIGH).sum()))
    middle.metric("Счетов 70+", int((accounts["risk_score"] >= HIGH).sum()))
    checked.metric(
        "Отмечено",
        len(st.session_state["marked_transfers"])
        + len(st.session_state["marked_accounts"]),
    )
    done.metric("Есть итог", len(st.session_state["outcomes"]))
    right.download_button(
        "Скачать results.csv",
        results_csv(scored),
        "results.csv",
        "text/csv",
        use_container_width=True,
    )
    if right.button(
        "Рабочий список (Excel)",
        key="worklist",
        type="primary",
        use_container_width=True,
        help="Кого проверить, почему, где деньги и что вы решили",
    ):
        download_worklist(scored, accounts, groups, findings, file_name)
    st.write(
        "70+ означает высокий риск. Оценка показывает, что проверить первым. Она не доказывает вину: "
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
    shown = table.iloc[start : start + ROWS_PER_PAGE]
    position = "{}, уровни: {}, страница {} из {}".format(
        subject.lower(), ", ".join(levels), page, pages
    )
    remember_page("Риски", risks_facts, scored, accounts, shown, position)
    for row in shown.itertuples(index=False):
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
    """Только то, с чем аналитик уже работал, если он этого хочет."""
    accounts = set(account_labels())
    if is_transfer:
        chosen = table["transaction_id"].isin(st.session_state["marked_transfers"])
        chosen |= table["sender_account"].isin(accounts)
        chosen |= table["receiver_account"].isin(accounts)
    else:
        chosen = table["account"].isin(accounts)
    if not chosen.any():
        return None
    if st.checkbox(
        "Показать только отмеченные и проверенные",
        key="only marked {}".format(is_transfer),
    ):
        return table[chosen]
    return None


def show_findings(transactions, findings):
    note_button("Находки")
    if not findings:
        empty = pd.DataFrame()
        remember_page("Находки", findings_facts, [], empty, "", len(transactions))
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
    remember_page(
        "Находки", findings_facts, findings, table, chosen, len(transactions)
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


@st.cache_data(show_spinner=False, max_entries=5)
def chat_names(raw, _scored, _accounts):
    """Номера, по которым чат узнаёт счета и операции в вопросе."""
    scores = dict(zip(_accounts["account"], _accounts["risk_score"]))
    pairs = zip(_scored["sender_account"], _scored["receiver_account"])
    return scores, dict(zip(_scored["transaction_id"], pairs))


def is_demo(raw):
    """Файл кейса. Git на Windows меняет концы строк, поэтому их не сравниваем."""
    return raw.splitlines() == DEMO_FILE.read_bytes().splitlines()


def prepare_state(raw, accounts, groups):
    """Начальные значения. У каждого файла свои отметки и выбранный счёт."""
    file_id = sha256(raw).hexdigest()
    if st.session_state.get("file_id") != file_id:
        open_review(file_id)
        st.session_state.pop("account", None)
        st.session_state["graph_open"] = False
        st.session_state["group"] = None
    defaults = {
        "screen": FIRST_SCREEN,
        "subject": "Операции",
        "levels": ["высокий", "средний"],
    }
    for name, value in defaults.items():
        # Streamlit забывает выбор на скрытом экране, поэтому сохраняем его сами.
        st.session_state[name] = st.session_state.get(name, value)
    navigate(accounts, groups)
    st.session_state["last_screen"] = st.session_state["screen"]


def main():
    st.set_page_config(page_title="TRACE Lite", layout="wide")
    apply_styles()
    st.title("TRACE Lite")
    st.write("Помощник аналитика: подсказывает, что проверить. Решение принимает человек.")
    st.caption("Версия {}".format(VERSION))

    show_notes_panel()
    note_button("Верх страницы → заголовок и загрузка файла")
    file_name, raw = read_source()
    if raw is None:
        st.info("Загрузите CSV-файл или включите демо-файл.")
        remember_page("Начало", start_facts)
        show_chat({}, {})
        return
    try:
        result, findings, scored, accounts, groups = analyse(raw)
    except LoadError as error:
        st.error(str(error))
        remember_page("Начало", start_facts)
        show_chat({}, {})
        return
    transactions = result.transactions

    prepare_state(raw, accounts, groups)
    screen = st.segmented_control(
        "Экран",
        SCREENS,
        key="screen",
        label_visibility="collapsed",
        on_change=change_screen,
    )
    keep_scroll()
    is_graph = st.session_state["graph_open"]
    if is_graph:
        back = "← Назад к группе" if screen == "Группы" else "← Назад к рискам"
        st.button(back, on_click=close_graph)
        show_graph(transactions, findings, scored, accounts, groups, file_name)
    elif screen == "Риски":
        show_risks(scored, accounts, groups, findings, file_name)
    elif screen == "Группы":
        show_groups(transactions, groups, scored, accounts, file_name)
    elif screen == "Находки":
        show_findings(transactions, findings)
    elif screen == "Качество":
        show_quality(file_name, transactions, scored, is_demo(raw))
    else:
        show_data(result)
    if not is_graph:
        warm_up_charts()
    show_chat(*chat_names(raw, scored, accounts))


main()
