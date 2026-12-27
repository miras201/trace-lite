"""Что произошло в схеме, одним-двумя предложениями. Все числа из файла."""

from trace_lite.rules import RULE_NAMES
from trace_lite.text import format_duration, format_money, plural


def tell(finding, transfers):
    """transfers: операции находки в порядке времени."""
    teller = STORIES.get(finding.rule, _other)
    return teller(finding, transfers)


def _day(row):
    return row.timestamp.strftime("%d.%m")


def _total(transfers):
    return format_money(sum(row.amount for row in transfers))


def _lasted(transfers):
    return format_duration(transfers[-1].timestamp - transfers[0].timestamp)


def _chain(finding, transfers):
    middle = len(finding.accounts) - 2
    return "{}: {} за {} прошли через {} {}. Последний, {}, получил {}.".format(
        _day(transfers[0]),
        format_money(transfers[0].amount),
        _lasted(transfers),
        middle,
        plural(middle, "счёт", "счёта", "счетов"),
        finding.accounts[-1],
        format_money(transfers[-1].amount),
    )


def _cycle(finding, transfers):
    return "{}: {} отправил {}, и за {} к нему по кругу вернулись {}.".format(
        _day(transfers[0]),
        finding.accounts[0],
        format_money(transfers[0].amount),
        _lasted(transfers),
        format_money(transfers[-1].amount),
    )


def _split_merge(finding, transfers):
    source, target = finding.accounts[0], finding.accounts[-1]
    middle = len(finding.accounts) - 2
    return "{}: {} разделил {} на {} {}, и те отправили {} на {}.".format(
        _day(transfers[0]),
        source,
        _total([row for row in transfers if row.sender_account == source]),
        middle,
        plural(middle, "счёт", "счёта", "счетов"),
        _total([row for row in transfers if row.receiver_account == target]),
        target,
    )


def _collector(finding, transfers):
    account = finding.accounts[0]
    incoming = [row for row in transfers if row.receiver_account == account]
    outgoing = [row for row in transfers if row.sender_account == account]
    senders = len({row.sender_account for row in incoming})
    return "{}–{}: {} собрал {} от {} {} и отправил {} на {}.".format(
        _day(transfers[0]),
        _day(transfers[-1]),
        account,
        _total(incoming),
        senders,
        plural(senders, "отправителя", "отправителей", "отправителей"),
        _total(outgoing),
        outgoing[-1].receiver_account,
    )


def _night_series(finding, transfers):
    return "{} ночью: {} сделал {} {} на {} за {}.".format(
        _day(transfers[0]),
        finding.accounts[0],
        len(transfers),
        plural(len(transfers), "перевод", "перевода", "переводов"),
        _total(transfers),
        _lasted(transfers),
    )


def _below_limit(finding, transfers):
    return "{}: {} отправил на {} {} {} чуть ниже круглой суммы, всего {}.".format(
        _day(transfers[0]),
        finding.accounts[0],
        finding.accounts[1],
        len(transfers),
        plural(len(transfers), "перевод", "перевода", "переводов"),
        _total(transfers),
    )


def _two_cities(finding, transfers):
    row = transfers[0]
    return "{}: {} заплатил {}, {}.".format(
        _day(row),
        row.sender_account,
        format_money(row.amount),
        finding.reasons[row.transaction_id],
    )


def _unusual_amount(finding, transfers):
    row = transfers[0]
    return "{}: {} отправил {} новому получателю {}, для него это необычно много.".format(
        _day(row), row.sender_account, format_money(row.amount), row.receiver_account
    )


def _transit(finding, transfers):
    account = finding.accounts[0]
    incoming = [row for row in transfers if row.receiver_account == account]
    outgoing = [row for row in transfers if row.sender_account == account]
    return "{}: {} получил {} и за {} отправил дальше {}.".format(
        _day(transfers[0]),
        account,
        _total(incoming),
        _lasted(transfers),
        _total(outgoing),
    )


def _other(finding, transfers):
    return "{}: {}, счёт {}, {}.".format(
        _day(transfers[0]),
        RULE_NAMES[finding.rule].lower(),
        finding.accounts[0],
        _total(transfers),
    )


STORIES = {
    "chain": _chain,
    "cycle": _cycle,
    "split_merge": _split_merge,
    "collector": _collector,
    "night_series": _night_series,
    "below_limit": _below_limit,
    "two_cities": _two_cities,
    "unusual_amount": _unusual_amount,
    "transit": _transit,
}
