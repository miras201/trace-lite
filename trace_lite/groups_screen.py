"""Экран «Группы»: счета, связанные подозрительными переводами."""

import streamlit as st

from trace_lite.graph import MAX_CIRCLE, build_network, place_group
from trace_lite.graph_figure import draw_graph
from trace_lite.notes import note_button
from trace_lite.rules import RULE_NAMES
from trace_lite.text import format_money, plural


def open_group(number):
    st.session_state["group"] = number


def close_group():
    st.session_state["group"] = None


def open_group_account(chart_key):
    """Клик по узлу открывает граф этого счёта."""
    for point in st.session_state[chart_key]["selection"]["points"]:
        if point.get("customdata"):
            data = point["customdata"]
            st.session_state["account"] = data[0]
            st.session_state["graph_open"] = True
            return


def show_groups(transactions, groups, accounts):
    number = st.session_state.get("group")
    if number is not None and number < len(groups):
        st.button("← Назад к группам", on_click=close_group)
        _show_group(transactions, groups[number], number, accounts)
        return

    note_button("Группы → весь экран")
    st.write(
        "Группа: счета, которые связаны между собой подозрительными переводами. "
        "Так видно, что отдельные схемы могут быть частью одной."
    )
    if not groups:
        st.info("Связанных групп не нашлось.")
        return
    for number, group in enumerate(groups):
        with st.container(border=True):
            title, rules, action = st.columns([3, 5, 1.6])
            title.markdown(
                "**Группа {}**  \n{}  \n{}".format(
                    number + 1, _size_text(group), format_money(group.amount)
                )
            )
            rules.markdown("\n".join("- " + RULE_NAMES[rule] for rule in group.rules))
            action.button(
                "Открыть",
                key="group {}".format(number),
                on_click=open_group,
                args=(number,),
                use_container_width=True,
            )


def _size_text(group):
    accounts, transfers = len(group.accounts), len(group.transfers)
    return "{} {}, {} {}".format(
        accounts,
        plural(accounts, "счёт", "счёта", "счетов"),
        transfers,
        plural(transfers, "операция", "операции", "операций"),
    )


def _show_group(transactions, group, number, accounts):
    st.header("Группа {}".format(number + 1))
    st.write("{}, всего {}".format(_size_text(group), format_money(group.amount)))
    st.markdown("\n".join("- " + RULE_NAMES[rule] for rule in group.rules))
    transfers = list(group.transfers.itertuples(index=False))
    figure = draw_graph(
        build_network(transactions),
        place_group(transfers, group.accounts[0]),
        None,
        transfers,
        group.roles,
        accounts.set_index("account"),
        {},
        show_time=len(group.accounts) <= MAX_CIRCLE,
    )
    chart_key = "group graph {}".format(number)
    st.plotly_chart(
        figure,
        key=chart_key,
        on_select=lambda: open_group_account(chart_key),
        selection_mode="points",
        theme=None,
        config={"displayModeBar": False, "scrollZoom": False},
    )
    st.caption(
        "Показаны только переводы с высоким риском. Число в узле: риск счёта. "
        "Нажмите на узел, чтобы открыть граф счёта."
    )
    note_button("Группы → группа {}".format(number + 1))
