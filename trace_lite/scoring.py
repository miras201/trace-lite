"""Риск-скор от 0 до 100 с уровнем и причинами.

Как считается:
1. Берём самое сильное сработавшее правило, его вес и есть основа.
2. Каждое следующее правило добавляет CONFIRMATION баллов.
3. Если правила не сработали, складываются слабые признаки. Их сумма
   всегда меньше 40, поэтому одни они не поднимают уровень выше низкого.

Откуда веса:
- 80 и выше: видна вся схема из нескольких связанных операций.
- 70-79: одного признака достаточно, чтобы операцию стоило проверить.
- 40-69: признак подозрительный, но часто бывает и у честных людей.
Возраст счёта, город и канал сами по себе высокий риск не дают.
"""

from collections import defaultdict

import pandas as pd

from trace_lite.rules import (
    LARGE_RATIO,
    NIGHT_END_HOUR,
    PEACEFUL,
    SIMILAR,
)
from trace_lite.search import find_all
from trace_lite.text import format_money

HIGH = 70
MEDIUM = 40
MAX_SCORE = 100
MAX_REASONS = 3
CONFIRMATION = 5

RULE_WEIGHTS = {
    "chain": 85,
    "cycle": 85,
    "split_merge": 85,
    "collector": 80,
    "night_series": 80,
    "two_cities": 80,
    "below_limit": 75,
    "fan_out": 70,
    "unusual_amount": 70,
    "transit": 60,
    "new_account": 45,
    "large_familiar": 45,
}

# Схема растянута или замаскирована: проверить стоит, но уверенности меньше.
SIMILAR_WEIGHT = 70
# Деньги ушли в магазин или суммы мелкие: только повод обратить внимание.
PEACEFUL_WEIGHT = 45

WEAK_AMOUNT = 20
WEAK_NIGHT = 10
WEAK_NEW_ACCOUNT = 5
WEAK_NEW_ACCOUNT_DAYS = 30

NO_SIGNS = "признаков риска не найдено"


def level_of(score):
    if score >= HIGH:
        return "высокий"
    if score >= MEDIUM:
        return "средний"
    return "низкий"


def weight_of(finding):
    weight = RULE_WEIGHTS[finding.rule]
    if finding.match == SIMILAR:
        return min(weight, SIMILAR_WEIGHT)
    if finding.match == PEACEFUL:
        return min(weight, PEACEFUL_WEIGHT)
    return weight


def score_file(transactions):
    """Возвращает таблицы с оценками операций и счетов, рисковые сверху."""
    findings = find_all(transactions)
    return score_transactions(transactions, findings), score_accounts(
        transactions, findings
    )


def score_transactions(transactions, findings):
    signs = defaultdict(dict)
    for finding in findings:
        for transaction_id, reason in finding.reasons.items():
            _add_sign(signs[transaction_id], finding, reason)

    large_amount = transactions["amount"].median() * LARGE_RATIO
    rows = []
    for row in transactions.itertuples(index=False):
        if row.transaction_id in signs:
            score, reasons = _combine(signs[row.transaction_id])
        else:
            score, reasons = _weak_signs(row, large_amount)
        rows.append(
            {
                "transaction_id": row.transaction_id,
                "risk_score": score,
                "level": level_of(score),
                "reasons": "\n".join(reasons),
                "timestamp": row.timestamp,
                "sender_account": row.sender_account,
                "receiver_account": row.receiver_account,
                "amount": row.amount,
            }
        )
    return _riskiest_first(rows, "amount")


def score_accounts(transactions, findings):
    signs = defaultdict(dict)
    for finding in findings:
        for account in finding.accounts:
            _add_sign(signs[account], finding, finding.account_reason())

    sent = transactions.groupby("sender_account")["amount"].sum()
    received = transactions.groupby("receiver_account")["amount"].sum()
    rows = []
    for account in sorted(set(sent.index) | set(received.index)):
        if account in signs:
            score, reasons = _combine(signs[account])
        else:
            score, reasons = 0, [NO_SIGNS]
        rows.append(
            {
                "account": account,
                "risk_score": score,
                "level": level_of(score),
                "reasons": "\n".join(reasons),
                "sent": sent.get(account, 0.0),
                "received": received.get(account, 0.0),
            }
        )
    return _riskiest_first(rows, "received")


def results_csv(scored):
    """Файл для жюри: ровно две колонки, порядок по номеру операции."""
    table = scored[["transaction_id", "risk_score"]].sort_values("transaction_id")
    return table.to_csv(index=False, lineterminator="\n")


def _add_sign(signs, finding, reason):
    """У каждого правила остаётся одна причина, самая сильная."""
    weight = weight_of(finding)
    if finding.rule not in signs or signs[finding.rule][0] < weight:
        signs[finding.rule] = (weight, reason)


def _combine(signs):
    # При равном весе первой идёт причина о целой схеме, а не об одной сумме.
    order = sorted(
        signs, key=lambda rule: (signs[rule][0], RULE_WEIGHTS[rule]), reverse=True
    )
    strongest = [signs[rule] for rule in order]
    score = strongest[0][0] + CONFIRMATION * (len(strongest) - 1)
    reasons = [reason for _, reason in strongest[:MAX_REASONS]]
    return min(score, MAX_SCORE), reasons


def _weak_signs(row, large_amount):
    score = 0
    reasons = []
    if row.amount >= large_amount:
        score += WEAK_AMOUNT
        reasons.append(
            "сумма {} крупная для этого файла".format(format_money(row.amount))
        )
    if row.timestamp.hour < NIGHT_END_HOUR:
        score += WEAK_NIGHT
        reasons.append("операция ночью в {}".format(row.timestamp.strftime("%H:%M")))
    if row.sender_account_age_days <= WEAK_NEW_ACCOUNT_DAYS:
        score += WEAK_NEW_ACCOUNT
        reasons.append("счёту {:.0f} дн.".format(row.sender_account_age_days))
    return score, reasons or [NO_SIGNS]


def _riskiest_first(rows, second_key):
    table = pd.DataFrame(rows)
    return table.sort_values(
        ["risk_score", second_key], ascending=False, kind="stable"
    ).reset_index(drop=True)
