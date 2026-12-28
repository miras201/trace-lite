"""Рабочий список для Excel: кого проверить, почему, где деньги и что решили.

Файл собирает openpyxl. Если его нет, остальное приложение работает.
"""

from collections import defaultdict
from io import BytesIO
from math import ceil

from trace_lite import VERSION
from trace_lite.money import money_text
from trace_lite.report import checks_of, distinct_schemes
from trace_lite.reviews import OUTCOMES
from trace_lite.scoring import HIGH, MEDIUM, weight_of
from trace_lite.text import first_up, keep_numbers_whole

HEADER_FILL = "1F2937"
LEVEL_FILL = {"высокий": "F6D5D8", "средний": "FBE3C4"}
FONT = "Calibri"
# Пробелы между тысячами Excel ставит сам, по языку компьютера.
MONEY = '#,##0 "₸"'
DATE = "dd.mm.yyyy hh:mm"
LINE_HEIGHT = 15
MAX_HEIGHT = 400

# Колонки листов: название, ширина, формат числа.
ACCOUNT_COLUMNS = [
    ("№", 5, None),
    ("Счёт", 13, None),
    ("Риск", 7, None),
    ("Группа", 9, None),
    ("Роль в группе", 20, None),
    ("Осталось из схемы", 18, MONEY),
    ("Получил всего", 16, MONEY),
    ("Отправил всего", 16, MONEY),
    ("Почему", 70, None),
    ("Что проверить", 50, None),
    ("Итог проверки", 20, None),
    ("Комментарий", 40, None),
]
TRANSFER_COLUMNS = [
    ("№", 5, None),
    ("Операция", 12, None),
    ("Риск", 7, None),
    ("Дата и время", 17, DATE),
    ("Отправитель", 15, None),
    ("Получатель", 15, None),
    ("Сумма", 16, MONEY),
    ("Группа", 9, None),
    ("Почему", 80, None),
    ("Отмечена", 12, None),
]
GROUP_COLUMNS = [
    ("Группа", 9, None),
    ("Счетов", 9, None),
    ("Операций", 11, None),
    ("Вошло денег", 16, MONEY),
    ("Осталось на счетах", 19, MONEY),
    ("С кого начать", 15, None),
    ("Что произошло", 80, None),
    ("Где деньги", 60, None),
]


def build_worklist(scored, accounts, groups, findings, review, source):
    """review: отметки, итоги и комментарии аналитика. Возвращает файл .xlsx."""
    from openpyxl import Workbook

    book = Workbook()
    summary = book.active
    summary.title = "Сводка"
    _fill_summary(summary, scored, accounts, groups, review, source)

    group_of, left = {}, {}
    for number, group in enumerate(groups, start=1):
        for name in group.accounts:
            group_of[name] = (number, group.role_of(name))
        for holder in group.money.holders:
            left[holder.account] = holder.amount

    sheet = book.create_sheet("Счета")
    rows = list(_account_rows(accounts, group_of, left, findings, review))
    _fill(sheet, ACCOUNT_COLUMNS, rows)
    _add_choice(sheet, len(rows))
    _fill(
        book.create_sheet("Операции"),
        TRANSFER_COLUMNS,
        _transfer_rows(scored, groups, review["marked_transfers"]),
    )
    _fill(book.create_sheet("Группы"), GROUP_COLUMNS, _group_rows(groups))
    data = BytesIO()
    book.save(data)
    return data.getvalue()


def _account_rows(accounts, group_of, left, findings, review):
    """Счета с риском от 40 и те, по которым аналитик уже что-то решил."""
    by_account = defaultdict(list)
    for finding in findings:
        for name in finding.accounts:
            by_account[name].append(finding)
    touched = set(review["labels"]) | set(review["comments"])
    number = 0
    for row in accounts.itertuples(index=False):
        if row.risk_score < MEDIUM and row.account not in touched:
            continue
        number += 1
        group, role = group_of.get(row.account, (None, ""))
        yield [
            number,
            row.account,
            row.risk_score,
            group,
            role,
            left.get(row.account),
            row.received,
            row.sent,
            row.reasons,
            _checks_text(by_account[row.account], row.account),
            review["labels"].get(row.account, "").capitalize(),
            review["comments"].get(row.account, ""),
        ]


def _checks_text(schemes, account):
    """Сначала дела по самой сильной схеме, как на экране графа."""
    schemes = sorted(
        schemes, key=lambda item: (weight_of(item), len(item.reasons)), reverse=True
    )
    return "\n".join(checks_of(distinct_schemes(schemes, account)))


def _transfer_rows(scored, groups, marked):
    group_of = {
        name: number
        for number, group in enumerate(groups, start=1)
        for name in group.core_ids
    }
    risky = (scored["risk_score"] >= MEDIUM) | scored["transaction_id"].isin(marked)
    for number, row in enumerate(scored[risky].itertuples(index=False), start=1):
        yield [
            number,
            row.transaction_id,
            row.risk_score,
            row.timestamp.to_pydatetime().replace(microsecond=0),
            row.sender_account,
            row.receiver_account,
            row.amount,
            group_of.get(row.transaction_id),
            row.reasons,
            "да" if row.transaction_id in marked else "",
        ]


def _group_rows(groups):
    for number, group in enumerate(groups, start=1):
        yield [
            number,
            len(group.accounts),
            len(group.core_ids),
            group.amount,
            group.money.left,
            group.centre,
            "\n".join(group.story),
            first_up(money_text(group.money)),
        ]


def _fill_summary(sheet, scored, accounts, groups, review, source):
    from openpyxl.styles import Alignment, Font

    lines = [
        ("Рабочий список TRACE Lite", ""),
        ("Файл", source),
        ("Версия правил", VERSION),
        ("Операций с высоким риском", int((scored["risk_score"] >= HIGH).sum())),
        ("Счетов с высоким риском", int((accounts["risk_score"] >= HIGH).sum())),
        ("Связанных групп", len(groups)),
        ("Вошло денег в группы, ₸", sum(group.amount for group in groups)),
        ("Не меньше осталось на счетах, ₸", sum(group.money.left for group in groups)),
        ("Счетов с отметкой или итогом", len(review["labels"])),
        ("", ""),
        ("Как пользоваться", "Идите по листу «Счета» сверху вниз."),
        ("", "Итог выбирается из списка в ячейке, комментарий пишется рядом."),
        ("", "Правки в этом файле на сайт не переносятся."),
        ("Важно", "Оценка показывает, что проверить первым. Она не доказывает вину."),
        ("", "Остаток посчитан только по переводам из этого файла."),
    ]
    for number, line in enumerate(lines, start=1):
        for column, value in enumerate(line, start=1):
            cell = _write(sheet, number, column, value)
            cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
            if isinstance(value, float):
                cell.number_format = "#,##0"
        sheet.cell(number, 1).font = Font(
            name=FONT, bold=True, size=16 if number == 1 else 11
        )
    sheet.column_dimensions["A"].width = 36
    sheet.column_dimensions["B"].width = 70
    _fit_to_page(sheet)


def _fit_to_page(sheet):
    """При печати таблица занимает одну страницу в ширину."""
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True


def _fill(sheet, columns, rows):
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    line = Side(style="thin", color="D5DAE1")
    for column, (title, width, _) in enumerate(columns, start=1):
        cell = _write(sheet, 1, column, title)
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
            cell = _write(sheet, count, column, value)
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
    _fit_to_page(sheet)
    sheet.print_title_rows = "1:1"


def _row_height(columns, values):
    """Не каждая программа сама подбирает высоту строки под длинный текст."""
    lines = 1
    for (_, width, _), value in zip(columns, values):
        if isinstance(value, str):
            parts = value.split("\n")
            lines = max(lines, sum(ceil(max(len(part), 1) / width) for part in parts))
    return min(LINE_HEIGHT * lines + 3, MAX_HEIGHT)


def _write(sheet, row, column, value):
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


def _add_choice(sheet, count):
    """В колонке «Итог проверки» решение выбирают из списка."""
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    if not count:
        return
    titles = [title for title, _, _ in ACCOUNT_COLUMNS]
    letter = get_column_letter(titles.index("Итог проверки") + 1)
    choice = DataValidation(
        type="list",
        formula1='"{}"'.format(",".join(["Отмечен"] + OUTCOMES)),
        allow_blank=True,
    )
    sheet.add_data_validation(choice)
    choice.add("{0}2:{0}{1}".format(letter, count + 1))
