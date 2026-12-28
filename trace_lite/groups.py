"""Группы связанных схем.

Группа: находки, у которых есть общий участник или общая операция. Для этого
строим граф находок и берём его связные части (connected components).

Слабая связь: участник одной схемы в другой только заплатил или получил
деньги. Такое бывает и случайно, поэтому чужую схему показываем рядом
бледно, но к группе не присоединяем.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass

import networkx as nx
import pandas as pd

from trace_lite.graph import scheme_roles
from trace_lite.money import Money, trace_money
from trace_lite.scoring import HIGH, weight_of
from trace_lite.story import tell

MIN_ACCOUNTS = 3


@dataclass
class Group:
    accounts: list  # счета основной схемы
    weak_accounts: list  # счета, которые есть только в слабо связанных
    transfers: pd.DataFrame
    weak_ids: set  # операции слабо связанных схем
    amount: float  # сколько денег вошло в основную схему
    roles: dict  # подписи на графе, вместе со слабо связанными схемами
    core_roles: dict  # роли только в основной схеме
    story: list
    weak_story: list
    centre: str
    centre_reason: str
    end: str  # где осели деньги, пусто, если они никуда не осели
    schemes: list  # главные находки по порядку времени, без слабо связанных
    money: Money  # где деньги основной схемы сейчас

    @property
    def core_ids(self):
        """Операции основной схемы, без слабо связанных."""
        return set(self.transfers["transaction_id"]) - self.weak_ids

    def role_of(self, account):
        """Роль одной строкой. Кто только заплатил, может оказаться жертвой."""
        if account in self.core_roles:
            return self.core_roles[account]
        core = self.transfers[~self.transfers["transaction_id"].isin(self.weak_ids)]
        if account not in set(core["receiver_account"]):
            return "только отправил"
        if account not in set(core["sender_account"]):
            return "только получил"
        return "участник"


def find_groups(scored, findings):
    risky = scored[scored["risk_score"] >= HIGH]
    risky_ids = set(risky["transaction_id"])
    by_id = {row.transaction_id: row for row in scored.itertuples(index=False)}
    schemes = [item for item in findings if risky_ids & set(item.reasons)]

    groups = []
    for core in _connected(schemes):
        group = _build_group(core, schemes, risky, by_id, scored)
        if len(group.accounts) >= MIN_ACCOUNTS:
            groups.append(group)
    return sorted(groups, key=lambda group: group.amount, reverse=True)


def entered_amount(rows):
    """Сколько денег вошло снаружи: пересланное дальше второй раз не считается."""
    balance = defaultdict(float)
    entered = 0
    for row in rows:
        own = min(balance[row.sender_account], row.amount)
        entered += row.amount - own
        balance[row.sender_account] -= own
        balance[row.receiver_account] += row.amount
    return entered


def _connected(schemes):
    """Делит находки на части с общими участниками или операциями."""
    graph = nx.Graph()
    first_with = {}
    for number, scheme in enumerate(schemes):
        graph.add_node(number)
        marks = [("account", name) for name in scheme.accounts]
        marks += [("transfer", name) for name in scheme.reasons]
        for mark in marks:
            graph.add_edge(number, first_with.setdefault(mark, number))
    return [
        [schemes[number] for number in sorted(part)]
        for part in nx.connected_components(graph)
    ]


def _build_group(core, schemes, risky, by_id, scored):
    core_ids = set()
    members = set()
    for scheme in core:
        core_ids |= set(scheme.reasons)
        members |= set(scheme.accounts)
    rows = _rows(core_ids & set(risky["transaction_id"]), by_id)
    core_ids = {row.transaction_id for row in rows}
    accounts = _accounts(rows)

    weak = []
    for scheme in schemes:
        if core_ids & set(scheme.reasons) or scheme in core:
            continue
        # Общий счёт должен быть участником хотя бы одной из двух схем.
        paid = _accounts(_rows(scheme.reasons, by_id))
        if members & paid or accounts & set(scheme.accounts):
            weak.append(scheme)
    told, story = _tell_all(core, core_ids, by_id)
    told_weak, weak_story = _tell_all(
        weak, {name for scheme in weak for name in scheme.reasons}, by_id
    )
    weak_ids = {name for scheme in told_weak for name in scheme.reasons}
    transfers = risky[risky["transaction_id"].isin(core_ids | weak_ids)]
    transfers = transfers.sort_values(["timestamp", "transaction_id"])
    shown = set(transfers["sender_account"]) | set(transfers["receiver_account"])

    core_roles = _roles(core)
    roles = {**_roles(told_weak), **core_roles}
    centre, centre_reason = _centre(rows)
    return Group(
        accounts=sorted(accounts),
        weak_accounts=sorted(shown - accounts),
        transfers=transfers,
        weak_ids=set(transfers["transaction_id"]) - core_ids,
        amount=entered_amount(rows),
        roles=roles,
        core_roles=core_roles,
        story=story,
        weak_story=weak_story,
        centre=centre,
        centre_reason=centre_reason,
        end=_end(rows),
        schemes=sorted(told, key=lambda item: _rows(item.reasons, by_id)[0].timestamp),
        money=trace_money(scored, core_ids),
    )


def _rows(ids, by_id):
    return sorted(
        (by_id[name] for name in ids),
        key=lambda row: (row.timestamp, row.transaction_id),
    )


def _accounts(rows):
    return {row.sender_account for row in rows} | {row.receiver_account for row in rows}


def _roles(schemes):
    """Если ролей несколько, важнее та, что из более сильной схемы."""
    roles = {}
    for scheme in _strong_first(schemes):
        for account, role in scheme_roles(scheme).items():
            roles.setdefault(account, role)
    return roles


def _strong_first(findings):
    """При равном весе важнее та схема, которая объясняет больше операций."""
    return sorted(
        findings,
        key=lambda item: (weight_of(item), len(item.reasons)),
        reverse=True,
    )


def _tell_all(findings, ids, by_id):
    """Рассказываем о сильных находках, пока не названы все операции."""
    left = set(ids)
    told = []
    for finding in _strong_first(findings):
        if left & set(finding.reasons):
            told.append(finding)
            left -= set(finding.reasons)

    lines = []
    for finding in told:
        rows = _rows(finding.reasons, by_id)
        lines.append((rows[0].timestamp, tell(finding, rows)))
    return told, [line for _, line in sorted(lines)]


def _centre(rows):
    """Счёт с наибольшим числом связей, при равенстве с большим оборотом."""
    partners = defaultdict(set)
    turnover = Counter()
    for row in rows:
        partners[row.sender_account].add(row.receiver_account)
        partners[row.receiver_account].add(row.sender_account)
        turnover[row.sender_account] += row.amount
        turnover[row.receiver_account] += row.amount
    best = max(
        sorted(partners), key=lambda name: (len(partners[name]), turnover[name])
    )
    same = [name for name in partners if len(partners[name]) == len(partners[best])]
    if len(same) == 1:
        return best, "больше всего связей в группе"
    return best, "через него прошло больше всего денег"


def _end(rows):
    """Счёт, где осталась хотя бы половина вошедших денег."""
    left = Counter()
    for row in rows:
        left[row.receiver_account] += row.amount
        left[row.sender_account] -= row.amount
    account = max(sorted(left), key=left.get)
    if left[account] < 0.5 * entered_amount(rows):
        return ""
    return account
