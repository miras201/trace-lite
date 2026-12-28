"""Экран «Качество»: сравнение оценок с известными ответами."""

from html import escape

import pandas as pd
import streamlit as st

from trace_lite.loader import LoadError
from trace_lite.notes import note_button
from trace_lite.page_facts import no_answers_facts, quality_facts, remember_page
from trace_lite.quality import (
    check,
    compare,
    comparison_csv,
    known_file,
    read_answers,
)
from trace_lite.text import format_money, format_number, plural
from trace_lite.ui import card_html

# Правила под этот файл не настраивали, поэтому проверка честная.
CONTROL_FILE = "control"
LIMITS = {
    "control": (
        "Правила под эту контрольную не настраивали. Но операции в ней придумала "
        "команда, поэтому на настоящих данных результат может быть хуже."
    ),
    "hard_1": (
        "По этому файлу правила настраивали, поэтому результат выше обычного. "
        "Честная проверка на другом файле, control.csv."
    ),
    "hard_2": (
        "По ошибкам в этом файле мы исправили правило, поэтому он больше не "
        "контрольная. Честная проверка на другом файле, control.csv."
    ),
    "test_3": (
        "На этом файле мы смотрели, помогло ли исправление правила. Честная проверка "
        "на другом файле, control.csv."
    ),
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

# Почему система ошибается: разобрали каждый случай в проверочных файлах.
MISSED_WHY = {
    "Дробление одному получателю": (
        "Суммы чуть ниже 120 000 ₸. Система проверяет только более круглые пороги, "
        "рядом это 100 000 ₸ и 150 000 ₸."
    ),
    "Разделили и собрали": (
        "Одна часть из четырёх оказалась слишком маленькой, чтобы сильно отличаться "
        "от обычных переводов этого счёта. Остальную схему система нашла."
    ),
    "Сборщик": (
        "Первый платёж пришёл намного раньше остальных, и система начала считать сбор "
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
        "Много людей прислали деньги на один счёт, а через несколько дней с него ушла "
        "почти такая же сумма. Так же выглядит счёт-сборщик."
    ),
    "Обычные операции": (
        "Обычный перевод случайно похож на схему: попал в те же дни, что и сбор денег, "
        "или был намного крупнее других переводов этого счёта."
    ),
}


@st.cache_data(show_spinner="Сравниваю оценки с ответами")
def _check(name):
    return check(name)


@st.cache_data(show_spinner=False)
def _known_file(transactions):
    return known_file(transactions)


def show_quality(file_name, transactions, scored, is_demo):
    note_button("Качество → весь экран")
    loaded = _known_file(transactions)
    about_system = "Оценка самой системы"
    about_file = "Проверка файла {}".format(file_name)
    # К файлу кейса ответов нет ни у кого, кроме жюри, поэтому начинаем с системы.
    chosen = st.radio(
        "Что показать",
        [about_system, about_file],
        index=0 if is_demo else 1,
        key="quality part {}".format(st.session_state["file_id"]),
        horizontal=True,
    )
    if chosen == about_system:
        _show_system_grade()
    elif loaded is None:
        _show_file_check(file_name, scored)
    else:
        title = "Результат на {}.csv".format(loaded)
        _show_result(title, _check(loaded), True, LIMITS[loaded])
        st.caption(LIMITS[loaded])


def _show_system_grade():
    st.write(
        "Насколько часто система права? Мы устроили ей контрольную: взяли 1 000 "
        "вымышленных операций, про которые заранее известно, какие из схем, а какие "
        "честные. Система ответов не видела. Ниже её отметки (риск 70 и выше) "
        "сравниваются с правильными ответами."
    )
    st.info(
        "Эти числа про систему, а не про загруженный файл. Они одинаковые для любого "
        "файла и изменятся, только если поменять правила."
    )
    title = "Результат контрольной"
    _show_result(title, _check(CONTROL_FILE), True, LIMITS[CONTROL_FILE])
    st.caption(LIMITS[CONTROL_FILE])


def _plain(file_name):
    """Чужое имя файла показываем как есть, без разметки."""
    return "`{}`".format(file_name.replace("`", "'"))


def _show_file_check(file_name, scored):
    """Результат на загруженном файле. Без правильных ответов его не посчитать."""
    remember_page("Качество", no_answers_facts)
    place = st.container()
    uploaded = st.file_uploader(
        "Правильные ответы: CSV с колонками transaction_id и is_fraud, "
        "где 1 из схемы, 0 честная",
        type="csv",
        key="answers {}".format(st.session_state["file_id"]),
    )
    if uploaded is None:
        place.write(
            "Чтобы посчитать, где система права, а где ошиблась на {}, нужны "
            "правильные ответы к нему. Без них чисел здесь нет.".format(
                _plain(file_name)
            )
        )
        return
    try:
        quality = compare(scored, read_answers(uploaded.getvalue()))
    except LoadError as error:
        st.error(str(error))
        return
    _show_result("Результат на {}".format(file_name), quality, False, "")


def _show_result(title, quality, explained, limit):
    """explained: файл наш, и причины ошибок в нём уже разобраны."""
    remember_page(
        "Качество",
        quality_facts,
        title,
        quality,
        MISSED_WHY if explained else {},
        FALSE_WHY if explained else {},
        limit,
    )
    st.header(title)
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
    st.subheader("Все операции в Excel")
    st.write(
        "В таблице у каждой операции есть оценка системы, правильный ответ и что вышло: "
        "нашли верно, пропустили, отметили зря или верно не тронули."
    )
    st.download_button(
        "Скачать таблицу с ответами",
        comparison_csv(quality),
        "comparison.csv",
        "text/csv",
        on_click="ignore",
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
