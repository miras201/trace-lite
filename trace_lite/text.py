"""Единый вид чисел и времени во всём приложении."""

import re


def format_number(value):
    return "{:,.0f}".format(value).replace(",", " ")


def format_money(value):
    return "{} ₸".format(format_number(value))


def format_duration(delta):
    minutes = max(1, round(delta.total_seconds() / 60))
    if minutes < 60:
        return "{} мин".format(minutes)
    hours, minutes = divmod(minutes, 60)
    if minutes == 0:
        return "{} ч".format(hours)
    return "{} ч {} мин".format(hours, minutes)


def first_up(text):
    """Первая буква большая, остальные как были."""
    return text[:1].upper() + text[1:]


def plural(number, one, few, many):
    """1 счёт, 2 счёта, 5 счетов."""
    if number % 10 == 1 and number % 100 != 11:
        return one
    if number % 10 in (2, 3, 4) and number % 100 not in (12, 13, 14):
        return few
    return many


def keep_numbers_whole(text):
    """Неразрывные пробелы: «207 700 ₸» не разбивается на две строки."""
    return re.sub(r"(?<=\d) (?=\d{3}|₸)", "\u00a0", text)
