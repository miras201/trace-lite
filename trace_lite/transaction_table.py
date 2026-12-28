"""Реестр операций на экране «Данные»: поиск, фильтр по риску и сведения.

Сама таблица лежит в папке registry (HTML, CSS, JavaScript). Сюда из неё
возвращается только одно: какой счёт открыть на графе.
"""

from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from trace_lite.text import format_money, keep_numbers_whole, plural

_registry = components.declare_component(
    "transaction_registry", path=str(Path(__file__).parent / "registry")
)


@st.cache_data(show_spinner=False, max_entries=5)
def table_rows(transactions, scored):
    """Строки реестра. Оценки и причины готовые, здесь ничего не считается."""
    details = transactions[
        ["transaction_id", "channel", "city", "sender_account_age_days"]
    ]
    table = scored.merge(details, on="transaction_id")
    rows = []
    for row in table.itertuples(index=False):
        rows.append(
            {
                "id": row.transaction_id,
                "time": row.timestamp.strftime("%d.%m.%Y %H:%M:%S"),
                "order": row.timestamp.timestamp(),
                "sender": row.sender_account,
                "receiver": row.receiver_account,
                "amount": float(row.amount),
                "money": format_money(row.amount).replace(" ", "\u00a0"),
                "score": int(row.risk_score),
                "level": row.level,
                "reasons": keep_numbers_whole(row.reasons).split("\n"),
                "channel": row.channel,
                "city": row.city,
                "age": _age_text(row.sender_account_age_days),
            }
        )
    return rows


def _age_text(days):
    days = int(days)
    return "{} {}".format(days, plural(days, "день", "дня", "дней"))


def show_registry(transactions, scored, file_id):
    """Рисует реестр. Возвращает счёт, если только что нажали «Граф»."""
    click = _registry(
        rows=table_rows(transactions, scored),
        dataset=file_id,
        default=None,
        key="registry",
    )
    if not click or click["click"] == st.session_state.get("registry_click"):
        return None
    # Ответ таблицы остаётся до следующего нажатия, поэтому его номер запоминаем.
    st.session_state["registry_click"] = click["click"]
    row = scored[scored["transaction_id"] == click["transaction"]]
    is_known = click["dataset"] == file_id and not row.empty
    if not is_known:
        return None
    accounts = (row.iloc[0]["sender_account"], row.iloc[0]["receiver_account"])
    return click["account"] if click["account"] in accounts else None
