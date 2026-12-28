"""Рисунок графа связей на Plotly."""

from collections import Counter
from html import escape

import plotly.graph_objects as go

from trace_lite.graph import looks_like_shop
from trace_lite.links import visible_links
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
# Место для подписей сверху и снизу от крайних узлов.
SPACE_ABOVE = 90
SPACE_BELOW = 130
MIN_HEIGHT = 300
# Такая картинка помещается на экран ноутбука без прокрутки.
SCREEN_HEIGHT = 620
MAX_HEIGHT = 900
SMALLEST_FIT = 0.6
# Больше подписей на серых стрелках сливаются.
MAX_LINK_LABELS = 10
LABEL_SIZE = 13
# Мельче этого текст на ноутбуке уже не прочитать.
SMALLEST_TEXT = 11
# Ширины рисунка сервер не знает. Для расстановки подписей берём обычный ноутбук.
USUAL_WIDTH = 1150
TALL_COLUMN = 6
# Места подписи на стрелке: сначала середина, потом дальше от неё.
SHARES = (0.5, 0.42, 0.58, 0.35, 0.65, 0.28, 0.72)


class Canvas:
    """Переводит места узлов в пиксели и помнит, что уже занято."""

    def __init__(self, positions, account, scale):
        height = max(_full_height(positions) * scale, MIN_HEIGHT)
        if scale > 1:
            height = min(height, max(MAX_HEIGHT, _full_height(positions)))
        self.height = int(height)
        self.scale = scale
        self.x_range, self.y_range = _ranges(positions, account, scale, height)
        self.taken = []

    def pixels(self, point):
        (left, right), (bottom, top) = self.x_range, self.y_range
        return (
            (point[0] - left) / (right - left) * USUAL_WIDTH,
            (top - point[1]) / (top - bottom) * self.height,
        )

    def text_size(self, size=LABEL_SIZE):
        return max(size * self.scale, min(size, SMALLEST_TEXT))

    def box(self, point, text, size, down=0):
        """Прямоугольник вокруг текста, down: на сколько пикселей он ниже точки."""
        lines = text.replace("<b>", "").replace("</b>", "").split("<br>")
        half_width = max(len(line) for line in lines) * size * 0.3 + 3
        half_height = len(lines) * size * 0.65 + 2
        x, y = self.pixels(point)
        return x - half_width, y + down - half_height, x + half_width, y + down + half_height

    def overlap(self, box):
        """Сколько уже занятого места закроет прямоугольник."""
        total = 0
        for other in self.taken:
            width = min(box[2], other[2]) - max(box[0], other[0])
            height = min(box[3], other[3]) - max(box[1], other[1])
            if width > 0 and height > 0:
                total += width * height
        return total

    def best_share(self, start, end, text, size, shares=SHARES):
        """Место на стрелке, где подпись закроет меньше всего."""

        def cost(share):
            return self.overlap(self.box(_between(start, end, share), text, size))

        share = min(shares, key=cost)
        self.taken.append(self.box(_between(start, end, share), text, size))
        return share


def _between(start, end, share):
    return tuple(a + (b - a) * share for a, b in zip(start, end))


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
    canvas = Canvas(positions, account, scale)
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
    pairs = {pair: rows for pair, rows in pairs.items() if pair[0] != pair[1]}
    _add_other_links(figure, positions, hints, scale)
    first_arrow = len(figure.layout.annotations)
    for (sender, receiver), transfers in pairs.items():
        weak = all(row.transaction_id in weak_ids for row in transfers)
        color, width = (WEAK_LINE, 1.8) if weak else (SCHEME_LINE, 3)
        _add_arrow(figure, positions, sender, receiver, color, width, scale)
    # Номера счетов лежат поверх стрелок, а суммы встают туда, где свободно.
    first_name = len(figure.layout.annotations)
    _add_names(figure, canvas, positions, account, in_scheme, roles)
    first_label = len(figure.layout.annotations)
    for (sender, receiver), transfers in pairs.items():
        _add_label(
            figure, canvas, positions, sender, receiver, transfers, in_scheme, show_time
        )
    if len(hints) <= MAX_LINK_LABELS:
        _add_link_labels(figure, canvas, positions, hints)
    _add_edge_hints(figure, positions, hints)
    _add_nodes(
        figure,
        network,
        positions,
        account,
        in_scheme,
        accounts,
        weak_accounts,
        scale,
    )

    figure.update_layout(
        height=canvas.height,
        meta=_money_path(pairs, positions, first_arrow, first_name, first_label),
        margin={"l": 10, "r": 10, "t": 10, "b": 10},
        plot_bgcolor="white",
        paper_bgcolor="white",
        showlegend=False,
        dragmode="pan",
        clickmode="event+select",
        font={"color": TEXT, "size": 14},
        hoverlabel={"font": {"size": 14}},
        xaxis={"visible": False, "range": canvas.x_range},
        yaxis={"visible": False, "range": canvas.y_range},
    )
    return figure


def _money_path(pairs, positions, first_arrow, first_name, first_label):
    """Порядок переводов для показа в браузере, его читает motion.py.

    У Plotly нет имён у подписей и стрелок, поэтому передаём их номера.
    """
    names = list(positions)
    steps = []
    for number, ((sender, receiver), transfers) in enumerate(pairs.items()):
        first = min(transfers, key=lambda row: row.timestamp)
        amount = format_money(sum(row.amount for row in transfers))
        if len(transfers) > 1:
            amount += ", переводов {}".format(len(transfers))
        text = "{}, {} → {}, {}".format(
            first.timestamp.strftime("%d.%m %H:%M"), sender, receiver, amount
        )
        steps.append(
            {
                "time": first.timestamp.isoformat(),
                "text": text,
                "arrow": first_arrow + number,
                "label": first_label + number,
                "from": names.index(sender),
                "to": names.index(receiver),
            }
        )
    steps.sort(key=lambda step: step["time"])
    return {"steps": steps, "nodes": [first_name + place for place in range(len(names))]}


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
    # Уменьшаем только высоту: по ширине картинка всегда занимает весь экран.
    x_half = (right - left) / max(scale, 1) / 2
    y_half = height / scale / 2
    return [x_centre - x_half, x_centre + x_half], [y_centre - y_half, y_centre + y_half]


def _add_arrow(
    figure, positions, sender, receiver, color, width, scale, gap=NODE_SIZE / 2 + 2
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
        arrowwidth=max(1, width * scale),
        arrowcolor=color,
        standoff=(NODE_SIZE / 2 + 2) * scale,
        startstandoff=gap * scale,
    )


def _add_other_links(figure, positions, links, scale):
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
        _add_arrow(figure, near_end, sender, receiver, OTHER_LINE, 1.2, scale, 0)
    figure.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="lines",
            line={"color": OTHER_LINE, "width": 1.2},
            hoverinfo="skip",
        )
    )


def _add_names(figure, canvas, positions, account, in_scheme, roles):
    """Номер счёта и его роль под узлом."""
    size = canvas.text_size()
    for name, point in positions.items():
        half = (NODE_SIZE if name in in_scheme else SMALL_NODE_SIZE) / 2 * canvas.scale
        x, y = canvas.pixels(point)
        canvas.taken.append((x - half, y - half, x + half, y + half))
        text = "<b>{}</b>".format(escape(name)) if name == account else escape(name)
        if roles.get(name):
            text += "<br>" + roles[name]
        down = half + (text.count("<br>") + 1) * size * 0.65 + 4
        canvas.taken.append(canvas.box(point, text, size, down))
        _add_text(figure, point, text, size, TEXT, down)


def _add_text(figure, point, text, size, color, down=0):
    figure.add_annotation(
        x=point[0],
        y=point[1],
        yshift=-down,
        text=text,
        showarrow=False,
        bgcolor="rgba(255, 255, 255, 0.85)",
        borderpad=1,
        font={"size": size, "color": color},
    )


def _add_label(
    figure, canvas, positions, sender, receiver, transfers, in_scheme, show_time
):
    start, end = positions[sender], positions[receiver]
    amount = format_money(sum(row.amount for row in transfers))
    if not show_time:
        text = amount
    elif len(transfers) == 1:
        text = "{}<br>{}".format(amount, transfers[0].timestamp.strftime("%d.%m %H:%M"))
    else:
        text = "{}<br>переводов: {}".format(amount, len(transfers))
    size = canvas.text_size()
    if len({positions[name][1] for name in in_scheme}) == 1:
        # Цепочка в один ряд: подпись стоит выше узлов и в узком окне ничего не закроет.
        up = NODE_SIZE / 2 * canvas.scale + (text.count("<br>") + 1) * size * 0.65
        _add_text(figure, _between(start, end, 0.5), text, size, SCHEME_LINE, -up)
        return
    # В высоком столбце стрелки сходятся близко. Подпись ставим ближе к нему: там
    # они ещё далеко друг от друга и суммы не сливаются.
    column = Counter(positions[name][0] for name in in_scheme)
    shares = SHARES
    if column[start[0]] > TALL_COLUMN and column[start[0]] > column[end[0]]:
        shares = (0.3,)
    elif column[end[0]] > TALL_COLUMN and column[start[0]] < column[end[0]]:
        shares = (0.7,)
    share = canvas.best_share(start, end, text, size, shares)
    _add_text(figure, _between(start, end, share), text, size, SCHEME_LINE)


def _add_link_labels(figure, canvas, positions, links):
    """Суммы обычных переводов, когда их немного."""
    size = canvas.text_size(12)
    for sender, receiver, edge in links:
        start, end = positions[sender], positions[receiver]
        text = format_money(edge["amount"])
        share = canvas.best_share(start, end, text, size)
        _add_text(figure, _between(start, end, share), text, size, "#64748B")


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
    figure, network, positions, account, in_scheme, accounts, weak_accounts, scale
):
    names = list(positions)
    sizes, colors, borders, widths, symbols, scores, hovers = [[] for _ in range(7)]
    for name in names:
        row = accounts.loc[name]
        shop = looks_like_shop(network, name)
        sizes.append((NODE_SIZE if name in in_scheme else SMALL_NODE_SIZE) * scale)
        fill = WEAK_FILL if name in weak_accounts else LEVEL_FILL
        colors.append(fill[row["level"]])
        borders.append("#111827" if name == account else "white")
        widths.append(4 if name == account else 1)
        symbols.append("square" if shop else "circle")
        scores.append(str(row["risk_score"]))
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
                "size": max(14 * scale, 10),
                "color": [TEXT if name in weak_accounts else "white" for name in names],
            },
            customdata=[[name] for name in names],
            hovertext=hovers,
            hoverinfo="text",
            selected={"marker": {"opacity": 1}},
            unselected={"marker": {"opacity": 1}},
        )
    )
