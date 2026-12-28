"""Экран «Группы»: счета, связанные подозрительными переводами."""

import streamlit as st

from trace_lite.downloads import download_group, source_text
from trace_lite.graph import MAX_CIRCLE, build_network, place_group
from trace_lite.graph_figure import draw_graph
from trace_lite.money import money_text
from trace_lite.motion import play_button
from trace_lite.page_facts import group_facts, groups_facts, remember_page
from trace_lite.reviews import account_labels, toggle_accounts
from trace_lite.text import (
    first_up,
    format_money,
    keep_numbers_whole,
    plural,
)
from trace_lite.zoom import zoom_buttons

GROUPS_PER_PAGE = 20
MONEY_HELP = (
    "Идём по всем переводам файла по порядку. Любой перевод со счёта сначала тратит "
    "деньги схемы, поэтому остаток занижен. Что было после конца файла, не видно."
)


def _show_more(count):
    st.session_state["groups_shown"] = count


def open_group(number):
    st.session_state["group"] = number


def close_group():
    st.session_state["group"] = None


def open_account(account):
    st.session_state["account"] = account
    st.session_state["graph_open"] = True


def open_group_account(chart_key):
    """Клик по узлу открывает граф этого счёта."""
    for point in st.session_state[chart_key]["selection"]["points"]:
        if point.get("customdata"):
            data = point["customdata"]
            open_account(data[0])
            st.session_state["account_clicked"] = True
            return


def show_groups(transactions, groups, scored, accounts, file_name):
    number = st.session_state.get("group")
    if number is not None and number < len(groups):
        st.button("← Назад к группам", on_click=close_group)
        source = source_text(file_name, transactions)
        _show_group(transactions, groups[number], number, scored, accounts, source)
        return

    remember_page("Группы", groups_facts, groups)
    st.write(
        "Группа: подозрительные схемы, в которых участвует один и тот же счёт. "
        "Сверху группы, в которые вошло больше денег."
    )
    if not groups:
        st.info("Связанных групп не нашлось.")
        return
    entered, left, _ = st.columns([2, 3, 2])
    entered.metric(
        "Вошло денег во все группы",
        format_money(sum(group.amount for group in groups)),
    )
    left.metric(
        "Осталось на счетах участников, не меньше",
        format_money(sum(group.money.left for group in groups)),
        help=MONEY_HELP,
    )
    shown = st.session_state.get("groups_shown", GROUPS_PER_PAGE)
    for number, group in enumerate(groups[:shown]):
        _show_card(group, number)
    if len(groups) > shown:
        st.button(
            "Показать ещё, осталось {}".format(len(groups) - shown),
            on_click=_show_more,
            args=(shown + GROUPS_PER_PAGE,),
        )


def _is_marked(group):
    return st.session_state["marked_accounts"].issuperset(group.accounts)


def _show_card(group, number):
    marked = _is_marked(group)
    card_key = "{} group {}".format("marked card" if marked else "card", number)
    with st.container(border=True, key=card_key):
        title, story, action = st.columns([2.2, 6, 1.8])
        title.markdown(
            "**Группа {}**  \nвошло {}  \nосталось {}  \n{}".format(
                number + 1,
                format_money(group.amount),
                format_money(group.money.left),
                _size_text(group),
            )
        )
        if marked:
            title.markdown(":red-background[**Вся группа отмечена**]")
        story.markdown(_bullets(group.story))
        if group.weak_story:
            story.caption("Слабо связано схем: {}".format(len(group.weak_story)))
        action.button(
            "Открыть",
            key="group {}".format(number),
            on_click=open_group,
            args=(number,),
            use_container_width=True,
        )
        _mark_button(action, group, number)


def _mark_button(container, group, number):
    container.button(
        "Снять отметку" if _is_marked(group) else "Отметить всю группу",
        key="mark group {}".format(number),
        on_click=toggle_accounts,
        args=(group.accounts,),
        use_container_width=True,
    )


def _bullets(lines):
    return keep_numbers_whole("\n".join("- " + line for line in lines))


def _size_text(group):
    accounts = len(group.accounts)
    transfers = len(group.transfers) - len(group.weak_ids)
    return "{} {}, {} {}".format(
        accounts,
        plural(accounts, "счёт", "счёта", "счетов"),
        transfers,
        plural(transfers, "операция", "операции", "операций"),
    )


def _show_group(transactions, group, number, scored, accounts, source):
    accounts = accounts.set_index("account")
    remember_page("Группы", group_facts, group, number, accounts)
    st.session_state["last_group"] = number
    st.header("Группа {}".format(number + 1))
    entered, left, size, action = st.columns(
        [2, 2.6, 2, 2], vertical_alignment="center"
    )
    entered.metric("Вошло денег", format_money(group.amount))
    left.metric(
        "Осталось на счетах, не меньше",
        format_money(group.money.left),
        help=MONEY_HELP,
    )
    size.write(_size_text(group))
    _mark_button(action, group, number)
    if action.button(
        "Отчёт в PDF", key="group report", type="primary", use_container_width=True
    ):
        download_group(number + 1, group, scored, accounts, source)

    st.subheader("Что произошло")
    st.markdown(_bullets(group.story))
    st.subheader("Где деньги сейчас")
    st.write(keep_numbers_whole(first_up(money_text(group.money))))
    _show_first_to_check(group, accounts)
    _show_figure(transactions, group, number, accounts)
    if group.weak_story:
        st.subheader("Слабо связано")
        st.write(
            "На графе бледное. Общий счёт участвует только в одной из схем, а в другой "
            "просто заплатил или получил деньги. Связь может быть случайной."
        )
        st.markdown(_bullets(group.weak_story))


def _show_first_to_check(group, accounts):
    st.subheader("С кого начать")
    if group.end == group.centre:
        people = [(group.centre, group.centre_reason + ", и здесь осели деньги")]
    else:
        people = [(group.centre, group.centre_reason)]
        if group.end:
            people.append((group.end, "здесь осела большая часть денег"))
    for column, (account, reason) in zip(st.columns(2), people):
        with column.container(border=True):
            text, action = st.columns([4, 1.4], vertical_alignment="center")
            text.markdown(
                "**{}**, риск {}  \n{}".format(
                    account, accounts.loc[account, "risk_score"], reason
                )
            )
            action.button(
                "Граф",
                key="first {}".format(account),
                on_click=open_account,
                args=(account,),
                use_container_width=True,
            )


@st.fragment
def _show_figure(transactions, group, number, accounts):
    """Фрагмент: размер меняется без перерисовки всей страницы."""
    if st.session_state.pop("account_clicked", False):
        st.rerun()
    roles = dict(group.roles)
    for account, label in account_labels().items():
        roles[account] = "<br>".join(filter(None, [roles.get(account), label]))
    transfers = list(group.transfers.itertuples(index=False))
    positions = place_group(transfers, group.centre)
    chart_key = "group graph {}".format(number)
    play_button()
    scale = zoom_buttons(chart_key, positions)
    figure = draw_graph(
        build_network(transactions),
        positions,
        None,
        transfers,
        roles,
        accounts,
        {},
        show_time=len(group.accounts) + len(group.weak_accounts) <= MAX_CIRCLE,
        weak_ids=group.weak_ids,
        weak_accounts=set(group.weak_accounts),
        scale=scale,
    )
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
