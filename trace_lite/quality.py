"""Сравнивает оценки системы с известными ответами.

В файлах data/check спрятаны замаскированные схемы и честные операции,
которые на них похожи. Правила этих ответов не видят: сначала система
ставит оценки, потом мы сравниваем их с ответами. Так же можно сравнить
любой загруженный файл, если к нему есть ответы.
"""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from trace_lite.excel import DATE, MONEY, fill_sheet, save_book
from trace_lite.loader import LoadError, load_transactions, split_lines
from trace_lite.scoring import HIGH, score_file

FOLDER = Path(__file__).parent.parent / "data" / "check"
CHECK_FILES = ("hard_1", "hard_2", "test_3", "control")

# Правила под этот файл не настраивали, поэтому проверка честная.
CONTROL_FILE = "control"

SCHEME_KIND = "Операции из схем"
ORDINARY_KIND = "Обычные операции"

ID_COLUMN = "transaction_id"
ANSWER_COLUMNS = ("is_fraud", "fraud", "label", "is_suspicious", "verdict")
YES = {"1", "1.0", "true", "yes", "да", "схема"}
NO = {"0", "0.0", "false", "no", "нет", "честная", ""}

# Чем закончилось сравнение: (операция из схемы, система отметила).
RESULTS = {
    (True, True): "нашли верно",
    (True, False): "пропустили",
    (False, True): "отметили зря",
    (False, False): "верно не тронули",
}

# Колонки файла для Excel: название, ширина, формат числа.
COLUMNS = [
    ("Операция", 12, None),
    ("Что вышло", 17, None),
    ("Риск", 7, None),
    ("На самом деле", 15, None),
    ("Вид", 32, None),
    ("Дата и время", 17, DATE),
    ("Отправитель", 15, None),
    ("Получатель", 15, None),
    ("Сумма", 16, MONEY),
    ("Почему", 80, None),
]


@dataclass
class Quality:
    table: pd.DataFrame  # все операции: оценка, причины, ответ и вид
    hidden: int  # операций из схем по ответам
    marked: int  # операций отметила система
    found: int  # отмечено и действительно из схем

    @property
    def recall(self):
        """Полнота: какую часть операций из схем нашли."""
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


def check(name):
    """Качество на одном из файлов data/check."""
    scored, _ = score_file(load_transactions(file_bytes(name)).transactions)
    raw = (FOLDER / "{}_answers.csv".format(name)).read_bytes()
    return compare(scored, read_answers(raw))


def file_bytes(name):
    return (FOLDER / "{}.csv".format(name)).read_bytes()


def known_file(transactions):
    """Имя проверочного файла, если загружен именно он, иначе None.

    Сравниваем операции, а не байты: Git на Windows меняет концы строк.
    """
    for name in CHECK_FILES:
        if transactions.equals(load_transactions(file_bytes(name)).transactions):
            return name
    return None


def read_answers(raw):
    """Читает ответы: номер операции, из схемы она или нет, и вид схемы."""
    header, lines = split_lines(raw)
    if ID_COLUMN not in header:
        raise LoadError("В файле с ответами нет колонки transaction_id.")
    answer_column = next((name for name in ANSWER_COLUMNS if name in header), None)
    if answer_column is None:
        raise LoadError(
            "В файле с ответами нет колонки is_fraud, где 1 означает операцию "
            "из схемы, а 0 честную."
        )
    answers = {}
    for line_number, cells in lines:
        if len(cells) != len(header):
            raise LoadError(
                "Ответы, строка {}: число значений не совпадает с числом "
                "колонок.".format(line_number)
            )
        row = dict(zip(header, [cell.strip() for cell in cells]))
        answer = row[answer_column].lower()
        if answer not in YES | NO:
            raise LoadError(
                "Ответы, строка {}: непонятное значение «{}». Нужно 1 или 0.".format(
                    line_number, row[answer_column]
                )
            )
        if row[ID_COLUMN] in answers:
            raise LoadError(
                "Ответы, строка {}: операция {} уже была выше.".format(
                    line_number, row[ID_COLUMN]
                )
            )
        answers[row[ID_COLUMN]] = (answer in YES, row.get("scheme", ""))
    return answers


def compare(scored, answers):
    """Операции, которых нет в ответах, считаются честными."""
    known = [answers.get(name, (False, "")) for name in scored[ID_COLUMN]]
    table = scored.copy()
    table["is_scheme"] = [is_scheme for is_scheme, _ in known]
    table["kind"] = [
        kind or (SCHEME_KIND if is_scheme else ORDINARY_KIND)
        for is_scheme, kind in known
    ]
    table["is_marked"] = table["risk_score"] >= HIGH
    hidden = int(table["is_scheme"].sum())
    if not hidden:
        raise LoadError(
            "В ответах нет ни одной операции из схем, которая есть в загруженном "
            "файле. Проверьте, что ответы именно к нему."
        )
    return Quality(
        table=table,
        hidden=hidden,
        marked=int(table["is_marked"].sum()),
        found=int((table["is_scheme"] & table["is_marked"]).sum()),
    )


def comparison_book(quality):
    """Все операции: что решила система, что на самом деле и чем это закончилось."""
    from openpyxl import Workbook

    order = {name: place for place, name in enumerate(RESULTS.values())}
    table = quality.table
    pairs = zip(table["is_scheme"], table["is_marked"])
    table = table.assign(result=[RESULTS[pair] for pair in pairs])
    # Внутри каждого итога порядок прежний: сверху самые рискованные.
    table = table.sort_values("result", key=lambda names: names.map(order), kind="stable")
    book = Workbook()
    sheet = book.active
    sheet.title = "Сравнение"
    fill_sheet(
        sheet,
        COLUMNS,
        (
            [
                row.transaction_id,
                row.result,
                row.risk_score,
                "схема" if row.is_scheme else "честная",
                row.kind,
                row.timestamp.to_pydatetime().replace(microsecond=0),
                row.sender_account,
                row.receiver_account,
                row.amount,
                row.reasons,
            ]
            for row in table.itertuples(index=False)
        ),
    )
    return save_book(book)
