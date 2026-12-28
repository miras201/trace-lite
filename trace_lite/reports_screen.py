"""Экран «Отчёты»: все файлы в одном месте и история проверки."""

import pandas as pd
import streamlit as st

from trace_lite.downloads import (
    check_file,
    download_account,
    download_comparison,
    download_group,
    download_summary,
    download_worklist,
    source_text,
)
from trace_lite.graph import account_schemes
from trace_lite.page_facts import remember_page, reports_facts
from trace_lite.quality import CONTROL_FILE
from trace_lite.reviews import account_labels, history_of, moment
from trace_lite.scoring import results_csv
from trace_lite.summary import review_progress
from trace_lite.text import format_money

# Название -> кому и для чего. Этот же список читает чат.
FILES = {
    "Сводка (PDF)": "Для руководителя. Весь файл на одной странице: сколько "
    "подозрительного, какие схемы, где деньги, сколько уже разобрано.",
    "Рабочий список (Excel)": "Для аналитика. Все счета с риском от 40 по порядку: "
    "почему, что проверить, итог, комментарий. Там же операции, группы и история.",
    "Отчёт по группе (PDF)": "Одно дело на все связанные счета: что произошло, где "
    "деньги, с кого начать, место для решения и подписи.",
    "Отчёт по счёту (PDF)": "Дело по одному счёту: причины оценки, схемы, что "
    "проверить, решение, история проверки.",
    "Таблица с ответами (Excel)": "Для проверки самой системы. Контрольный файл: где "
    "она нашла схему, где пропустила, где отметила зря.",
    "results.csv": "Файл из условия кейса: номер каждой операции и её оценка от 0 "
    "до 100.",
}


def show_reports(transactions, findings, scored, accounts, groups, file_name):
    progress = review_progress(accounts, account_labels(), st.session_state["comments"])
    remember_page("Отчёты", reports_facts, FILES, progress, history_of())
    source = source_text(file_name, transactions)
    by_account = accounts.set_index("account")
    st.write(
        "Все файлы, которые можно скачать. Каждый собирается в момент нажатия, "
        "поэтому в нём последние отметки, итоги и комментарии."
    )

    left, right = st.columns(2)
    card = _card(left, "Сводка (PDF)")
    if _button(card, "summary"):
        download_summary(transactions, scored, accounts, groups, findings, source)
    card = _card(right, "Рабочий список (Excel)")
    if _button(card, "worklist"):
        download_worklist(scored, accounts, groups, findings, source)

    left, right = st.columns(2)
    card = _card(left, "Отчёт по группе (PDF)")
    if groups:
        number = card.selectbox(
            "Группа",
            range(len(groups)),
            index=st.session_state.get("last_group", 0),
            key="report group",
            format_func=lambda item: "Группа {}, осталось {}".format(
                item + 1, format_money(groups[item].money.left)
            ),
        )
        if _button(card, "group"):
            download_group(number + 1, groups[number], scored, by_account, source)
    else:
        card.write("В этом файле связанных групп не нашлось.")
    card = _card(right, "Отчёт по счёту (PDF)")
    names = list(by_account.index)
    # Сначала предлагаем то, что аналитик только что открывал.
    opened = st.session_state.get("last_account")
    account = card.selectbox(
        "Счёт, сначала самые рискованные",
        names,
        index=names.index(opened) if opened in by_account.index else 0,
        key="report account",
        format_func=lambda name: "{}, риск {}".format(
            name, by_account.loc[name, "risk_score"]
        ),
    )
    if _button(card, "account"):
        schemes = account_schemes(findings, transactions, account)
        download_account(account, schemes, transactions, scored, by_account, source)

    left, right = st.columns(2)
    card = _card(left, "Таблица с ответами (Excel)")
    if _button(card, "comparison"):
        download_comparison(check_file(CONTROL_FILE))
    card = _card(right, "results.csv")
    card.download_button(
        "Скачать",
        results_csv(scored),
        "results.csv",
        "text/csv",
        key="file results",
        type="primary",
        on_click="ignore",
    )

    _show_progress(progress)
    _show_history()


def _card(place, name):
    card = place.container(border=True, height="stretch")
    card.markdown("**{}**".format(name))
    card.write(FILES[name])
    return card


def _button(card, name):
    return card.button("Скачать", key="file {}".format(name), type="primary")


def _show_progress(progress):
    st.subheader("Как идёт проверка")
    st.write(
        "Счетов с высоким риском: {всего}. С итогом: {с итогом}, отмечены без итога: "
        "{отмечены, итога нет}, ещё не смотрели: {ещё не смотрели}.".format(**progress)
    )
    if progress["итог без причины"]:
        st.warning(
            "Итогов без причины: {}. Напишите комментарий на графе счёта, чтобы другой "
            "человек понял решение.".format(progress["итог без причины"])
        )


def _show_history():
    st.subheader("История проверки")
    records = history_of()
    if not records:
        st.write("Пока пусто. Здесь появятся отметки, итоги и комментарии.")
        return
    st.dataframe(
        pd.DataFrame(
            {
                "Когда": moment(record).strftime("%d.%m.%Y %H:%M"),
                "Счёт или операция": ", ".join(record["names"]),
                "Что сделано": record["action"],
                "Комментарий": record["text"],
            }
            for record in reversed(records)
        ),
        hide_index=True,
    )
