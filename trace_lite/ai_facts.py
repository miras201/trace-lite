"""Что узнаёт ИИ о счёте: только посчитанные признаки, без номеров счетов.

Настоящие номера счетов и операций заменяются метками [A1], [T1]. ИИ видит
метки, а приложение возвращает номера уже в готовом тексте на этом компьютере.
"""

import json
import re
from dataclasses import dataclass

from trace_lite.graph import (
    account_schemes,
    build_network,
    neighbours,
    scheme_roles,
)
from trace_lite.links import MEANING, find_links
from trace_lite.rules import RULE_NAMES
from trace_lite.scenarios import scenario_of
from trace_lite.story import tell
from trace_lite.text import format_money

MAX_SCHEMES = 3
MAX_TRANSFERS = 12
MAX_LINKS = 4

# ИИ пишет по-русски и иногда ставит русские «А» и «Т» вместо латинских.
LABEL = re.compile(r"\[?(?<!\w)([A\u0410T\u0422])(\d+)(?!\w)\]?")
LATIN = {"\u0410": "A", "\u0422": "T"}


class Labels:
    """Метки вместо номеров. Один и тот же номер всегда получает одну метку."""

    def __init__(self, accounts, transfers):
        self.kinds = {name: "T" for name in transfers}
        self.kinds.update({name: "A" for name in accounts})
        self.labels = {}

    def hide(self, text):
        # Длинные номера первыми: короткий может быть их частью.
        names = sorted(
            (name for name in self.kinds if name in text), key=len, reverse=True
        )
        if not names:
            return text
        pattern = r"(?<!\w)(?:{})(?!\w)".format("|".join(map(re.escape, names)))
        return re.sub(pattern, lambda found: self._label(found.group()), text)

    def _label(self, name):
        if name not in self.labels:
            kind = self.kinds[name]
            number = 1 + sum(label[1] == kind for label in self.labels.values())
            self.labels[name] = "[{}{}]".format(kind, number)
        return self.labels[name]

    def names(self):
        """Метка -> настоящий номер."""
        return {label: name for name, label in self.labels.items()}


def find_label(found):
    """Метка в обычном виде, даже если ИИ написал её без скобок."""
    letter, number = found.groups()
    return "[{}{}]".format(LATIN.get(letter, letter), number)


@dataclass
class Facts:
    text: str  # уходит в ИИ
    names: dict  # метка -> номер, остаётся на компьютере
    has_schemes: bool


def account_facts(account, transactions, findings, scored, accounts, groups):
    """Всё посчитанное о счёте. accounts: оценки с индексом по номеру счёта."""
    row = accounts.loc[account]
    schemes = account_schemes(findings, transactions, account)[:MAX_SCHEMES]
    scores = dict(zip(scored["transaction_id"], scored["risk_score"]))
    return {
        "счёт": account,
        "оценка риска из 100": int(row["risk_score"]),
        "уровень риска": row["level"],
        "получил всего": format_money(row["received"]),
        "отправил всего": format_money(row["sent"]),
        "признаки": row["reasons"].split("\n"),
        "схемы": [_scheme_facts(scheme, transactions, scores) for scheme in schemes],
        "другие рискованные счета рядом": _links_facts(
            account, transactions, schemes, scores, accounts, groups
        ),
    }


def collect_facts(account, transactions, findings, scored, accounts, groups):
    """Те же факты для отправки: метки вместо номеров."""
    facts = account_facts(account, transactions, findings, scored, accounts, groups)
    labels = Labels(accounts.index, transactions["transaction_id"])
    # Счёт, о котором спрашивают, всегда первый: [A1].
    labels.hide(account)
    text = json.dumps(hide_names(facts, labels), ensure_ascii=False, indent=2)
    return Facts(text, labels.names(), bool(facts["схемы"]))


def _scheme_facts(scheme, transactions, scores):
    chosen = transactions[transactions["transaction_id"].isin(set(scheme.reasons))]
    transfers = list(chosen.itertuples(index=False))
    story, checks = scenario_of(scheme)
    return {
        "название": RULE_NAMES[scheme.rule],
        "совпадение с правилом": scheme.match,
        "что произошло": tell(scheme, transfers),
        "роли": scheme_roles(scheme),
        "переводы": [
            {
                "операция": row.transaction_id,
                "время": row.timestamp.strftime("%d.%m.%Y %H:%M"),
                "от": row.sender_account,
                "кому": row.receiver_account,
                "сумма": format_money(row.amount),
                "риск": int(scores[row.transaction_id]),
            }
            for row in transfers[:MAX_TRANSFERS]
        ],
        "всего переводов": len(transfers),
        "возможные объяснения": story,
        "что проверить": checks,
    }


def _links_facts(account, transactions, schemes, scores, accounts, groups):
    """Связи с графа на 2 шага: крепкие, под вопросом или случайные."""
    network = build_network(transactions)
    near, _ = neighbours(
        network, account, 2, accounts["risk_score"], limit=len(accounts)
    )
    members = {name for scheme in schemes[:1] for name in scheme.accounts}
    links = find_links(network, account, near, members, accounts, scores, groups)
    return [
        {
            "счёт": link.account,
            "риск": link.risk,
            "связь": "{}: {}".format(link.strength.lower(), MEANING[link.strength]),
        }
        for link in links[:MAX_LINKS]
    ]


def hide_names(value, labels):
    """Заменяет номера метками во всех текстах внутри словарей и списков."""
    if isinstance(value, str):
        return labels.hide(value)
    if isinstance(value, dict):
        return {
            labels.hide(key): hide_names(item, labels) for key, item in value.items()
        }
    if isinstance(value, list):
        return [hide_names(item, labels) for item in value]
    return value
