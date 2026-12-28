"""Создаёт results.csv тем же кодом, что и приложение.

Запуск: python make_results.py
Другой файл: python make_results.py путь/к/файлу.csv
"""

import sys
from pathlib import Path

from trace_lite.loader import LoadError, load_transactions
from trace_lite.scoring import results_csv, score_file

ROOT = Path(__file__).parent


def main():
    # На английской Windows русский текст без этого не печатается в файл или в другую программу.
    sys.stdout.reconfigure(encoding="utf-8")
    source = ROOT / "data" / "transactions.csv"
    if len(sys.argv) > 1:
        source = Path(sys.argv[1])
    try:
        result = load_transactions(source.read_bytes())
    except (LoadError, OSError) as error:
        sys.exit("Не получилось прочитать {}: {}".format(source, error))
    scored, _ = score_file(result.transactions)
    target = ROOT / "results.csv"
    target.write_text(results_csv(scored), encoding="utf-8", newline="\n")
    print("Готово: {}, операций: {}".format(target.name, len(scored)))
    if len(result.problems) > 0:
        print("Пропущено строк с ошибками: {}".format(len(result.problems)))


if __name__ == "__main__":
    main()
