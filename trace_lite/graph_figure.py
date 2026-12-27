"""Рисунок графа связей на Plotly."""

from collections import Counter
from html import escape

import plotly.graph_objects as go

from trace_lite.graph import looks_like_shop
from trace_lite.text import format_money

LEVEL_FILL = {"высокий": "#C62F3B", "средний": "#D97706", "низкий": "#64748B"}
SCHEME_LINE = "#C62F3B"
# Слабо связанное с группой: те же цвета, но бледные.
WEAK_FILL = {"высокий": "#EBB1B6", "средний": "#F3CFA3", "низкий": "#CBD2DB"}
WEAK_LINE = "#E3A3A9"
OTHER_LINE = "#B6BEC9"
TEXT = "#1F2937"
NODE_SIZE = 46
SMALL_NODE_SIZE = 34


def draw_graph(
    network,
    positions,
    account,
    scheme_transfers,
    roles,
    accounts,
    near,
    show_time=True,
    weak_ids=frozenset(),
    weak_accounts=frozenset(),
):
    """accounts: таблица оценок с индексом по номеру счёта, near: соседи и шаг.

    weak_ids и weak_accounts рисуются бледно: их связь с группой слабая.
    """
    figure = go.Figure()
    in_scheme = set() if account is None else {account}
    pairs = {}
    for row in scheme_transfers:
        in_scheme.update((row.sender_account, row.receiver_account))
        pairs.setdefault((row.sender_account, row.receiver_account), []).append(row)

    hints = []
    for sender, receiver, edge in network.edges(data=True):
        if sender not in positions or receiver not in positions or sender == receiver:
            continue
        if (sender, receiver) in pairs:
            continue
        if _leads_to_account(sender, receiver, account, near):
            hints.append((sender, receiver, edge))
    _add_other_links(figure, positions, hints)
    for (sender, receiver), transfers in pairs.items():
        if sender != receiver:
            weak = all(row.transaction_id in weak_ids for row in transfers)
            color, width = (WEAK_LINE, 1.8) if weak else (SCHEME_LINE, 3)
            _add_arrow(figure, positions, sender, receiver, color, width)
            _add_label(
                figure, positions, sender, receiver, transfers, in_scheme, show_time
            )

    _add_edge_hints(figure, positions, hints)
    _add_nodes(
        figure, network, positions, account, in_scheme, roles, accounts, weak_accounts
    )

    xs = [x for x, _ in positions.values()]
    ys = [y for _, y in positions.values()]
    height = max(ys) - min(ys) + 260
    figure.update_layout(
        height=int(min(max(height, 300), 1100)),
        margin={"l": 10, "r": 10, "t": 10, "b": 10},
        plot_bgcolor="white",
        paper_bgcolor="white",
        showlegend=False,
        dragmode="pan",
        clickmode="event+select",
        font={"color": TEXT, "size": 14},
        hoverlabel={"font": {"size": 14}},
        xaxis={"visible": False, "range": [min(xs) - 0.9, max(xs) + 0.9]},
        yaxis={"visible": False, "range": [min(ys) - 130, max(ys) + 90]},
    )
    return figure


def _leads_to_account(sender, receiver, account, near):
    """Серые стрелки только по шагам от выбранного счёта, иначе будет паутина."""
    steps = {account: 0, **near}
    if sender not in steps or receiver not in steps:
        return False
    return abs(steps[sender] - steps[receiver]) == 1


def _add_arrow(
    figure, positions, sender, receiver, color, width, gap=NODE_SIZE / 2 + 2
):
    start, end = positions[sender], positions[receiver]
    figure.add_annotation(
        x=end[0],
        y=end[1],
        ax=start[0],
        ay=start[1],
        xref="x",
        yref="y",
        axref="x",
        ayref="y",
        text="",
        showarrow=True,
        arrowhead=2,
        arrowsize=1,
        arrowwidth=width,
        arrowcolor=color,
        standoff=NODE_SIZE / 2 + 2,
        startstandoff=gap,
    )


def _add_other_links(figure, positions, links):
    """Серые связи. Линии лежат под узлами, поверх только короткие стрелки."""
    xs, ys = [], []
    for sender, receiver, _ in links:
        start, end = positions[sender], positions[receiver]
        xs.extend([start[0], end[0], None])
        ys.extend([start[1], end[1], None])
        near_end = {
            sender: tuple(a + (b - a) * 0.8 for a, b in zip(start, end)),
            receiver: end,
        }
        _add_arrow(figure, near_end, sender, receiver, OTHER_LINE, 1.2, 0)
    figure.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="lines",
            line={"color": OTHER_LINE, "width": 1.2},
            hoverinfo="skip",
        )
    )


def _add_label(
    figure, positions, sender, receiver, transfers, in_scheme, show_time
):
    start, end = positions[sender], positions[receiver]
    amount = format_money(sum(row.amount for row in transfers))
    if not show_time:
        text = amount
    elif len(transfers) == 1:
        text = "{}<br>{}".format(amount, transfers[0].timestamp.strftime("%d.%m %H:%M"))
    else:
        text = "{}<br>переводов: {}".format(amount, len(transfers))
    # Подпись ближе к тому столбцу, где счетов больше: там стрелки дальше
    # друг от друга и подписи не сливаются.
    column = Counter(positions[name][0] for name in in_scheme)
    share = 0.5
    if column[start[0]] >= 3 and column[start[0]] > column[end[0]]:
        share = 0.3
    elif column[end[0]] >= 3 and column[start[0]] < column[end[0]]:
        share = 0.7
    figure.add_annotation(
        x=start[0] + (end[0] - start[0]) * share,
        y=start[1] + (end[1] - start[1]) * share,
        text=text,
        showarrow=False,
        bgcolor="white",
        borderpad=2,
        font={"size": 13, "color": SCHEME_LINE},
    )


def _add_edge_hints(figure, positions, hints):
    """Невидимые точки посередине серых стрелок: сумма видна при наведении."""
    if not hints:
        return
    figure.add_trace(
        go.Scatter(
            x=[(positions[a][0] + positions[b][0]) / 2 for a, b, _ in hints],
            y=[(positions[a][1] + positions[b][1]) / 2 for a, b, _ in hints],
            mode="markers",
            marker={"size": 16, "opacity": 0},
            hovertext=[
                "{} → {}<br>{}, переводов: {}".format(
                    escape(sender),
                    escape(receiver),
                    format_money(edge["amount"]),
                    len(edge["transfers"]),
                )
                for sender, receiver, edge in hints
            ],
            hoverinfo="text",
        )
    )


def _add_nodes(
    figure, network, positions, account, in_scheme, roles, accounts, weak_accounts
):
    names = list(positions)
    sizes, colors, borders, widths, symbols, scores, labels, hovers = (
        [[] for _ in range(8)]
    )
    for name in names:
        row = accounts.loc[name]
        shop = looks_like_shop(network, name)
        role = roles.get(name, "похож на магазин" if shop else "")
        title = "<b>{}</b>".format(escape(name)) if name == account else escape(name)
        sizes.append(NODE_SIZE if name in in_scheme else SMALL_NODE_SIZE)
        fill = WEAK_FILL if name in weak_accounts else LEVEL_FILL
        colors.append(fill[row["level"]])
        borders.append("#111827" if name == account else "white")
        widths.append(4 if name == account else 1)
        symbols.append("square" if shop else "circle")
        scores.append(str(row["risk_score"]))
        labels.append("{}<br>{}".format(title, role) if role else title)
        hovers.append(
            "{}<br>риск {}, {}<br>получил {}<br>отправил {}".format(
                escape(name),
                row["risk_score"],
                row["level"],
                format_money(row["received"]),
                format_money(row["sent"]),
            )
        )
    xs = [positions[name][0] for name in names]
    ys = [positions[name][1] for name in names]
    # Подпись стоит под узлом, поэтому это отдельный слой с невидимой точкой.
    figure.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="markers+text",
            marker={"size": NODE_SIZE, "opacity": 0},
            text=labels,
            textposition="bottom center",
            textfont={"size": 13, "color": TEXT},
            hoverinfo="skip",
        )
    )
    figure.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="markers+text",
            marker={
                "size": sizes,
                "color": colors,
                "symbol": symbols,
                "opacity": 1,
                "line": {"color": borders, "width": widths},
            },
            text=scores,
            textposition="middle center",
            textfont={
                "size": 14,
                "color": [TEXT if name in weak_accounts else "white" for name in names],
            },
            customdata=[[name] for name in names],
            hovertext=hovers,
            hoverinfo="text",
            selected={"marker": {"opacity": 1}},
            unselected={"marker": {"opacity": 1}},
        )
    )
