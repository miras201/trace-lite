"""Экран «Качество»: сравнение оценок с известными ответами."""

import pandas as pd
import streamlit as st

from trace_lite.notes import note_button
from trace_lite.quality import check, file_bytes
from trace_lite.text import format_money, format_number, plural
from trace_lite.ui import card_html

FILES = {
    "Отложенный файл": "hard_2",
    "Учебный файл": "hard_1",
}
CAPTIONS = [
    "hard_2.csv: правила под него не настраивали, это честная проверка",
    "hard_1.csv: по нему правила настраивали, поэтому результат выше",
]

# Почему система ошибается: разобрали каждый случай в этих двух файлах.
MISSED_WHY = {
    "Разделили и собрали": (
        "Счёт отправил четыре крупных перевода подряд, а других операций у него мало. "
        "Поэтому крупные суммы показались системе обычными для него. Вторую половину "
        "схемы, где деньги собрали на одном счёте, она нашла."
    ),
    "Сборщик": (
        "Первый платёж пришёл почти на сутки раньше остальных, и система начала считать сбор "
        "со следующего."
    ),
}
FALSE_WHY = {
    "Семейная пересылка": (
        "Крупная сумма новому получателю. Кто кому родственник, по переводам не видно."
    ),
    "Зарплата, перевод жене, аренда": (
        "Крупная сумма новому получателю. Кто кому родственник, по переводам не видно."
    ),
    "Друзья вернули долг": (
        "Много людей прислали деньги на один счёт, а через несколько дней с него ушла почти "
        "такая же сумма. Так же выглядит счёт-сборщик."
    ),
    "Обычные операции": (
        "Обычный перевод оказался рядом с тем, что похоже на сбор денег: на тот же "
        "счёт или с того же счёта в те же дни."
    ),
}


@st.cache_data(show_spinner="Сравниваю оценки с ответами")
def _check(name):
    return check(name)


def show_quality():
    note_button("Качество → весь экран")
    st.write(
        "Насколько часто система права? В двух вымышленных файлах команда спрятала "
        "схемы и честные операции, которые на них похожи. Система ответов не видит. "
        "Здесь её оценки сравниваются с ответами."
    )
    title = st.radio("Проверочный файл", list(FILES), captions=CAPTIONS, horizontal=True)
    name = FILES[title]
    quality = _check(name)
    _show_numbers(quality)
    _show_mistakes("Пропустили", quality.missed, quality.kinds(True), MISSED_WHY)
    _show_mistakes(
        "Отметили зря", quality.false_alarms, quality.kinds(False), FALSE_WHY
    )
    _show_kinds(quality)
    st.subheader("Посмотреть самому")
    st.write(
        "Скачайте файл и загрузите его вверху страницы: схемы появятся на экранах "
        "«Риски» и «Группы»."
    )
    st.download_button(
        "Скачать {}.csv".format(name),
        file_bytes(name),
        "{}.csv".format(name),
        "text/csv",
        on_click="ignore",
    )
    st.caption(
        "Схемы придумала команда, поэтому на настоящих данных результат может быть "
        "хуже. Ответы к файлу организаторов есть только у жюри."
    )


def _show_numbers(quality):
    false_alarms = quality.marked - quality.found
    honest = len(quality.table) - quality.hidden
    first, second, third, fourth = st.columns(4)
    first.metric("Нашли из схем", "{:.0%}".format(quality.recall))
    second.metric("Верных отметок", "{:.0%}".format(quality.precision))
    third.metric("Пропустили", quality.hidden - quality.found)
    fourth.metric("Отметили зря", false_alarms)
    share = "{:.1f}%".format(100 * false_alarms / honest).replace(".", ",")
    st.markdown(
        "- **Полнота (recall):** в схемах спрятано {} {}, система нашла {}.\n"
        "- **Точность (precision):** система отметила {} {}, из них {} действительно "
        "из схем.\n"
        "- **Ложные тревоги:** зря отмечено {} честных операций из {}.".format(
            quality.hidden,
            _operations(quality.hidden),
            quality.found,
            quality.marked,
            _operations(quality.marked),
            quality.found,
            share,
            format_number(honest),
        )
    )


def _operations(number):
    return plural(number, "операция", "операции", "операций")


def _show_mistakes(title, mistakes, kinds, why):
    st.subheader("{}: {}".format(title, len(mistakes)))
    if mistakes.empty:
        st.write("В этом файле таких ошибок нет.")
        return
    totals = dict(zip(kinds["kind"], kinds["total"]))
    counts = mistakes["kind"].value_counts()
    for kind, count in counts.items():
        with st.container(border=True):
            st.markdown(
                "**{}**, {}: {} из {}".format(kind, title.lower(), count, totals[kind])
            )
            if kind in why:
                st.write(why[kind])
            with st.expander("Операции и что увидела система"):
                rows = mistakes[mistakes["kind"] == kind].sort_values("timestamp")
                for row in rows.itertuples(index=False):
                    st.html(_operation_html(row))


def _operation_html(row):
    subject = [
        row.transaction_id,
        "{} → {}".format(row.sender_account, row.receiver_account),
    ]
    money = [format_money(row.amount), row.timestamp.strftime("%d.%m.%Y %H:%M")]
    return card_html(row, subject, money)


def _show_kinds(quality):
    st.subheader("Результат по видам")
    st.write("Спрятанные схемы: чем больше найдено, тем лучше.")
    _kinds_table(quality.kinds(True), "Найдено", "green")
    st.write("Честные операции: чем меньше отмечено, тем лучше.")
    _kinds_table(quality.kinds(False), "Отмечено зря", "red")


def _kinds_table(kinds, title, color):
    kinds = kinds.assign(share=kinds["marked"] / kinds["total"])
    # Сверху ошибки: меньше всего найденные схемы и чаще всего зря отмеченные.
    kinds = kinds.sort_values(["share", "kind"], ascending=[title == "Найдено", True])
    table = pd.DataFrame(
        {
            "Вид": kinds["kind"],
            title: [
                "{} из {}".format(row.marked, format_number(row.total))
                for row in kinds.itertuples(index=False)
            ],
            "Доля": kinds["share"],
        }
    )
    st.dataframe(
        table,
        hide_index=True,
        height="content",
        column_config={
            "Доля": st.column_config.ProgressColumn(
                format="percent", min_value=0.0, max_value=1.0, color=color
            )
        },
    )
