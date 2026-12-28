"""Экран «Качество»: сравнение оценок с известными ответами."""

from html import escape

import pandas as pd
import streamlit as st

from trace_lite.loader import LoadError
from trace_lite.notes import note_button
from trace_lite.quality import (
    CHECK_FILES,
    check,
    compare,
    comparison_csv,
    file_bytes,
    known_file,
    read_answers,
)
from trace_lite.text import format_money, format_number, plural
from trace_lite.ui import card_html

CAPTIONS = {
    "hard_2": "Отложенный: правила под него не настраивали, это честная проверка",
    "hard_1": "Учебный: по нему правила настраивали, поэтому результат выше",
}
# Каждая карточка раскрывает не больше стольких операций, остальные в CSV.
MAX_OPERATIONS = 20

MISSED_MEANING = (
    "Операция на самом деле из схемы, но система поставила ей риск ниже 70. "
    "Аналитик мог бы её не заметить."
)
FALSE_MEANING = (
    "Операция честная, но похожа на схему, и система поставила ей риск 70 или выше. "
    "Например, друзья вернули долг, а это выглядит как сбор денег. Аналитик потратит "
    "время на проверку и увидит, что всё в порядке."
)

# Почему система ошибается: разобрали каждый случай в двух проверочных файлах.
MISSED_WHY = {
    "Разделили и собрали": (
        "Счёт отправил четыре крупных перевода подряд, а других операций у него мало. "
        "Поэтому крупные суммы показались системе обычными для него. Вторую половину "
        "схемы, где деньги собрали на одном счёте, она нашла."
    ),
    "Сборщик": (
        "Первый платёж пришёл почти на сутки раньше остальных, и система начала "
        "считать сбор со следующего."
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
        "Много людей прислали деньги на один счёт, а через несколько дней с него ушла "
        "почти такая же сумма. Так же выглядит счёт-сборщик."
    ),
    "Обычные операции": (
        "Обычный перевод оказался рядом с тем, что похоже на сбор денег: на тот же "
        "счёт или с того же счёта в те же дни."
    ),
}


@st.cache_data(show_spinner="Сравниваю оценки с ответами")
def _check(name):
    return check(name)


@st.cache_data(show_spinner=False)
def _known_file(transactions):
    return known_file(transactions)


def show_quality(file_name, transactions, scored):
    note_button("Качество → весь экран")
    st.write(
        "Экран показывает, насколько часто система права. Для этого её отметки "
        "(риск 70 и выше) сравниваются с правильными ответами: какие операции на "
        "самом деле из схем."
    )
    loaded = _known_file(transactions)
    quality = None
    if loaded is None:
        quality = _own_answers(file_name, scored)
    if quality is not None:
        _show_result(file_name, quality, explained=False)
        return
    name = _choose_check_file(loaded)
    _show_result("{}.csv".format(name), _check(name), explained=True)
    st.download_button(
        "Скачать операции {}.csv".format(name),
        file_bytes(name),
        "{}.csv".format(name),
        "text/csv",
        on_click="ignore",
    )
    st.write(
        "Это 1 000 вымышленных операций, такой же файл, как для загрузки вверху "
        "страницы. Результатов и ответов в нём нет. Загрузите его, чтобы увидеть "
        "спрятанные схемы на экранах «Риски» и «Группы»."
    )
    st.caption(
        "Схемы придумала команда, поэтому на настоящих данных результат может быть хуже."
    )


def _own_answers(file_name, scored):
    """Ответы к загруженному файлу, если они есть у пользователя."""
    with st.container(border=True):
        st.write("**Загружен файл:** `{}`".format(file_name.replace("`", "'")))
        st.write(
            "Качество на нём посчитать нельзя: система не знает, какие операции "
            "в нём на самом деле из схем. Если у вас есть ответы, загрузите их."
        )
        uploaded = st.file_uploader(
            "Ответы к этому файлу: CSV с колонками transaction_id и is_fraud "
            "(1 из схемы, 0 честная)",
            type="csv",
            key="answers {}".format(st.session_state["file_id"]),
        )
        if uploaded is None:
            return None
        try:
            return compare(scored, read_answers(uploaded.getvalue()))
        except LoadError as error:
            st.error(str(error))
            return None


def _choose_check_file(loaded):
    if loaded is None:
        st.subheader("Проверка на файлах с ответами")
        st.write(
            "Команда придумала два файла и спрятала в них схемы и честные операции, "
            "которые на них похожи. Ответы к ним известны. **Эти числа не зависят от "
            "файла, который загружен вверху страницы.**"
        )
    else:
        st.info("Загружен {}.csv. Ответы к нему известны, результат ниже.".format(loaded))
    return st.radio(
        "Проверочный файл",
        CHECK_FILES,
        index=CHECK_FILES.index(loaded) if loaded else 0,
        format_func="{}.csv".format,
        captions=[CAPTIONS[name] for name in CHECK_FILES],
        key="check file {}".format(st.session_state["file_id"]),
    )


def _show_result(file_name, quality, explained):
    """explained: файл наш, и причины ошибок в нём уже разобраны."""
    st.header("Результат на {}".format(file_name))
    _show_numbers(quality)
    _show_mistakes(
        "Пропустили",
        MISSED_MEANING,
        quality.missed,
        quality.kinds(True),
        MISSED_WHY if explained else {},
    )
    _show_mistakes(
        "Отметили зря",
        FALSE_MEANING,
        quality.false_alarms,
        quality.kinds(False),
        FALSE_WHY if explained else {},
    )
    if len(quality.kinds(True)) > 1:
        _show_kinds(quality)
    st.subheader("Скачать")
    st.download_button(
        "Скачать сравнение с ответами",
        comparison_csv(quality),
        "comparison.csv",
        "text/csv",
        type="primary",
        on_click="ignore",
    )
    st.write(
        "Таблица для Excel: по каждой операции видно оценку системы, правильный ответ "
        "и что вышло: нашли верно, пропустили, отметили зря или верно не тронули."
    )


RESULT_CARD = (
    '<div style="border: 1px solid #E5E7EB; border-left: 5px solid {}; '
    'border-radius: 8px; padding: 12px 14px;">'
    '<div style="font-size: 30px; line-height: 1.2;">{}</div>'
    '<div style="font-weight: 600;">{}</div><div>{}</div></div>'
)


def _show_numbers(quality):
    missed = quality.hidden - quality.found
    false_alarms = quality.marked - quality.found
    calm = len(quality.table) - quality.hidden - false_alarms
    cards = [
        ("#0F9D6B", quality.found, "Нашли верно", "Из схемы, и система отметила"),
        ("#C62F3B", missed, "Пропустили", "Из схемы, но система не отметила"),
        ("#E08A00", false_alarms, "Отметили зря", "Честные, но система отметила"),
        ("#94A3B8", calm, "Верно не тронули", "Честные, и система не отметила"),
    ]
    st.html(
        '<div style="display: grid; gap: 12px; '
        'grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));">{}</div>'.format(
            "".join(
                RESULT_CARD.format(color, format_number(number), title, text)
                for color, number, title, text in cards
            )
        )
    )
    left, right = st.columns(2)
    left.metric("Полнота (recall)", "{:.0%}".format(quality.recall))
    left.write(
        "Нашли {} из {} {}, которые на самом деле из схем.".format(
            quality.found,
            quality.hidden,
            plural(quality.hidden, "операции", "операций", "операций"),
        )
    )
    right.metric("Точность (precision)", "{:.0%}".format(quality.precision))
    right.write(
        "Из {} {} системы верны {}.".format(
            quality.marked,
            plural(quality.marked, "отметки", "отметок", "отметок"),
            quality.found,
        )
    )


def _show_mistakes(title, meaning, mistakes, kinds, why):
    st.subheader("{}: {}".format(title, len(mistakes)))
    st.write(meaning)
    if mistakes.empty:
        st.write("В этом файле таких ошибок нет.")
        return
    totals = dict(zip(kinds["kind"], kinds["total"]))
    for kind, count in mistakes["kind"].value_counts().items():
        with st.container(border=True):
            st.html(
                "<b>{}</b>, {}: {} из {}".format(
                    escape(kind), title.lower(), count, format_number(totals[kind])
                )
            )
            if kind in why:
                st.write("Почему: {}".format(why[kind]))
            with st.expander("Операции и что увидела система"):
                rows = mistakes[mistakes["kind"] == kind].sort_values("timestamp")
                for row in rows.head(MAX_OPERATIONS).itertuples(index=False):
                    st.html(_operation_html(row))
                if count > MAX_OPERATIONS:
                    st.write("Остальные есть в файле сравнения, кнопка внизу.")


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
