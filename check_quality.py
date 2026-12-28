"""Печатает качество правил на проверочных файлах. То же есть на экране «Качество»."""

import sys

from trace_lite.quality import CHECK_FILES, check


def main():
    # Как в make_results.py: чтобы русский текст печатался на любой Windows.
    sys.stdout.reconfigure(encoding="utf-8")
    for name in CHECK_FILES:
        quality = check(name)
        print("\n{}: найдено {:.0%} операций из схем".format(name, quality.recall))
        print("Среди отмеченных действительно из схем {:.0%}".format(quality.precision))
        for is_scheme, title in ((True, "схема"), (False, "честная")):
            for row in quality.kinds(is_scheme).itertuples(index=False):
                print(
                    "  {}: {}, отмечено {} из {}".format(
                        title, row.kind, row.marked, row.total
                    )
                )


if __name__ == "__main__":
    main()
