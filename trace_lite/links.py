"""Объясняет словами, как другие рискованные счета связаны с выбранной схемой.

Красная стрелка на графе значит, что перевод входит в схему. Серая значит
обычный перевод, и сама по себе она ничего не доказывает. Поэтому для каждого
рискованного счёта рядом говорим, крепкая это связь или случайная.
"""

from dataclasses import dataclass

import networkx as nx

from trace_lite.graph import looks_like_shop
from trace_lite.scoring import HIGH
from trace_lite.text import format_money

STRONG = "Крепкая связь"
RISKY = "Под вопросом"
CASUAL = "Скорее случайно"
MEANING = {
    STRONG: "схемы в одной группе, у них есть общий участник",
    RISKY: "по пути есть подозрительный перевод, но общей схемы у счетов нет",
    CASUAL: "риск у него из-за других операций, а здесь только обычные переводы",
}


@dataclass
class Link:
    account: str
    risk: int
    strength: str  # STRONG, RISKY или CASUAL
    path: list  # переводы, по которым счёт связан со схемой


def visible_links(network, shown, account, near):
    """Стрелки только по шагам от выбранного счёта, иначе будет паутина."""
    steps = {account: 0, **near}
    return [
        (sender, receiver, edge)
        for sender, receiver, edge in network.edges(data=True)
        if sender in shown
        and receiver in shown
        and sender in steps
        and receiver in steps
        and abs(steps[sender] - steps[receiver]) == 1
    ]


def keep_important(network, account, near, scheme_accounts, accounts):
    """Рискованные соседи и те, через кого они связаны со схемой."""
    routes = _routes(network, account, near, scheme_accounts)
    kept = set()
    for other in near:
        if accounts.loc[other, "level"] != "низкий" and other in routes:
            kept.update(routes[other])
    return {name: step for name, step in near.items() if name in kept}


def find_links(network, account, near, scheme_accounts, accounts, scores, groups):
    """scores: оценка каждой операции по её номеру."""
    routes = _routes(network, account, near, scheme_accounts)
    links = []
    for other in near:
        risk = accounts.loc[other, "risk_score"]
        if other in scheme_accounts or risk < HIGH or other not in routes:
            continue
        route = routes[other]
        path = []
        for pair in zip(route, route[1:]):
            for sender, receiver in (pair, pair[::-1]):
                if network.has_edge(sender, receiver):
                    path.append((sender, receiver, network.edges[sender, receiver]))
        strength = _strength(other, path, scheme_accounts, scores, groups)
        links.append(Link(other, int(risk), strength, path))
    order = list(MEANING)
    return sorted(
        links,
        key=lambda link: (order.index(link.strength), -link.risk, link.account),
    )


def _strength(other, path, scheme_accounts, scores, groups):
    for group in groups:
        members = set(group.accounts)
        if other in members and members & scheme_accounts:
            return STRONG
    for _, _, edge in path:
        if any(scores[row.transaction_id] >= HIGH for row in edge["transfers"]):
            return RISKY
    return CASUAL


def _routes(network, account, near, scheme_accounts):
    """Кратчайший путь от схемы до каждого соседа, но не через магазины."""
    shown = {account, *near}
    links = nx.Graph()
    links.add_node(account)
    for sender, receiver, _ in visible_links(network, shown, account, near):
        links.add_edge(sender, receiver)
    for name in shown & set(links):
        if name != account and looks_like_shop(network, name):
            # Один сосед вместо всех: магазин станет концом пути, а не серединой.
            for extra in sorted(links.neighbors(name))[1:]:
                links.remove_edge(name, extra)
    routes = {}
    for name, route in nx.single_source_shortest_path(links, account).items():
        last = max(
            (place for place, item in enumerate(route) if item in scheme_accounts),
            default=0,
        )
        routes[name] = route[last:]
    return routes


def link_text(link):
    steps = "; ".join(
        "{} → {} {}".format(sender, receiver, format_money(edge["amount"]))
        for sender, receiver, edge in link.path
    )
    return "**{}**, риск {}. **{}:** {}. {}".format(
        link.account, link.risk, link.strength, MEANING[link.strength], steps
    )
