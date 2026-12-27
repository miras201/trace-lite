"""Проверяет правила на вымышленных файлах с известными ответами.

В файлах data/check спрятаны замаскированные схемы и честные операции,
которые на них похожи. Правила этих ответов не видят: сначала система
ставит оценки, потом мы сравниваем их с ответами.
"""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from trace_lite.loader import load_transactions
from trace_lite.scoring import HIGH, score_file

FOLDER = Path(__file__).parent.parent / "data" / "check"
SCHEME = "схема"
HONEST = "честная"
ORDINARY_KIND = "Обычные операции"


@dataclass
class Quality:
    table: pd.DataFrame  # все операции: оценка, причины, ответ и вид
    hidden: int  # операций спрятано в схемах
    marked: int  # операций отметила система
    found: int  # отмечено и действительно из схем

    @property
    def recall(self):
        """Полнота: какую часть спрятанного нашли."""
        return self.found / self.hidden

    @property
    def precision(self):
        """Точность: какая часть отметок верная."""
        return self.found / self.marked if self.marked else 0.0

    @property
    def missed(self):
        return self.table[self.table["is_scheme"] & ~self.table["is_marked"]]

    @property
    def false_alarms(self):
        return self.table[~self.table["is_scheme"] & self.table["is_marked"]]

    def kinds(self, is_scheme):
        """Сколько операций каждого вида отметила система."""
        chosen = self.table[self.table["is_scheme"] == is_scheme]
        kinds = chosen.groupby("kind")["is_marked"].agg(["sum", "size"])
        kinds.columns = ["marked", "total"]
        return kinds.reset_index()


def file_bytes(name):
    return (FOLDER / "{}.csv".format(name)).read_bytes()


def check(name):
    scored, _ = score_file(load_transactions(file_bytes(name)).transactions)
    answers = pd.read_csv(FOLDER / "{}_answers.csv".format(name))
    answers = answers[["transaction_id", "verdict", "scheme"]]
    table = scored.merge(answers, how="left", on="transaction_id")
    table["is_scheme"] = table.pop("verdict").fillna(HONEST) == SCHEME
    table["kind"] = table.pop("scheme").fillna(ORDINARY_KIND)
    table["is_marked"] = table["risk_score"] >= HIGH
    return Quality(
        table=table,
        hidden=int(table["is_scheme"].sum()),
        marked=int(table["is_marked"].sum()),
        found=int((table["is_scheme"] & table["is_marked"]).sum()),
    )
