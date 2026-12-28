"""Собирает файлы после нажатия и отдаёт их браузеру.

Файл строится в момент нажатия, поэтому в нём всегда последние отметки,
итоги и комментарии.
"""

import streamlit as st

from trace_lite.quality import CONTROL_FILE, check, comparison_book
from trace_lite.report import build_group_report, build_report
from trace_lite.reviews import account_labels, history_of
from trace_lite.summary import build_summary
from trace_lite.text import format_number
from trace_lite.ui import start_download
from trace_lite.worklist import build_worklist

PDF_TYPE = "application/pdf"
EXCEL_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def source_text(file_name, transactions):
    return "{}, операций: {}".format(file_name, format_number(len(transactions)))


@st.cache_data(show_spinner="Сравниваю оценки с ответами")
def check_file(name):
    return check(name)


def download_summary(transactions, scored, accounts, groups, findings, source):
    summary = build_summary(
        transactions,
        scored,
        accounts,
        groups,
        findings,
        account_labels(),
        st.session_state["comments"],
        check_file(CONTROL_FILE),
        source,
    )
    start_download(summary, "summary.pdf", PDF_TYPE)


def download_account(account, schemes, transactions, scored, accounts, source):
    """schemes: находки счёта, первая та, что важнее. accounts: индекс это счёт."""
    report = build_report(
        account,
        schemes,
        transactions,
        scored,
        accounts,
        account_labels().get(account, ""),
        st.session_state["comments"].get(account, ""),
        history_of([account]),
        source,
    )
    start_download(report, "report_{}.pdf".format(account), PDF_TYPE)


def download_group(number, group, scored, accounts, source):
    """number: с единицы, как на экране. accounts: индекс это счёт."""
    report = build_group_report(
        number,
        group,
        scored,
        accounts,
        account_labels(),
        st.session_state["comments"],
        history_of(group.accounts),
        source,
    )
    start_download(report, "group_{}.pdf".format(number), PDF_TYPE)


def download_worklist(scored, accounts, groups, findings, source):
    review = {
        "labels": account_labels(),
        "comments": st.session_state["comments"],
        "marked_transfers": st.session_state["marked_transfers"],
        "history": history_of(),
    }
    _download_excel(
        "worklist.xlsx",
        build_worklist,
        scored,
        accounts,
        groups,
        findings,
        review,
        source,
    )


def download_comparison(quality):
    _download_excel("comparison.xlsx", comparison_book, quality)


def _download_excel(name, build, *args):
    """build(*args) собирает файл. Без openpyxl говорим, что поставить."""
    try:
        data = build(*args)
    except ImportError:
        st.error(
            "Нет библиотеки для Excel. В папке проекта выполните команду "
            "pip install -r requirements.txt и запустите сайт заново."
        )
        return
    start_download(data, name, EXCEL_TYPE)
