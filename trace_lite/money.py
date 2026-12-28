"""Где деньги сейчас: сколько денег схемы ещё лежит на счетах её участников.

Идём по всем переводам файла по порядку. Перевод схемы кладёт деньги
получателю. Любой перевод со счёта сначала тратит деньги схемы и только потом
свои. Поэтому остаток занижен: на самом деле денег не меньше, чем мы пишем.
Что было после конца файла, система не видит.
"""

from collections import defaultdict
from dataclasses import dataclass

from trace_lite.text import format_money, plural

# Мелкие остатки у посредников не перечисляем, только считаем в сумме.
SMALL_SHARE = 0.05
MAX_HOLDERS = 5


@dataclass
class Holder:
    account: str
    amount: float
    since: object  # когда пришли последние деньги схемы


@dataclass
class Money:
    entered: float  # вошло в схему снаружи
    left: float  # ещё лежит на счетах участников
    gone: float  # ушло со счетов на обычные переводы, дальше не следим
    holders: list  # у кого лежит, сначала больше
    file_end: object

    @property
    def main_holders(self):
        large = [
            holder
            for holder in self.holders
            if holder.amount >= SMALL_SHARE * self.entered
        ]
        return large[:MAX_HOLDERS]


class Tracer:
    """Один раз раскладывает переводы по отправителям, потом быстро считает группы."""

    def __init__(self, transactions):
        self.by_id = {row.transaction_id: row for row in transactions.itertuples(index=False)}
        self.sent = defaultdict(list)
        for row in self.by_id.values():
            self.sent[row.sender_account].append(row)
        self.file_end = transactions["timestamp"].max()

    def trace(self, scheme_ids):
        """scheme_ids: номера операций схемы или всей группы."""
        scheme_ids = set(scheme_ids)
        members = set()
        for name in scheme_ids:
            members |= {self.by_id[name].sender_account, self.by_id[name].receiver_account}
        own = [row for member in members for row in self.sent.get(member, ())]
        own.sort(key=lambda row: (row.timestamp, row.transaction_id))

        balance = defaultdict(float)
        since = {}
        entered = gone = 0
        for row in own:
            moved = min(balance[row.sender_account], row.amount)
            balance[row.sender_account] -= moved
            if row.transaction_id in scheme_ids:
                entered += row.amount - moved
                balance[row.receiver_account] += row.amount
                since[row.receiver_account] = row.timestamp
            else:
                gone += moved
        holders = [
            Holder(account, amount, since[account])
            for account, amount in balance.items()
            if amount > 0
        ]
        holders.sort(key=lambda holder: (-holder.amount, holder.account))
        return Money(entered, sum(balance.values()), gone, holders, self.file_end)


def trace_money(transactions, scheme_ids):
    return Tracer(transactions).trace(scheme_ids)


def money_text(money):
    """Одно-два предложения для экрана и отчётов."""
    end = "Данные до {}.".format(money.file_end.strftime("%d.%m.%Y"))
    main = money.main_holders
    if not main:
        return "почти все деньги уже ушли со счетов участников. {}".format(end)
    if len(money.holders) == 1:
        return "не меньше {} ещё на счёте {}. {}".format(
            format_money(money.left), main[0].account, end
        )
    text = "не меньше {} ещё на счетах: {}".format(
        format_money(money.left),
        ", ".join(
            "{} на {}".format(format_money(holder.amount), holder.account)
            for holder in main
        ),
    )
    others = len(money.holders) - len(main)
    if others:
        text += ", остальное понемногу ещё на {} {}".format(
            others, plural(others, "счёте", "счетах", "счетах")
        )
    return "{}. {}".format(text, end)
