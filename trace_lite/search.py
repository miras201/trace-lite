"""Запускает все правила: сначала точные, потом похожие схемы."""

from trace_lite.rules import ALL_RULES, EXACT, Ledger
from trace_lite.similar_rules import find_similar


def find_all(transactions):
    ledger = Ledger(transactions)
    findings = []
    for rule in ALL_RULES:
        findings.extend(rule(ledger))
    exact = [item for item in findings if item.match == EXACT]
    for item in find_similar(ledger):
        if not _already_found(item, exact):
            findings.append(item)
    # Раздача и есть транзит: один факт не считаем за два правила.
    fan_outs = [item for item in findings if item.rule == "fan_out"]
    return [
        item
        for item in findings
        if item.rule != "transit" or not _is_covered(item, fan_outs)
    ]


def _already_found(similar, exact):
    """Ту же схему точное правило уже нашло целиком."""
    return _is_covered(similar, [item for item in exact if item.rule == similar.rule])


def _is_covered(finding, others):
    return any(set(finding.reasons) <= set(item.reasons) for item in others)
