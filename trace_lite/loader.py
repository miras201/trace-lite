"""Загрузка и проверка CSV с транзакциями.

Ошибка во всём файле (нет колонок, пустой файл) вызывает LoadError
с понятным текстом. Ошибка в одной строке не останавливает загрузку:
строка пропускается и попадает в список problems с причиной.
"""

import csv
import io
import math
import re
from dataclasses import dataclass
from datetime import datetime

import pandas as pd

REQUIRED_COLUMNS = [
    "transaction_id",
    "timestamp",
    "sender_account",
    "receiver_account",
    "amount",
    "channel",
    "city",
    "sender_account_age_days",
]

DATE_FORMATS = [
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%d.%m.%Y %H:%M:%S",
    "%d.%m.%Y %H:%M",
]

DELIMITERS = [",", ";", "\t"]
NOT_SPECIFIED = "не указано"


class LoadError(Exception):
    """Файл нельзя разобрать. Текст ошибки показывается пользователю."""


@dataclass
class LoadResult:
    transactions: pd.DataFrame
    problems: pd.DataFrame


def load_transactions(raw):
    """Принимает содержимое файла в байтах, возвращает LoadResult."""
    header, lines = split_lines(raw)
    positions = _find_columns(header)

    good_rows = []
    problems = []
    seen_ids = set()
    for line_number, cells in lines:
        if len(cells) != len(header):
            reasons = ["число значений в строке не совпадает с числом колонок"]
        else:
            values = {}
            for name in REQUIRED_COLUMNS:
                values[name] = cells[positions[name]].strip()
            row, reasons = _parse_row(values)
            if not reasons and row["transaction_id"] in seen_ids:
                reasons = ["номер операции уже встречался выше"]
        if reasons:
            problems.append({"line": line_number, "reason": "; ".join(reasons)})
        else:
            seen_ids.add(row["transaction_id"])
            good_rows.append(row)

    if not good_rows:
        message = "В файле нет ни одной корректной транзакции."
        if problems:
            message += " Первая ошибка, строка {}: {}.".format(
                problems[0]["line"], problems[0]["reason"]
            )
        raise LoadError(message)

    transactions = pd.DataFrame(good_rows, columns=REQUIRED_COLUMNS)
    transactions = transactions.sort_values(
        ["timestamp", "transaction_id"]
    ).reset_index(drop=True)
    return LoadResult(
        transactions=transactions,
        problems=pd.DataFrame(problems, columns=["line", "reason"]),
    )


def summarize(transactions):
    """Числа для верхней строки экрана «Данные»."""
    accounts = set(transactions["sender_account"])
    accounts.update(transactions["receiver_account"])
    return {
        "transactions": len(transactions),
        "accounts": len(accounts),
        "total_amount": transactions["amount"].sum(),
        "first": transactions["timestamp"].min(),
        "last": transactions["timestamp"].max(),
    }


def _decode(raw):
    if not raw.strip():
        raise LoadError("Файл пустой.")
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        # Так сохраняет Excel, если выбрать «Текст в Юникоде».
        return raw.decode("utf-16", errors="replace")
    # Excel на Windows часто сохраняет CSV в cp1251, а не в UTF-8.
    for encoding in ["utf-8-sig", "cp1251"]:
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise LoadError("Не удалось прочитать текст. Сохраните файл как CSV в UTF-8.")


def split_lines(raw):
    """Возвращает заголовок и строки CSV вместе с их номерами."""
    text = _decode(raw)
    first_line = text.lstrip().splitlines()[0]
    delimiter = max(DELIMITERS, key=first_line.count)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    header = None
    lines = []
    try:
        for cells in reader:
            if not any(cell.strip() for cell in cells):
                continue
            if header is None:
                header = [cell.strip().lower() for cell in cells]
            else:
                lines.append((reader.line_num, cells))
    except csv.Error:
        raise LoadError("Это не похоже на CSV-файл. Проверьте, что выбран нужный файл.")
    if header is None:
        raise LoadError("Файл пустой.")
    return header, lines


def _find_columns(header):
    missing = [name for name in REQUIRED_COLUMNS if name not in header]
    if missing:
        raise LoadError("В файле не хватает колонок: {}.".format(", ".join(missing)))
    return {name: header.index(name) for name in REQUIRED_COLUMNS}


def _parse_row(values):
    reasons = []
    if not values["transaction_id"]:
        reasons.append("нет номера операции")
    if not values["sender_account"] or not values["receiver_account"]:
        reasons.append("не указан счёт отправителя или получателя")

    timestamp = _parse_date(values["timestamp"])
    if timestamp is None:
        reasons.append("непонятная дата «{}»".format(values["timestamp"]))

    amount = _parse_number(values["amount"])
    if amount is None or amount <= 0:
        reasons.append("сумма должна быть числом больше нуля")

    age = _parse_number(values["sender_account_age_days"])
    if age is None or age < 0:
        reasons.append("возраст счёта должен быть числом от нуля")

    row = {
        "transaction_id": values["transaction_id"],
        "timestamp": timestamp,
        "sender_account": values["sender_account"],
        "receiver_account": values["receiver_account"],
        "amount": amount,
        "channel": values["channel"].lower() or NOT_SPECIFIED,
        "city": values["city"] or NOT_SPECIFIED,
        "sender_account_age_days": age,
    }
    return row, reasons


def _parse_date(text):
    for date_format in DATE_FORMATS:
        try:
            return datetime.strptime(text, date_format)
        except ValueError:
            continue
    return None


def _parse_number(text):
    """Понимает 49900, «49 900», 49900,50 и 1,250,000.00."""
    text = re.sub(r"\s", "", text)
    if "." in text or re.fullmatch(r"\d{1,3}(,\d{3})+", text):
        text = text.replace(",", "")
    else:
        text = text.replace(",", ".")
    try:
        number = float(text)
    except ValueError:
        return None
    if not math.isfinite(number):
        return None
    return number
