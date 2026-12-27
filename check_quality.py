"""Проверяет правила на вымышленных файлах с известными ответами.

В файлах data/check спрятаны замаскированные схемы и честные операции,
которые на них похожи. Правила этих ответов не видят.
"""

from pathlib import Path

import pandas as pd

from trace_lite.loader import load_transactions
from trace_lite.scoring import HIGH, score_file

FOLDER = Path(__file__).parent / "data" / "check"
SCHEME = "схема"


def check(name):
    """Доля найденных операций, доля верных отметок и таблица по видам."""
    raw = (FOLDER / "{}.csv".format(name)).read_bytes()
    scored, _ = score_file(load_transactions(raw).transactions)
    answers = pd.read_csv(FOLDER / "{}_answers.csv".format(name))
    table = scored.merge(
        answers[["transaction_id", "verdict", "scheme"]], how="left"
    ).fillna({"verdict": "честная", "scheme": "Обычные операции"})
    table["marked"] = table["risk_score"] >= HIGH
    is_scheme = table["verdict"] == SCHEME
    found = table.loc[is_scheme, "marked"].mean()
    correct = is_scheme[table["marked"]].mean()
    kinds = table.groupby(["verdict", "scheme"])["marked"].agg(["sum", "size"])
    return found, correct, kinds


def main():
    for name in ("hard_1", "hard_2"):
        found, correct, kinds = check(name)
        print("\n{}: найдено {:.0%} операций из схем".format(name, found))
        print("Среди отмеченных действительно из схем {:.0%}".format(correct))
        for (verdict, scheme), row in kinds.sort_index(ascending=False).iterrows():
            print("  {}: {}, отмечено {} из {}".format(verdict, scheme, row["sum"], row["size"]))


if __name__ == "__main__":
    main()
