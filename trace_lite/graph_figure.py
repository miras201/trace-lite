"""Рисунок графа связей на Plotly."""

from collections import Counter
from html import escape

import plotly.graph_objects as go

from trace_lite.graph import looks_like_shop
from trace_lite.links import visible_links
from trace_lite.text import format_money

# Граф лежит на той же светлой «бумаге», что и реестр операций.
PAPER = "#EAE6DA"
LEVEL_FILL = {"высокий": "#B93A32", "средний": "#DDA63A", "низкий": "#6E6F62"}
SCHEME_LINE = "#A8322B"
# Слабо связанное с группой: те же цвета, но бледные.
WEAK_FILL = {"высокий": "#E3B3AC", "средний": "#EBD6A4", "низкий": "#CBC8BA"}
WEAK_LINE = "#CF9A92"
OTHER_LINE = "#A5A293"
OTHER_TEXT = "#5F6054"
TEXT = "#24251F"
FONT = "Manrope, Segoe UI, sans-serif"
NODE_SIZE = 46
SMALL_NODE_SIZE = 34
# Место для подписей сверху и снизу от крайних узлов.
SPACE_ABOVE = 90
SPACE_BELOW = 130
MIN_HEIGHT = 300
# Такая картинка помещается на экран ноутбука без прокрутки.
SCREEN_HEIGHT = 620
MAX_HEIGHT = 900
SMALLEST_FIT = 0.6
# Подписи уменьшаются слабее, чем рисунок, чтобы их можно было прочитать.
SMALLEST_TEXT = 0.85
# Больше подписей на серых стрелках сливаются.
MAX_LINK_LABELS = 10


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
    scale=1,
):
    """accounts: таблица оценок с индексом по номеру счёта, near: соседи и шаг.

    scale: размер картинки, 1 это обычный.
    weak_ids и weak_accounts рисуются бледно: их связь с группой слабая.
    """
    figure = go.Figure()
    in_scheme = set() if account is None else {account}
    pairs = {}
    for row in scheme_transfers:
        in_scheme.update((row.sender_account, row.receiver_account))
        pairs.setdefault((row.sender_account, row.receiver_account), []).append(row)

    hints = [
        (sender, receiver, edge)
        for sender, receiver, edge in visible_links(network, positions, account, near)
        if (sender, receiver) not in pairs
    ]
    _add_other_links(figure, positions, hints)
    for (sender, receiver), transfers in pairs.items():
        if sender != receiver:
            weak = all(row.transaction_id in weak_ids for row in transfers)
            color, width = (WEAK_LINE, 1.8) if weak else (SCHEME_LINE, 3)
            _add_arrow(figure, positions, sender, receiver, color, width)
            _add_label(
                figure, positions, sender, receiver, transfers, in_scheme, show_time
            )

    if len(hints) <= MAX_LINK_LABELS:
        _add_link_labels(figure, positions, hints)
    _add_edge_hints(figure, positions, hints)
    _add_nodes(
        figure, network, positions, account, in_scheme, roles, accounts, weak_accounts
    )

    _resize(figure, scale)
    height = max(_full_height(positions) * scale, MIN_HEIGHT)
    if scale > 1:
        height = min(height, max(MAX_HEIGHT, _full_height(positions)))
    x_range, y_range = _ranges(positions, account, scale, height)
    figure.update_layout(
        height=int(height),
        margin={"l": 10, "r": 10, "t": 10, "b": 10},
        plot_bgcolor=PAPER,
        paper_bgcolor=PAPER,
        showlegend=False,
        dragmode="pan",
        clickmode="event+select",
        font={"family": FONT, "color": TEXT, "size": 14},
        hoverlabel={"font": {"size": 14, "color": PAPER}, "bgcolor": TEXT},
        xaxis={"visible": False, "range": x_range},
        yaxis={"visible": False, "range": y_range},
    )
    return figure


def _full_height(positions):
    ys = [y for _, y in positions.values()]
    return max(ys) - min(ys) + SPACE_ABOVE + SPACE_BELOW


def fit_scale(positions):
    """Размер, при котором картинка видна целиком, но подписи ещё читаются."""
    return min(1, max(SMALLEST_FIT, SCREEN_HEIGHT / _full_height(positions)))


def _ranges(positions, account, scale, height):
    """Какая часть рисунка видна. При увеличении в центре выбранный счёт."""
    xs = [x for x, _ in positions.values()]
    ys = [y for _, y in positions.values()]
    left, right = min(xs) - 0.9, max(xs) + 0.9
    bottom, top = min(ys) - SPACE_BELOW, max(ys) + SPACE_ABOVE
    x_centre, y_centre = (left + right) / 2, (bottom + top) / 2
    if scale > 1 and account in positions:
        x_centre, y_centre = positions[account]
    # По ширине место есть всегда: уменьшаем только высоту, так подписям свободнее.
    x_half = (right - left) / max(scale, 1) / 2
    y_half = height / scale / 2
    return [x_centre - x_half, x_centre + x_half], [y_centre - y_half, y_centre + y_half]


def _resize(figure, scale):
    """Узлы, подписи и стрелки меняются вместе с рисунком."""
    if scale == 1:
        return
    text_scale = max(scale, SMALLEST_TEXT)
    for trace in figure.data:
        if trace.marker.size is not None:
            size = trace.marker.size
            many = isinstance(size, (list, tuple))
            trace.marker.size = (
                [item * scale for item in size] if many else size * scale
            )
        if trace.textfont.size is not None:
            trace.textfont.size *= text_scale
    for note in figure.layout.annotations:
        if note.showarrow:
            note.standoff *= scale
            note.startstandoff *= scale
            note.arrowwidth = max(1, note.arrowwidth * scale)
        else:
            note.font.size *= text_scale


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
        bgcolor=PAPER,
        borderpad=2,
        font={"size": 13, "color": SCHEME_LINE},
    )


def _add_link_labels(figure, positions, links):
    """Суммы обычных переводов, когда их немного."""
    for sender, receiver, edge in links:
        start, end = positions[sender], positions[receiver]
        figure.add_annotation(
            x=(start[0] + end[0]) / 2,
            y=(start[1] + end[1]) / 2,
            text=format_money(edge["amount"]),
            showarrow=False,
            bgcolor=PAPER,
            borderpad=1,
            font={"size": 12, "color": OTHER_TEXT},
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


def _score_color(level, weak):
    """Число в узле: тёмное на светлых цветах, белое на тёмных."""
    return TEXT if weak or level == "средний" else "white"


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
        role = roles.get(name, "")
        title = "<b>{}</b>".format(escape(name)) if name == account else escape(name)
        sizes.append(NODE_SIZE if name in in_scheme else SMALL_NODE_SIZE)
        fill = WEAK_FILL if name in weak_accounts else LEVEL_FILL
        colors.append(fill[row["level"]])
        borders.append(TEXT if name == account else PAPER)
        widths.append(4 if name == account else 1)
        symbols.append("square" if shop else "circle")
        scores.append(str(row["risk_score"]))
        labels.append("{}<br>{}".format(title, role) if role else title)
        hovers.append(
            "{}{}<br>риск {}, {}<br>получил {}<br>отправил {}".format(
                escape(name),
                "<br>похож на магазин" if shop else "",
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
                "color": [
                    _score_color(accounts.loc[name, "level"], name in weak_accounts)
                    for name in names
                ],
            },
            customdata=[[name] for name in names],
            hovertext=hovers,
            hoverinfo="text",
            selected={"marker": {"opacity": 1}},
            unselected={"marker": {"opacity": 1}},
        )
    )
