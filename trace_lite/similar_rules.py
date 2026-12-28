"""Те же схемы, но замаскированные: большая комиссия, паузы, вывод по частям.

Совпадение здесь неточное, поэтому у находок отметка SIMILAR и вес ниже,
чем у точных правил из rules.py. Чтобы не ловить обычную жизнь, требуем,
чтобы суммы были необычно крупными для самого отправителя, а деньги
уходили не в магазин.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta
from statistics import median

from trace_lite.rules import (
    CHAIN_MIN_TRANSFERS,
    COLLECTOR_SENDERS,
    LARGE_RATIO,
    MIN_HISTORY,
    NIGHT_END_HOUR,
    SIMILAR,
    SPLIT_COUNT,
    SPLIT_WINDOW,
    Finding,
    groups_within,
)
from trace_lite.text import format_duration, format_money, plural

# Посредник оставил себе до четверти или добавил немного своих денег.
SHARE_FROM = 0.75
SHARE_TO = 1.15
PAUSE = timedelta(hours=24)
# Переводы одному получателю за это время считаем одним шагом.
LEG_WINDOW = timedelta(hours=6)

COLLECTOR_WINDOWS = [timedelta(days=2), timedelta(days=4), timedelta(days=7)]
COLLECTOR_OUT_WINDOW = timedelta(hours=48)
# Если половину прислал один человек, это не сбор с многих.
COLLECTOR_MAX_FROM_ONE = 0.5

NIGHT_GAP = timedelta(hours=1)
NIGHT_COUNT = 4

LIMIT_DIGITS = [1, 1.5, 2, 2.5, 3, 3.5, 4, 5, 6, 7, 8, 9]
BELOW_LIMIT_SHARE = 0.97
SPREAD_COUNT = 4

FAN_OUT_COUNT = 3


@dataclass
class Leg:
    """Один шаг: перевод или несколько частей одному получателю."""

    sender: str
    receiver: str
    rows: list

    def __post_init__(self):
        self.amount = sum(row.amount for row in self.rows)
        self.start = self.rows[0].timestamp
        self.end = self.rows[-1].timestamp


def find_similar(ledger):
    legs = _large_legs(ledger)
    findings = []
    findings.extend(_paths(legs))
    findings.extend(_split_merges(legs))
    findings.extend(_fan_outs(ledger, legs))
    findings.extend(_collectors(ledger))
    findings.extend(_below_limits(ledger))
    findings.extend(_night_series(ledger))
    return findings


def _is_unusual(ledger, account, amount, rows):
    """Сумма намного выше того, что счёт отправляет в остальное время.

    Переводы в пределах суток не считаем обычными: они могут быть частью
    той же схемы. Иначе четыре крупных перевода подряд оправдывают друг друга.
    """
    start = rows[0].timestamp - PAUSE
    end = rows[-1].timestamp + PAUSE
    others = [
        row.amount
        for row in ledger.sent.get(account, [])
        if not start <= row.timestamp <= end
    ]
    usual = ledger.typical_amount
    if len(others) >= MIN_HISTORY:
        usual = max(usual, median(others))
    return amount >= LARGE_RATIO * usual


def _large_legs(ledger):
    pairs = defaultdict(list)
    for row in ledger.rows:
        if row.amount >= ledger.typical_amount:
            pairs[(row.sender_account, row.receiver_account)].append(row)
    legs = defaultdict(list)
    for (sender, receiver), rows in pairs.items():
        if ledger.looks_like_shop(receiver):
            continue
        for part in groups_within(rows, LEG_WINDOW):
            leg = Leg(sender, receiver, part)
            if _is_unusual(ledger, sender, leg.amount, part):
                legs[sender].append(leg)
    for items in legs.values():
        items.sort(key=lambda leg: leg.start)
    return legs


def _is_passed_on(incoming, outgoing, amount):
    in_time = incoming.start < outgoing.start <= incoming.end + PAUSE
    return in_time and _share_fits(amount, incoming.amount)


def _share_fits(sent, received):
    return SHARE_FROM * received <= sent <= SHARE_TO * received


def _paths(legs):
    """Цепочки и круги с паузами, комиссией или добавкой."""
    following = {}
    has_previous = set()
    for items in legs.values():
        for leg in items:
            for candidate in legs.get(leg.receiver, []):
                if _is_passed_on(leg, candidate, candidate.amount):
                    following[id(leg)] = candidate
                    has_previous.add(id(candidate))
                    break

    findings = []
    for items in legs.values():
        for leg in items:
            if id(leg) not in has_previous:
                path, is_cycle = _follow(leg, following)
                if len(path) >= CHAIN_MIN_TRANSFERS:
                    findings.append(_describe_path(path, is_cycle))
    return findings


def _follow(start, following):
    path = [start]
    visited = [start.sender]
    while path[-1].receiver not in visited:
        leg = following.get(id(path[-1]))
        if leg is None:
            return path, False
        visited.append(path[-1].receiver)
        path.append(leg)
    return path[visited.index(path[-1].receiver) :], True


def _describe_path(path, is_cycle):
    accounts = [leg.sender for leg in path] + [path[-1].receiver]
    route = " → ".join(accounts)
    duration = format_duration(path[-1].end - path[0].start)
    ratio = 100 * path[-1].amount / path[0].amount
    reasons = {}
    for number, leg in enumerate(path, start=1):
        if is_cycle:
            text = "деньги за {} вернулись на тот же счёт, дошло {:.0f}%: {}".format(
                duration, ratio, route
            )
        else:
            text = "шаг {} из {} в растянутой цепочке за {}, дошло {:.0f}%: {}".format(
                number, len(path), duration, ratio, route
            )
        for row in leg.rows:
            reasons[row.transaction_id] = text
    summary = text
    if not is_cycle:
        summary = "участник растянутой цепочки за {}, дошло {:.0f}%: {}".format(
            duration, ratio, route
        )
    rule = "cycle" if is_cycle else "chain"
    return Finding(rule, accounts, reasons, summary, SIMILAR)


def _split_merges(legs):
    findings = []
    for source, items in legs.items():
        branches = defaultdict(list)
        for leg in items:
            for passed in legs.get(leg.receiver, []):
                if passed.receiver != source and _is_passed_on(
                    leg, passed, passed.amount
                ):
                    branches[passed.receiver].append((leg, passed))
        for target, pairs in branches.items():
            first = pairs[0][0].start
            pairs = [pair for pair in pairs if pair[0].start <= first + PAUSE]
            middle = sorted({leg.receiver for leg, _ in pairs})
            if len(middle) < 2:
                continue
            reason = "{} разделил деньги на {} {}, позже они собрались на {}".format(
                source,
                len(middle),
                plural(len(middle), "счёт", "счёта", "счетов"),
                target,
            )
            reasons = {}
            for pair in pairs:
                for leg in pair:
                    for row in leg.rows:
                        reasons[row.transaction_id] = reason
            accounts = [source] + middle + [target]
            findings.append(
                Finding("split_merge", accounts, reasons, match=SIMILAR)
            )
    return findings


def _fan_outs(ledger, legs):
    """Счёт получил крупную сумму и раздал почти всю разным людям."""
    findings = []
    for items in legs.values():
        for incoming in items:
            account = incoming.receiver
            outgoing = [
                row
                for row in ledger.sent_after(account, incoming.end, PAUSE)
                if row.amount >= ledger.typical_amount
                and not ledger.looks_like_shop(row.receiver_account)
            ]
            receivers = {row.receiver_account for row in outgoing}
            total = sum(row.amount for row in outgoing)
            if len(receivers) < FAN_OUT_COUNT:
                continue
            if not _share_fits(total, incoming.amount):
                continue
            if not _is_unusual(ledger, account, total, outgoing):
                continue
            reason = "счёт {} получил {} и за {} раздал {:.0f}% на {} {}".format(
                account,
                format_money(incoming.amount),
                format_duration(outgoing[-1].timestamp - incoming.start),
                100 * total / incoming.amount,
                len(receivers),
                plural(len(receivers), "счёт", "счёта", "счетов"),
            )
            reasons = {
                row.transaction_id: reason for row in incoming.rows + outgoing
            }
            findings.append(Finding("fan_out", [account], reasons, match=SIMILAR))
    return findings


def _collectors(ledger):
    """Собирали несколько дней или вывели деньги не одним переводом."""
    findings = []
    for account, sent in ledger.sent.items():
        large = [
            row
            for row in sent
            if row.amount >= ledger.typical_amount
            and not ledger.looks_like_shop(row.receiver_account)
        ]
        for first in large:
            found = _collected_before(ledger, account, first, large)
            if found:
                findings.append(_describe_collector(account, *found))
                break
    return findings


def _collected_before(ledger, account, first, large):
    outgoing = [
        row
        for row in large
        if first.timestamp <= row.timestamp <= first.timestamp + COLLECTOR_OUT_WINDOW
    ]
    sent = sum(row.amount for row in outgoing)
    if not _is_unusual(ledger, account, sent, outgoing):
        return None
    for window in COLLECTOR_WINDOWS:
        by_sender = defaultdict(float)
        incoming = ledger.received_before(account, first.timestamp, window)
        for row in incoming:
            by_sender[row.sender_account] += row.amount
        total = sum(by_sender.values())
        if len(by_sender) < COLLECTOR_SENDERS or not _share_fits(sent, total):
            continue
        if max(by_sender.values()) <= COLLECTOR_MAX_FROM_ONE * total:
            return incoming, outgoing
    return None


def _describe_collector(account, incoming, outgoing):
    total = sum(row.amount for row in incoming)
    senders = len({row.sender_account for row in incoming})
    reason = (
        "счёт {} за {} собрал {} от {} разных отправителей, потом {:.0f}% ушло дальше"
    ).format(
        account,
        format_duration(incoming[-1].timestamp - incoming[0].timestamp),
        format_money(total),
        senders,
        100 * sum(row.amount for row in outgoing) / total,
    )
    if len(outgoing) > 1:
        reason += " за {} {}".format(
            len(outgoing), plural(len(outgoing), "перевод", "перевода", "переводов")
        )
    accounts = [account] + sorted({row.receiver_account for row in outgoing})
    reasons = {row.transaction_id: reason for row in incoming + outgoing}
    return Finding("collector", accounts, reasons, match=SIMILAR)


def _below_limits(ledger):
    """Любая круглая сумма, одному получателю или сразу нескольким."""
    by_limit = defaultdict(list)
    for row in ledger.rows:
        limit = _limit_above(row.amount)
        if row.amount < ledger.large_amount or limit is None:
            continue
        if not ledger.looks_like_shop(row.receiver_account):
            by_limit[(row.sender_account, limit)].append(row)

    findings = []
    for (sender, limit), rows in by_limit.items():
        for series in groups_within(rows, SPLIT_WINDOW):
            if not _is_unusual(ledger, sender, series[0].amount, series):
                continue
            receivers = sorted({row.receiver_account for row in series})
            if len(receivers) == 1 and len(series) >= SPLIT_COUNT:
                accounts = [sender, receivers[0]]
                target = "одному получателю"
            elif len(series) >= SPREAD_COUNT:
                accounts = [sender]
                target = "разным получателям"
            else:
                continue
            text = "чуть ниже {}, таких переводов {} за сутки: {}".format(
                format_money(limit), target, len(series)
            )
            reasons = {
                row.transaction_id: "{} {}".format(format_money(row.amount), text)
                for row in series
            }
            summary = "суммы {}".format(text)
            findings.append(
                Finding("below_limit", accounts, reasons, summary, SIMILAR)
            )
    return findings


def _limit_above(amount):
    """Круглая сумма, до которой не хватило не больше 3%."""
    order = 10 ** (len(str(int(amount))) - 1)
    for digit in LIMIT_DIGITS + [10]:
        limit = digit * order
        if BELOW_LIMIT_SHARE * limit <= amount < limit:
            return limit
    return None


def _night_series(ledger):
    """Ночные переводы разным людям с паузами до часа."""
    findings = []
    for account, rows in ledger.sent.items():
        night = [
            row
            for row in rows
            if row.timestamp.hour < NIGHT_END_HOUR
            and not ledger.looks_like_shop(row.receiver_account)
        ]
        for series in _split_by_pause(night, NIGHT_GAP):
            receivers = {row.receiver_account for row in series}
            total = sum(row.amount for row in series)
            if len(receivers) >= NIGHT_COUNT and total >= ledger.large_amount:
                findings.append(_describe_night(account, series, total))
    return findings


def _split_by_pause(rows, pause):
    """Новая часть начинается там, где перерыв больше pause."""
    parts = []
    for row in rows:
        if parts and row.timestamp - parts[-1][-1].timestamp <= pause:
            parts[-1].append(row)
        else:
            parts.append([row])
    return parts


def _describe_night(account, series, total):
    duration = format_duration(series[-1].timestamp - series[0].timestamp)
    reason = "ночью {} отправлено разным получателям за {}, переводов: {}".format(
        format_money(total), duration, len(series)
    )
    reasons = {row.transaction_id: reason for row in series}
    return Finding("night_series", [account], reasons, match=SIMILAR)
