"""Экран «Граф»: счёт, его схема, связи и что проверить."""

import pandas as pd
import streamlit as st

from trace_lite.downloads import download_account, source_text
from trace_lite.graph import (
    account_schemes,
    build_network,
    neighbours,
    place_neighbours,
    place_scheme,
    scheme_roles,
)
from trace_lite.graph_figure import draw_graph
from trace_lite.links import find_links, keep_important, link_text
from trace_lite.money import money_text, trace_money
from trace_lite.motion import play_button
from trace_lite.page_facts import graph_facts, remember_page
from trace_lite.reviews import (
    OUTCOMES,
    account_labels,
    history_of,
    moment,
    set_comment,
    set_outcome,
    toggle_accounts,
)
from trace_lite.rules import RULE_NAMES
from trace_lite.scenarios import scenario_of
from trace_lite.text import (
    first_up,
    format_duration,
    format_money,
    keep_numbers_whole,
)
from trace_lite.ui import LEVEL_COLORS, reasons_html
from trace_lite.zoom import zoom_buttons

CONTEXT = {
    "Только схема": 0,
    "Соседи на 1 шаг": 1,
    "Соседи на 2 шага": 2,
}
MAX_LINKS = 8


def open_clicked_account(chart_key):
    """Клик по узлу графа открывает этот счёт."""
    for point in st.session_state[chart_key]["selection"]["points"]:
        if point.get("customdata"):
            data = point["customdata"]
            st.session_state["account"] = data[0]
            st.session_state["account_clicked"] = True
            return


def show_graph(transactions, findings, scored, accounts, groups, file_name):
    accounts = accounts.set_index("account")
    names = list(accounts.index)
    if st.session_state.get("account") not in accounts.index:
        st.session_state["account"] = names[0]
    account = st.selectbox(
        "Счёт, сначала самые рискованные",
        names,
        key="account",
        format_func=lambda name: "{}, риск {}".format(
            name, accounts.loc[name, "risk_score"]
        ),
    )
    st.session_state["last_account"] = account
    st.header("Граф связей: {}".format(account))
    _show_summary(account, accounts.loc[account])

    schemes = account_schemes(findings, transactions, account)
    scheme = None
    if schemes:
        number = st.selectbox(
            "Схема",
            range(len(schemes)),
            format_func=lambda item: "{}, операций: {}".format(
                RULE_NAMES[schemes[item].rule], len(schemes[item].reasons)
            ),
            key="scheme {}".format(account),
        )
        scheme = schemes[number]
        if account not in scheme.accounts:
            st.caption(
                "Сам счёт не отмечен: он только отправил или получил один из "
                "переводов этой схемы."
            )
    else:
        st.info("Правила не нашли схем с этим счётом. Ниже его обычные связи.")

    remember_page(
        "Граф",
        graph_facts,
        account,
        scheme,
        transactions,
        findings,
        scored,
        accounts,
        groups,
    )
    context_key = "context {} {}".format(account, number if scheme else "без схемы")
    _show_figure(transactions, scored, accounts, groups, account, scheme, context_key)
    if scheme is not None:
        _show_path(_scheme_transfers(transactions, scheme))
        _show_money(trace_money(transactions, scheme.reasons))
        _show_scenario(scheme)
    _show_outcome(account)
    source = source_text(file_name, transactions)
    # Открытая на экране схема идёт в отчёте первой.
    ordered = [scheme] + [item for item in schemes if item is not scheme] if scheme else []
    _show_report(account, ordered, transactions, scored, accounts, source)


def _show_summary(account, row):
    is_marked = account in st.session_state["marked_accounts"]
    card_key = "marked card graph" if is_marked else "card graph"
    with st.container(border=True, key=card_key):
        score, money, reasons, action = st.columns([1.1, 2, 5, 2])
        score.markdown(
            ":{}[**{}**]  \n{}".format(
                LEVEL_COLORS[row["level"]], row["risk_score"], row["level"]
            )
        )
        money.text(
            "получил {}\nотправил {}".format(
                format_money(row["received"]), format_money(row["sent"])
            )
        )
        reasons.html(reasons_html(row["reasons"]))
        action.button(
            "Снять отметку" if is_marked else "Отметить для проверки",
            on_click=toggle_accounts,
            args=([account],),
            type="secondary" if is_marked else "primary",
        )
        outcome = st.session_state["outcomes"].get(account)
        if is_marked or outcome:
            action.markdown(
                ":{}-background[**{}**]".format(
                    "red" if is_marked else "gray", outcome or "Отмечен для проверки"
                )
            )


def _scheme_transfers(transactions, scheme):
    chosen = transactions[transactions["transaction_id"].isin(set(scheme.reasons))]
    return list(chosen.itertuples(index=False))


@st.fragment
def _show_figure(transactions, scored, accounts, groups, account, scheme, context_key):
    """Фрагмент: размер и соседи меняются без перерисовки всей страницы."""
    if st.session_state.pop("account_clicked", False):
        st.rerun()
    # Ключ свой у каждой схемы, поэтому каждая начинается с первого варианта.
    context = st.radio(
        "Что показать на графе",
        list(CONTEXT) if scheme else list(CONTEXT)[1:],
        key=context_key,
        horizontal=True,
    )
    steps = CONTEXT[context]
    network = build_network(transactions)
    transfers = _scheme_transfers(transactions, scheme) if scheme else []
    scheme_positions = place_scheme(transfers, account)
    # В ключе нет числа шагов: рисунок обновляется на месте, страница не прыгает.
    chart_key = "graph {} {}".format(account, scheme.rule if scheme else "нет схемы")

    everyone, _ = neighbours(
        network, account, steps, accounts["risk_score"], limit=len(accounts)
    )
    near, hidden = neighbours(network, account, steps, accounts["risk_score"])
    only_important = False
    if steps == 2:
        only_important = st.checkbox(
            "Только важное: схема, рискованные счета и те, через кого они связаны",
            value=True,
            key="important {}".format(chart_key),
        )
    if only_important:
        near = keep_important(
            network, account, everyone, set(scheme_positions), accounts
        )
        hidden = len(set(everyone) - set(near) - set(scheme_positions))
    positions = place_neighbours(network, account, scheme_positions, near)
    roles = scheme_roles(scheme) if scheme else {}
    for name, label in account_labels().items():
        roles[name] = "<br>".join(filter(None, [roles.get(name), label]))

    if len(transfers) > 1:
        play_button()
    scale = zoom_buttons(chart_key, positions)
    figure = draw_graph(
        network, positions, account, transfers, roles, accounts, near, scale=scale
    )
    st.plotly_chart(
        figure,
        key=chart_key,
        on_select=lambda: open_clicked_account(chart_key),
        selection_mode="points",
        theme=None,
        config={"displayModeBar": False, "scrollZoom": False},
    )
    st.caption(
        "Число в узле: риск счёта. Красный: высокий, оранжевый: средний, серый: "
        "низкий. Чёрная рамка: выбранный счёт. Квадрат: похож на магазин. Красные "
        "стрелки: схема, серые: остальные переводы. Нажмите на узел, чтобы открыть счёт."
    )
    if only_important:
        st.caption("Скрыто обычных счетов: {}.".format(hidden))
    elif steps == 1 and scheme and len(positions) == len(scheme_positions):
        st.caption("Других переводов у этого счёта нет: все его связи внутри схемы.")
    elif len(positions) > len(scheme_positions):
        text = "Соседи сверху прислали деньги выбранному счёту, снизу получили от него."
        if steps == 2:
            text += " Дальние ряды: соседи этих соседей."
        if hidden > 0:
            text += " Не поместилось соседей: {}, показаны самые важные.".format(hidden)
        st.caption(text)
    if steps > 0:
        scores = dict(zip(scored["transaction_id"], scored["risk_score"]))
        _show_links(
            find_links(
                network,
                account,
                near,
                set(scheme_positions),
                accounts,
                scores,
                groups,
            ),
            steps,
        )


def _show_links(links, steps):
    st.subheader("Как это связано")
    st.write(
        "**Красные стрелки** это одна схема. **Серые стрелки** это обычные переводы, "
        "сами по себе они ничего не доказывают."
    )
    if not links:
        st.write(
            "Других счетов с высоким риском на расстоянии {} нет.".format(
                "одного шага" if steps == 1 else "двух шагов"
            )
        )
        return
    st.write("Другие счета с высоким риском рядом:")
    lines = [link_text(link) for link in links[:MAX_LINKS]]
    st.markdown(keep_numbers_whole("\n".join("- " + line for line in lines)))
    if len(links) > MAX_LINKS:
        st.write("И ещё {}.".format(len(links) - MAX_LINKS))


def _show_path(transfers):
    st.subheader("Путь денег")
    rows = []
    previous = None
    for number, row in enumerate(transfers, start=1):
        pause = "" if previous is None else format_duration(row.timestamp - previous)
        previous = row.timestamp
        rows.append(
            {
                "Шаг": number,
                "Операция": row.transaction_id,
                "Дата и время": row.timestamp.strftime("%d.%m.%Y %H:%M"),
                "Отправитель": row.sender_account,
                "Получатель": row.receiver_account,
                "Сумма": format_money(row.amount),
                "Прошло с прошлого шага": pause,
            }
        )
    st.dataframe(pd.DataFrame(rows), hide_index=True)


def _show_money(money):
    st.subheader("Где деньги сейчас")
    st.write(keep_numbers_whole(first_up(money_text(money))))
    st.caption(
        "Считаем по всем переводам файла. Любой перевод со счёта сначала тратит деньги "
        "схемы, поэтому остаток занижен. Что было после конца файла, не видно."
    )


def _show_scenario(scheme):
    story, checks = scenario_of(scheme)
    st.subheader("Возможный сценарий")
    st.markdown("\n".join("- " + line for line in story))
    st.subheader("Что проверить")
    st.markdown("\n".join("- " + line for line in checks))
    st.caption(
        "Это предположение. Система видит только движение денег, "
        "решение принимает аналитик."
    )


def _show_outcome(account):
    st.subheader("Итог проверки")
    outcome_key = "outcome {}".format(account)
    # Итог меняется и кнопкой отметки, поэтому выбор каждый раз берём из него.
    st.session_state[outcome_key] = st.session_state["outcomes"].get(account)
    st.segmented_control(
        "Что решил аналитик",
        OUTCOMES,
        key=outcome_key,
        on_change=lambda: set_outcome(account, st.session_state[outcome_key]),
    )
    comment_key = "comment {}".format(account)
    has_outcome = account in st.session_state["outcomes"]
    if has_outcome and account not in st.session_state["comments"]:
        st.warning("Напишите, почему вы так решили. Причина попадёт в отчёт.")
    st.text_area(
        "Почему такой итог" if has_outcome else "Комментарий аналитика",
        help="Попадёт в отчёт и в историю",
        value=st.session_state["comments"].get(account, ""),
        key=comment_key,
        on_change=lambda: set_comment(account, st.session_state[comment_key]),
    )
    records = history_of([account])
    if records:
        with st.expander("История проверки, записей: {}".format(len(records))):
            for record in reversed(records):
                # Комментарий пишет человек, поэтому выводим его без разметки.
                st.text(_record_text(record))


def _record_text(record):
    text = "{}  {}".format(moment(record).strftime("%d.%m.%Y %H:%M"), record["action"])
    return "{}: {}".format(text, record["text"]) if record["text"] else text


def _show_report(account, schemes, transactions, scored, accounts, source):
    st.subheader("Отчёт")
    if st.button("Скачать отчёт в PDF", type="primary"):
        download_account(account, schemes, transactions, scored, accounts, source)
