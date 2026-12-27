"""Правила поиска подозрительных схем.

Каждое правило получает Ledger и возвращает список Finding.
Finding хранит причину для каждой операции, чтобы аналитик видел, почему
она попала в список. Номеров счетов в правилах нет: они работают на любом
файле с такими же колонками.

«Крупная» сумма считается относительно самого файла (кратно медиане),
а не задаётся в тенге.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import timedelta
from statistics import median

from trace_lite.cities import shortest_trip
from trace_lite.loader import NOT_SPECIFIED
from trace_lite.text import format_duration, format_money, plural

# Во сколько раз сумма выше обычной для счёта.
UNUSUAL_RATIO = 10
# Если у счёта меньше операций, сравниваем с обычной суммой по файлу.
MIN_HISTORY = 3
# Счёт похож на магазин: много разных отправителей, сам ничего не отправляет.
SHOP_SENDERS = 10
# Мелкие суммы часто совпадают случайно, поэтому переводы ниже
# пяти медиан файла не считаются пересылкой.
LARGE_RATIO = 5

NIGHT_END_HOUR = 6
NIGHT_SERIES_COUNT = 3
NIGHT_SERIES_WINDOW = timedelta(minutes=30)

# Посредник оставляет себе небольшую долю, остальное отправляет дальше.
PASS_SHARE = 0.9
TRANSIT_WINDOW = timedelta(hours=1)
HOP_WINDOW = timedelta(hours=6)
CHAIN_MIN_TRANSFERS = 3

COLLECTOR_SENDERS = 5
COLLECTOR_WINDOW = timedelta(hours=48)
COLLECTOR_SHARE = 0.8

ROUND_LIMITS = [50000, 100000, 200000, 300000, 500000, 1000000]
BELOW_LIMIT_SHARE = 0.98
SPLIT_COUNT = 3
SPLIT_WINDOW = timedelta(hours=24)

NEW_ACCOUNT_DAYS = 30
NEW_ACCOUNT_WINDOW = timedelta(hours=24)

# Карту или банкомат нельзя использовать в двух городах сразу.
# Перевод с телефона можно сделать откуда угодно, поэтому он не учитывается.
PHYSICAL_CHANNELS = {"card", "atm"}

# Насколько точно операции совпали со схемой, от этого зависит вес.
EXACT = "точно"
SIMILAR = "похоже"  # схема растянута или замаскирована
PEACEFUL = "есть мирное объяснение"

RULE_NAMES = {
    "unusual_amount": "Необычно крупная сумма новому получателю",
    "large_familiar": "Крупная сумма, но похоже на обычную жизнь",
    "night_series": "Ночная серия переводов",
    "transit": "Транзитный счёт",
    "chain": "Цепочка посредников",
    "collector": "Счёт-сборщик",
    "below_limit": "Суммы чуть ниже порога",
    "new_account": "Новый счёт с крупными суммами",
    "cycle": "Деньги вернулись по кругу",
    "two_cities": "Карта в двух городах",
    "split_merge": "Разделили и собрали снова",
    "fan_out": "Получил и раздал разным людям",
}


@dataclass
class Finding:
    rule: str
    accounts: list
    reasons: dict  # номер операции -> причина простыми словами
    summary: str = ""  # причина для счёта, если она звучит иначе
    match: str = EXACT

    def account_reason(self):
        return self.summary or next(iter(self.reasons.values()))


class Ledger:
    """Операции в порядке времени и быстрый доступ к ним по счёту."""

    def __init__(self, transactions):
        self.rows = list(transactions.itertuples(index=False))
        self.sent = defaultdict(list)
        self.received = defaultdict(list)
        for row in self.rows:
            self.sent[row.sender_account].append(row)
            self.received[row.receiver_account].append(row)
        self.typical_amount = median(row.amount for row in self.rows)
        self.large_amount = self.typical_amount * LARGE_RATIO

    def looks_like_shop(self, account):
        senders = {row.sender_account for row in self.received.get(account, [])}
        return len(senders) >= SHOP_SENDERS and account not in self.sent

    def sent_after(self, account, moment, window):
        return [
            row
            for row in self.sent.get(account, [])
            if moment < row.timestamp <= moment + window
        ]

    def received_before(self, account, moment, window):
        return [
            row
            for row in self.received.get(account, [])
            if moment - window <= row.timestamp < moment
        ]


def find_unusual_amounts(ledger):
    """Крупная для счёта сумма. Если есть мирное объяснение, правило слабее.

    Мирные объяснения: получатель похож на магазин, получатель уже знаком
    или у счёта нет других операций, чтобы судить о его привычках.
    """
    findings = []
    for account, rows in ledger.sent.items():
        for position, row in enumerate(rows):
            others = [other.amount for other in rows[:position] + rows[position + 1 :]]
            if len(others) >= MIN_HISTORY:
                usual = median(others)
                base = "обычной для этого счёта"
            else:
                usual = ledger.typical_amount
                base = "обычной по файлу, своей истории у счёта мало"
            needed = max(usual, ledger.typical_amount) * UNUSUAL_RATIO
            if row.amount >= needed:
                times = round(row.amount / usual)
                reason = "сумма {} в {} {} выше {} ({})".format(
                    format_money(row.amount),
                    times,
                    plural(times, "раз", "раза", "раз"),
                    base,
                    format_money(usual),
                )
                known = {other.receiver_account for other in rows[:position]}
                if not others:
                    rule = "large_familiar"
                elif ledger.looks_like_shop(row.receiver_account):
                    rule = "large_familiar"
                    reason += ", получатель похож на магазин"
                elif row.receiver_account in known:
                    rule = "large_familiar"
                    reason += ", но получатель уже знаком"
                elif _spent_in_shop(ledger, _passed_on(ledger, row, HOP_WINDOW)):
                    rule = "large_familiar"
                    reason += ", но получатель потратил их в магазине"
                else:
                    rule = "unusual_amount"
                    reason += ", получатель новый"
                findings.append(Finding(rule, [account], {row.transaction_id: reason}))
    return findings


def find_night_series(ledger):
    findings = []
    for account, rows in ledger.sent.items():
        night = [row for row in rows if row.timestamp.hour < NIGHT_END_HOUR]
        for series in groups_within(night, NIGHT_SERIES_WINDOW):
            receivers = {row.receiver_account for row in series}
            if len(receivers) < NIGHT_SERIES_COUNT:
                continue
            match, note = EXACT, ""
            total = sum(row.amount for row in series)
            if total < ledger.large_amount or _spent_in_shop(ledger, series):
                match, note = PEACEFUL, ", но это мелкие суммы или покупки"
            duration = format_duration(series[-1].timestamp - series[0].timestamp)
            reasons = {}
            for row in series:
                reasons[row.transaction_id] = (
                    "перевод ночью в {}, один из {} подряд разным получателям за {}{}"
                ).format(row.timestamp.strftime("%H:%M"), len(series), duration, note)
            summary = "{} {} ночью подряд разным получателям за {}{}".format(
                len(series),
                plural(len(series), "перевод", "перевода", "переводов"),
                duration,
                note,
            )
            findings.append(
                Finding("night_series", [account], reasons, summary, match)
            )
    return findings


def find_transit(ledger):
    findings = []
    for incoming in ledger.rows:
        if incoming.amount < ledger.large_amount:
            continue
        outgoing = _passed_on(ledger, incoming, TRANSIT_WINDOW)
        if not outgoing:
            continue
        account = incoming.receiver_account
        total = sum(row.amount for row in outgoing)
        reason = "счёт {} получил {} и за {} отправил дальше {:.0f}%".format(
            account,
            format_money(incoming.amount),
            format_duration(outgoing[-1].timestamp - incoming.timestamp),
            100 * total / incoming.amount,
        )
        match = EXACT
        if _spent_in_shop(ledger, outgoing):
            match = PEACEFUL
            reason += ", но в магазин"
        reasons = {row.transaction_id: reason for row in [incoming] + outgoing}
        findings.append(Finding("transit", [account], reasons, match=match))
    return findings


def find_chains_and_cycles(ledger):
    next_transfer = {}
    has_previous = set()
    for row in ledger.rows:
        if row.amount < ledger.large_amount:
            continue
        for candidate in ledger.sent_after(
            row.receiver_account, row.timestamp, HOP_WINDOW
        ):
            if PASS_SHARE * row.amount <= candidate.amount <= row.amount:
                next_transfer[row.transaction_id] = candidate
                has_previous.add(candidate.transaction_id)
                break

    findings = []
    for start in ledger.rows:
        if start.transaction_id in has_previous:
            continue
        path = [start]
        visited = [start.sender_account]
        while path[-1].receiver_account not in visited:
            following = next_transfer.get(path[-1].transaction_id)
            if following is None:
                break
            visited.append(path[-1].receiver_account)
            path.append(following)
        if path[-1].receiver_account in visited:
            path = path[visited.index(path[-1].receiver_account) :]
            rule = "cycle"
        else:
            rule = "chain"
        if len(path) >= CHAIN_MIN_TRANSFERS:
            findings.append(_describe_path(rule, path))
    return findings


def find_collectors(ledger):
    """Много разных отправителей, а потом деньги уходят почти целиком.

    Одних входящих мало: так выглядит и магазин, и сбор на подарок.
    """
    findings = []
    for account, rows in ledger.sent.items():
        for outgoing in rows:
            incoming = ledger.received_before(
                account, outgoing.timestamp, COLLECTOR_WINDOW
            )
            senders = {row.sender_account for row in incoming}
            if len(senders) < COLLECTOR_SENDERS:
                continue
            total = sum(row.amount for row in incoming)
            if not COLLECTOR_SHARE * total <= outgoing.amount <= total:
                continue
            reason = (
                "счёт {} собрал {} от {} разных отправителей, "
                "потом {:.0f}% ушло одним переводом"
            ).format(
                account,
                format_money(total),
                len(senders),
                100 * outgoing.amount / total,
            )
            match = EXACT
            if _spent_in_shop(ledger, [outgoing]):
                match = PEACEFUL
                reason += ", но в магазин: похоже на общую покупку"
            reasons = {row.transaction_id: reason for row in incoming + [outgoing]}
            accounts = [account, outgoing.receiver_account]
            findings.append(Finding("collector", accounts, reasons, match=match))
    return findings


def find_below_limit(ledger):
    pairs = defaultdict(list)
    for row in ledger.rows:
        for limit in ROUND_LIMITS:
            if limit * BELOW_LIMIT_SHARE <= row.amount < limit:
                pairs[(row.sender_account, row.receiver_account, limit)].append(row)

    findings = []
    for (sender, receiver, limit), rows in pairs.items():
        for series in groups_within(rows, SPLIT_WINDOW):
            if len(series) < SPLIT_COUNT:
                continue
            match, note = EXACT, ""
            if ledger.looks_like_shop(receiver):
                match, note = PEACEFUL, ", но получатель похож на магазин"
            reasons = {}
            for row in series:
                reasons[row.transaction_id] = (
                    "{} чуть ниже порога {}, таких переводов одному получателю: {}{}"
                ).format(
                    format_money(row.amount), format_money(limit), len(series), note
                )
            summary = "{} {} {} → {} чуть ниже порога {} за сутки{}".format(
                len(series),
                plural(len(series), "перевод", "перевода", "переводов"),
                sender,
                receiver,
                format_money(limit),
                note,
            )
            findings.append(
                Finding("below_limit", [sender, receiver], reasons, summary, match)
            )
    return findings


def find_new_accounts(ledger):
    """Возраст сам по себе не причина: нужны ещё крупный приход и расход."""
    findings = []
    for row in ledger.rows:
        if row.sender_account_age_days > NEW_ACCOUNT_DAYS:
            continue
        if row.amount < ledger.large_amount:
            continue
        incoming = ledger.received_before(
            row.sender_account, row.timestamp, NEW_ACCOUNT_WINDOW
        )
        total = sum(item.amount for item in incoming)
        if total < ledger.large_amount:
            continue
        reason = "счёту {:.0f} дн., за сутки он получил {} и отправил {}".format(
            row.sender_account_age_days,
            format_money(total),
            format_money(row.amount),
        )
        findings.append(
            Finding("new_account", [row.sender_account], {row.transaction_id: reason})
        )
    return findings


def find_two_cities(ledger):
    findings = []
    for account, rows in ledger.sent.items():
        physical = [
            row
            for row in rows
            if row.channel in PHYSICAL_CHANNELS and row.city != NOT_SPECIFIED
        ]
        visits = Counter(row.city for row in rows)
        for earlier, later in zip(physical, physical[1:]):
            gap = later.timestamp - earlier.timestamp
            if earlier.city == later.city:
                continue
            if gap > shortest_trip(earlier.city, later.city):
                continue
            # Подозрительна операция в городе, где счёт бывает реже.
            if visits[earlier.city] < visits[later.city]:
                strange, usual = earlier, later
            else:
                strange, usual = later, earlier
            reason = "карта в городе {}, а с разницей в {} она была в городе {}".format(
                strange.city, format_duration(gap), usual.city
            )
            findings.append(
                Finding("two_cities", [account], {strange.transaction_id: reason})
            )
    return findings


def find_split_merge(ledger):
    """Один счёт делит деньги на несколько, а те отправляют их одному."""
    findings = []
    for source, rows in ledger.sent.items():
        branches = defaultdict(list)
        for row in rows:
            if row.amount < ledger.large_amount:
                continue
            for passed in _passed_on(ledger, row, HOP_WINDOW):
                branches[passed.receiver_account].append((row, passed))
        for target, passed_by in branches.items():
            if target != source:
                findings.extend(_describe_split(source, target, passed_by))
    return findings


def _describe_split(source, target, passed_by):
    findings = []
    for series in groups_within([row for row, _ in passed_by], HOP_WINDOW):
        series_ids = {row.transaction_id for row in series}
        middle = sorted({row.receiver_account for row in series})
        if len(middle) < 2:
            continue
        reason = "{} разделил деньги на {} {}, все они отправили их на {}".format(
            source,
            len(middle),
            plural(len(middle), "счёт", "счёта", "счетов"),
            target,
        )
        reasons = {}
        for row, passed in passed_by:
            if row.transaction_id in series_ids:
                reasons[row.transaction_id] = reason
                reasons[passed.transaction_id] = reason
        findings.append(Finding("split_merge", [source] + middle + [target], reasons))
    return findings


ALL_RULES = [
    find_unusual_amounts,
    find_night_series,
    find_transit,
    find_chains_and_cycles,
    find_collectors,
    find_below_limit,
    find_new_accounts,
    find_two_cities,
    find_split_merge,
]


def groups_within(rows, window):
    """Делит операции на группы: от первой до последней не больше window."""
    groups = []
    for row in rows:
        if groups and row.timestamp - groups[-1][0].timestamp <= window:
            groups[-1].append(row)
        else:
            groups.append([row])
    return groups


def _spent_in_shop(ledger, rows):
    return bool(rows) and all(
        ledger.looks_like_shop(row.receiver_account) for row in rows
    )


def _passed_on(ledger, incoming, window):
    """Операции, которыми счёт переслал дальше почти всю полученную сумму."""
    lowest = PASS_SHARE * incoming.amount
    outgoing = ledger.sent_after(incoming.receiver_account, incoming.timestamp, window)
    for row in outgoing:
        if lowest <= row.amount <= incoming.amount:
            return [row]
    if lowest <= sum(row.amount for row in outgoing) <= incoming.amount:
        return outgoing
    return []


def _describe_path(rule, path):
    accounts = [row.sender_account for row in path] + [path[-1].receiver_account]
    route = " → ".join(accounts)
    duration = format_duration(path[-1].timestamp - path[0].timestamp)
    reasons = {}
    for number, row in enumerate(path, start=1):
        if rule == "cycle":
            text = "деньги за {} вернулись на тот же счёт: {}".format(duration, route)
        else:
            text = "шаг {} из {} в цепочке за {}: {}".format(
                number, len(path), duration, route
            )
        reasons[row.transaction_id] = text
    if rule == "cycle":
        summary = text
    else:
        summary = "участник цепочки посредников за {}: {}".format(duration, route)
    return Finding(rule, accounts, reasons, summary)
