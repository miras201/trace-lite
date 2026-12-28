"""Граф связей: счета как узлы, переводы как стрелки.

Здесь только расчёты: кто с кем связан, какая у кого роль и где стоит узел.
Рисует граф модуль graph_figure.py.
"""

from collections import defaultdict
from math import cos, pi, sin

import networkx as nx

from trace_lite.rules import SHOP_SENDERS
from trace_lite.scoring import weight_of

MAX_NEIGHBOURS = 30
PER_ROW = 10
ROW_HEIGHT = 150
# Большая группа с кругом внутри рисуется слева направо, а не кольцом.
MAX_CIRCLE = 6
STACK_HEIGHT = 95
TIGHT_STACK_HEIGHT = 72
# Сколько места нужно узлу большой группы вместе с подписью: по ширине и высоте.
NODE_ROOM = (0.9, 150)
SIDEWAYS = 0.5
SPREAD_STEPS = 200


def build_network(transactions):
    """Все переводы одной пары счетов в одну сторону складываются в стрелку."""
    network = nx.DiGraph()
    for row in transactions.itertuples(index=False):
        sender, receiver = row.sender_account, row.receiver_account
        if not network.has_edge(sender, receiver):
            network.add_edge(sender, receiver, amount=0, transfers=[])
        edge = network.edges[sender, receiver]
        edge["amount"] += row.amount
        edge["transfers"].append(row)
    return network


def looks_like_shop(network, account):
    return (
        network.in_degree(account) >= SHOP_SENDERS and network.out_degree(account) == 0
    )


def account_schemes(findings, transactions, account):
    """Находки, где счёт участвует или хотя бы провёл операцию, сильные сверху."""
    own = transactions[
        (transactions["sender_account"] == account)
        | (transactions["receiver_account"] == account)
    ]
    own_ids = set(own["transaction_id"])
    chosen = [
        finding
        for finding in findings
        if account in finding.accounts or own_ids & set(finding.reasons)
    ]
    return sorted(
        chosen,
        key=lambda finding: (
            account in finding.accounts,
            weight_of(finding),
            len(finding.reasons),
        ),
        reverse=True,
    )


def scheme_roles(finding):
    """Роль счёта в схеме словами, которые показываются под узлом."""
    accounts = finding.accounts
    roles = {}
    if finding.rule in ("chain", "split_merge"):
        for account in accounts[1:-1]:
            roles[account] = "посредник"
        first = "начало цепочки"
        last = "конец цепочки"
        if finding.rule == "split_merge":
            first = "разделил деньги"
            last = "собрал деньги"
        roles[accounts[0]] = first
        roles[accounts[-1]] = last
    elif finding.rule == "cycle":
        roles = {account: "участник круга" for account in accounts}
        roles[accounts[0]] = "начало и конец круга"
    elif finding.rule == "collector":
        roles = {account: "получил собранное" for account in accounts[1:]}
        roles[accounts[0]] = "сборщик"
    elif finding.rule == "transit":
        roles[accounts[0]] = "транзитный счёт"
    elif finding.rule == "night_series":
        roles[accounts[0]] = "ночная серия"
    elif finding.rule == "below_limit":
        roles = {account: "получает части" for account in accounts[1:]}
        roles[accounts[0]] = "дробит сумму"
    elif finding.rule == "fan_out":
        roles[accounts[0]] = "раздал деньги"
    return roles


def neighbours(network, account, steps, scores, limit=MAX_NEIGHBOURS):
    """Соседи на 1-2 шага: сначала рискованные, потом с крупными суммами.

    Через счета, похожие на магазин, дальше не идём: у них десятки случайных
    покупателей, которые закрыли бы собой важное.
    Возвращает соседей с расстоянием и число тех, кто не поместился.
    """
    distance = {account: 0}
    frontier = [account]
    for step in range(1, steps + 1):
        following = []
        for current in frontier:
            if current != account and looks_like_shop(network, current):
                continue
            for other in nx.all_neighbors(network, current):
                if other not in distance:
                    distance[other] = step
                    following.append(other)
        frontier = following
    del distance[account]

    def importance(other):
        return (-distance[other], scores[other], _turnover(network, other), other)

    ordered = sorted(distance, key=importance, reverse=True)
    shown = {other: distance[other] for other in ordered[:limit]}
    return shown, len(ordered) - len(shown)


def place_scheme(transfers, account):
    """Схема идёт слева направо по ходу денег, круг рисуется кругом."""
    flow = nx.DiGraph()
    flow.add_node(account)
    for row in transfers:
        flow.add_edge(row.sender_account, row.receiver_account)

    if not nx.is_directed_acyclic_graph(flow):
        if len(flow) <= MAX_CIRCLE:
            return _place_circle(transfers, flow)
        flow = _without_returns(transfers, account)

    positions = {}
    for column, layer in enumerate(nx.topological_generations(flow)):
        members = sorted(layer)
        middle = (len(members) - 1) / 2
        height = STACK_HEIGHT if len(members) <= 6 else TIGHT_STACK_HEIGHT
        for number, member in enumerate(members):
            positions[member] = (column * 1.6, (middle - number) * height)
    return positions


def place_group(transfers, account):
    """Группа из нескольких схем: связанные счета рядом, остальные дальше.

    Одна схема остаётся слева направо, так её проще читать.
    """
    links = nx.Graph()
    for row in transfers:
        if row.sender_account != row.receiver_account:
            links.add_edge(row.sender_account, row.receiver_account)
    hubs = sum(1 for _, degree in links.degree() if degree > 2)
    if len(links) <= MAX_CIRCLE or hubs < 2:
        return place_scheme(transfers, account)
    # Начальное место по дальности связей, потом силы расправляют узлы.
    start = nx.circular_layout(sorted(links))
    places = nx.spring_layout(links, pos=start, k=1.8, iterations=400, seed=1)
    width = 0.55 * len(links) ** 0.5
    return _spread(
        {
            name: (float(x) * width * 1.5, float(y) * 115 * len(links) ** 0.5)
            for name, (x, y) in places.items()
        }
    )


def _spread(places):
    """Раздвигает соседние узлы, чтобы между ними поместились номер счёта и сумма."""
    names = sorted(places)
    points = {name: list(places[name]) for name in names}
    for _ in range(SPREAD_STEPS):
        moved = False
        for number, one in enumerate(names):
            for other in names[number + 1 :]:
                gaps = [points[other][axis] - points[one][axis] for axis in (0, 1)]
                lack = [1 - abs(gap) / size for gap, size in zip(gaps, NODE_ROOM)]
                if min(lack) <= 0.001:
                    continue
                # Чаще двигаем вбок: по ширине места на экране больше.
                axis = 0 if lack[0] * SIDEWAYS < lack[1] else 1
                step = lack[axis] * NODE_ROOM[axis] / 2 * (1 if gaps[axis] >= 0 else -1)
                points[one][axis] -= step
                points[other][axis] += step
                moved = True
        if not moved:
            break
    return {name: tuple(point) for name, point in points.items()}


def place_neighbours(network, account, positions, near):
    """Сверху те, кто прислал деньги, снизу те, кому их отправили."""
    top = max(y for _, y in positions.values())
    bottom = min(y for _, y in positions.values())
    centre = sum(x for x, _ in positions.values()) / len(positions)

    groups = defaultdict(list)
    side = {}
    # Сначала ближние: дальние встают на ту же сторону, что и их сосед.
    for other in sorted(near, key=lambda item: (near[item], item)):
        if near[other] == 1:
            incoming = _amount(network, other, account)
            outgoing = _amount(network, account, other)
            side[other] = 1 if incoming >= outgoing else -1
        else:
            linked = [
                item for item in nx.all_neighbors(network, other) if near.get(item) == 1
            ]
            side[other] = side.get(linked[0], -1) if linked else -1
        if other not in positions:
            groups[(side[other], near[other])].append(other)

    placed = dict(positions)
    rows_used = {1: 0, -1: 0}
    for direction, step in sorted(groups, key=lambda key: key[1]):
        members = groups[(direction, step)]
        for start in range(0, len(members), PER_ROW):
            row = members[start : start + PER_ROW]
            rows_used[direction] += 1
            edge = top if direction == 1 else bottom
            y = edge + direction * ROW_HEIGHT * rows_used[direction]
            for number, other in enumerate(row):
                placed[other] = (centre + (number - (len(row) - 1) / 2) * 0.8, y)
    return placed


def _without_returns(transfers, account):
    """Переводы по порядку времени без тех, что возвращают деньги назад."""
    flow = nx.DiGraph()
    flow.add_node(account)
    for row in transfers:
        sender, receiver = row.sender_account, row.receiver_account
        flow.add_nodes_from([sender, receiver])
        if not nx.has_path(flow, receiver, sender):
            flow.add_edge(sender, receiver)
    return flow


def _place_circle(transfers, flow):
    order = []
    for row in transfers:
        for member in (row.sender_account, row.receiver_account):
            if member not in order:
                order.append(member)
    order.extend(member for member in flow if member not in order)
    positions = {}
    for number, member in enumerate(order):
        angle = pi - 2 * pi * number / len(order)
        positions[member] = (1.6 * cos(angle), 170 * sin(angle))
    return positions


def _amount(network, sender, receiver):
    if network.has_edge(sender, receiver):
        return network.edges[sender, receiver]["amount"]
    return 0


def _turnover(network, account):
    return network.in_degree(account, "amount") + network.out_degree(account, "amount")
