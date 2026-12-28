"""Таблицы Excel: общий вид листа, ширина колонок, даты и суммы.

Файл собирает openpyxl. Если его нет, остальное приложение работает.
"""

from io import BytesIO
from math import ceil

from trace_lite.scoring import HIGH, MEDIUM
from trace_lite.text import keep_numbers_whole

HEADER_FILL = "1F2937"
LEVEL_FILL = {"высокий": "F6D5D8", "средний": "FBE3C4"}
FONT = "Calibri"
# Пробелы между тысячами Excel ставит сам, по языку компьютера.
MONEY = '#,##0 "₸"'
DATE = "dd.mm.yyyy hh:mm"
LINE_HEIGHT = 15
MAX_HEIGHT = 400


def save_book(book):
    data = BytesIO()
    book.save(data)
    return data.getvalue()


def fit_to_page(sheet):
    """При печати таблица занимает одну страницу в ширину."""
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True


def fill_sheet(sheet, columns, rows):
    """columns: название, ширина и формат числа или None."""
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    line = Side(style="thin", color="D5DAE1")
    for column, (title, width, _) in enumerate(columns, start=1):
        cell = write_cell(sheet, 1, column, title)
        cell.font = Font(name=FONT, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=HEADER_FILL)
        cell.alignment = Alignment(
            horizontal="center", vertical="center", wrap_text=True
        )
        sheet.column_dimensions[get_column_letter(column)].width = width
    sheet.row_dimensions[1].height = 32

    titles = [title for title, _, _ in columns]
    risk = titles.index("Риск") if "Риск" in titles else None
    count = 1
    for count, values in enumerate(rows, start=2):
        for column, value in enumerate(values, start=1):
            cell = write_cell(sheet, count, column, value)
            is_text = isinstance(value, str)
            is_count = not is_text and not columns[column - 1][2]
            cell.alignment = Alignment(
                horizontal="left" if is_text else "center" if is_count else "right",
                vertical="top",
                wrap_text=True,
                indent=1 if is_text else 0,
            )
            cell.border = Border(bottom=line)
            if columns[column - 1][2]:
                cell.number_format = columns[column - 1][2]
        sheet.row_dimensions[count].height = _row_height(columns, values)
        if risk is not None and values[risk] >= MEDIUM:
            level = "высокий" if values[risk] >= HIGH else "средний"
            sheet.cell(count, risk + 1).fill = PatternFill(
                "solid", fgColor=LEVEL_FILL[level]
            )
            sheet.cell(count, risk + 1).font = Font(name=FONT, bold=True)
    # Шапка и номер счёта остаются на месте при прокрутке.
    sheet.freeze_panes = "C2"
    sheet.auto_filter.ref = "A1:{}{}".format(get_column_letter(len(columns)), count)
    fit_to_page(sheet)
    sheet.print_title_rows = "1:1"


def _row_height(columns, values):
    """Не каждая программа сама подбирает высоту строки под длинный текст."""
    lines = 1
    for (_, width, _), value in zip(columns, values):
        if isinstance(value, str):
            parts = value.split("\n")
            lines = max(lines, sum(ceil(max(len(part), 1) / width) for part in parts))
    return min(LINE_HEIGHT * lines + 3, MAX_HEIGHT)


def write_cell(sheet, row, column, value):
    """Чужой текст пишем как текст: «=1+1» не должно стать формулой."""
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, str):
        value = keep_numbers_whole(ILLEGAL_CHARACTERS_RE.sub("", value))
    cell = sheet.cell(row, column, value)
    if isinstance(value, str) and cell.data_type == "f":
        cell.data_type = "s"
    return cell
