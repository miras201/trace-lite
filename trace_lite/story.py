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


def _first_step(finding, transfers):
    """Сумма первого шага: он может состоять из нескольких переводов."""
    source = finding.accounts[0]
    return _total([row for row in transfers if row.sender_account == source])


def _last_step(finding, transfers):
    target = finding.accounts[-1]
    return _total([row for row in transfers if row.receiver_account == target])


def _chain(finding, transfers):
    middle = len(finding.accounts) - 2
    return "{}: {} за {} прошли через {} {}. Последний, {}, получил {}.".format(
        _day(transfers[0]),
        _first_step(finding, transfers),
        _lasted(transfers),
        middle,
        plural(middle, "счёт", "счёта", "счетов"),
        finding.accounts[-1],
        _last_step(finding, transfers),
    )


def _cycle(finding, transfers):
    return "{}: {} отправил {}, и за {} к нему по кругу вернулись {}.".format(
        _day(transfers[0]),
        finding.accounts[0],
        _first_step(finding, transfers),
        _lasted(transfers),
        _last_step(finding, transfers),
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
    receivers = sorted({row.receiver_account for row in outgoing})
    target = receivers[0]
    if len(receivers) > 1:
        target = "{} {}".format(
            len(receivers), plural(len(receivers), "счёт", "счёта", "счетов")
        )
    return "{}–{}: {} собрал {} от {} {} и отправил {} на {}.".format(
        _day(transfers[0]),
        _day(transfers[-1]),
        account,
        _total(incoming),
        senders,
        plural(senders, "отправителя", "отправителей", "отправителей"),
        _total(outgoing),
        target,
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
    target = "на разные счета"
    if len(finding.accounts) == 2:
        target = "на {}".format(finding.accounts[1])
    return "{}: {} отправил {} {} {} чуть ниже круглой суммы, всего {}.".format(
        _day(transfers[0]),
        finding.accounts[0],
        target,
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


def _fan_out(finding, transfers):
    account = finding.accounts[0]
    incoming = [row for row in transfers if row.receiver_account == account]
    outgoing = [row for row in transfers if row.sender_account == account]
    receivers = len({row.receiver_account for row in outgoing})
    return "{}: {} получил {} и за {} раздал {} на {} {}.".format(
        _day(transfers[0]),
        account,
        _total(incoming),
        _lasted(transfers),
        _total(outgoing),
        receivers,
        plural(receivers, "счёт", "счёта", "счетов"),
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
    "fan_out": _fan_out,
}
