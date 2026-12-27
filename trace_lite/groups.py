"""Группы тесно связанных счетов.

Берём только переводы с высоким риском, строим по ним граф и делим его
алгоритмом Louvain: внутри группы счета связаны чаще, чем с остальными.
По всем переводам делить бесполезно: обычные покупки связывают всех со всеми.
"""

from collections import Counter
from dataclasses import dataclass

import networkx as nx
import pandas as pd

from trace_lite.graph import scheme_roles
from trace_lite.scoring import HIGH, RULE_WEIGHTS

MIN_ACCOUNTS = 3
# Одинаковое число при каждом запуске даёт одинаковые группы.
SEED = 1


@dataclass
class Group:
    accounts: list
    transfers: pd.DataFrame
    amount: float
    rules: list  # правила группы, сильные сначала
    roles: dict


def find_groups(scored, findings):
    risky = scored[scored["risk_score"] >= HIGH]
    links = Counter(zip(risky["sender_account"], risky["receiver_account"]))
    graph = nx.Graph()
    for (sender, receiver), count in sorted(links.items()):
        known = graph.get_edge_data(sender, receiver, {"weight": 0})["weight"]
        graph.add_edge(sender, receiver, weight=known + count)
    if graph.number_of_edges() == 0:
        return []

    groups = []
    for members in nx.community.louvain_communities(graph, weight="weight", seed=SEED):
        if len(members) < MIN_ACCOUNTS:
            continue
        inside = risky["sender_account"].isin(members)
        inside &= risky["receiver_account"].isin(members)
        transfers = risky[inside].sort_values(["timestamp", "transaction_id"])
        rules, roles = _describe(set(transfers["transaction_id"]), findings)
        groups.append(
            Group(
                accounts=sorted(members),
                transfers=transfers,
                amount=transfers["amount"].sum(),
                rules=rules,
                roles=roles,
            )
        )
    return sorted(groups, key=lambda group: group.amount, reverse=True)


def _describe(ids, findings):
    """Главное правило каждой операции группы и роли счетов."""
    strongest = {}
    roles = {}
    ordered = sorted(findings, key=lambda item: RULE_WEIGHTS[item.rule], reverse=True)
    for finding in ordered:
        common = ids & set(finding.reasons)
        if not common:
            continue
        for transaction_id in common:
            strongest.setdefault(transaction_id, finding.rule)
        for account, role in scheme_roles(finding).items():
            roles.setdefault(account, role)
    rules = sorted(
        set(strongest.values()), key=lambda rule: (-RULE_WEIGHTS[rule], rule)
    )
    return rules, roles
