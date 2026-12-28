"""Страница PDF-отчёта: заголовки, таблицы, рисунок схемы, место для решения."""

from collections import Counter
from datetime import datetime
from math import hypot
from pathlib import Path

from fpdf import FPDF

from trace_lite import VERSION
from trace_lite.graph import place_scheme, scheme_roles
from trace_lite.reviews import OUTCOMES
from trace_lite.text import format_money, keep_numbers_whole

FONTS = Path(__file__).parent / "fonts"
FILL = {"высокий": (198, 47, 59), "средний": (217, 119, 6), "низкий": (100, 116, 139)}
RED = (198, 47, 59)
DARK = (31, 41, 55)
GRAY = (107, 114, 128)
COMMENT_FILL = (253, 240, 241)
MAIN_FILL = (243, 244, 246)
NODE = 4.6
MARK_WIDTH = 6
# Заголовок не остаётся внизу страницы один: под ним должно быть место.
ROOM_UNDER_TITLE = 26
LIMITS = (
    "Ограничения. Система видит только движение денег: сумму, время, город и "
    "канал. Причину перевода она не знает и может ошибаться. Владелец счёта сам "
    "может быть жертвой. Решение принимает аналитик."
)


class Report(FPDF):
    def __init__(self):
        super().__init__(format="A4")
        self.add_font("DejaVu", "", str(FONTS / "DejaVuSans.ttf"))
        self.add_font("DejaVu", "B", str(FONTS / "DejaVuSans-Bold.ttf"))
        self.set_margins(15, 15)
        self.set_auto_page_break(True, 18)

    def footer(self):
        self.set_y(-13)
        self.set_font("DejaVu", size=8)
        self.set_text_color(*GRAY)
        text = "TRACE Lite. Подсказка для проверки, а не доказательство вины. Стр. {}"
        self.cell(0, 5, text.format(self.page_no()), align="C")

    def start(self, title, source):
        self.add_page()
        self.set_font("DejaVu", "B", 18)
        self.set_text_color(*DARK)
        self.multi_cell(0, 9, title, align="L", new_x="LMARGIN", new_y="NEXT")
        created = datetime.now().strftime("%d.%m.%Y %H:%M")
        text = "Создан {}. Файл {}. Версия правил {}."
        self.text_line(text.format(created, source, VERSION), 9, GRAY)

    def title_line(self, text, room=ROOM_UNDER_TITLE):
        """room: сколько места должно быть под заголовком на этой странице."""
        if self.get_y() + 10 + room > self.h - self.b_margin:
            self.add_page()
        self.ln(3)
        self.set_font("DejaVu", "B", 13)
        self.set_text_color(*DARK)
        self.multi_cell(0, 7, text, align="L", new_x="LMARGIN", new_y="NEXT")

    def text_line(self, text, size=10.5, color=DARK, mark=""):
        """mark: точка или клетка слева, строки текста под неё не заходят."""
        self.set_font("DejaVu", size=size)
        self.set_text_color(*color)
        text = keep_numbers_whole(text)
        lines = self.multi_cell(
            self.epw - MARK_WIDTH if mark else 0, 5.8, text, dry_run=True, output="LINES"
        )
        if self.will_page_break(5.8 * min(len(lines), 5)):
            self.add_page()
        if mark:
            self.cell(MARK_WIDTH, 5.8, mark)
        self.multi_cell(0, 5.8, text, align="L", new_x="LMARGIN", new_y="NEXT")

    def comment_box(self, text):
        """Слова аналитика на цветном фоне с красной чертой слева."""
        self._box(text, 11.5, COMMENT_FILL, RED)

    def main_box(self, lines):
        """Главное в начале отчёта: его прочитает и тот, кто не читает дальше."""
        self.ln(2)
        self._box("\n".join(lines), 11, MAIN_FILL, DARK)

    def _box(self, text, size, fill, line):
        self.set_font("DejaVu", size=size)
        self.set_text_color(*DARK)
        self.set_fill_color(*fill)
        self.set_draw_color(*line)
        self.set_line_width(0.8)
        self.multi_cell(
            0,
            6.4,
            keep_numbers_whole(text),
            border="L",
            fill=True,
            align="L",
            padding=(2, 3, 2, 4),
            markdown=False,
            new_x="LMARGIN",
            new_y="NEXT",
        )
        self.set_line_width(0.2)

    def bullets(self, lines):
        for line in lines:
            self.text_line(line, mark="•")

    def checks(self, lines):
        """Список дел: клетку можно отметить ручкой."""
        for line in lines:
            self.text_line(line, mark="☐")

    def decision(self, outcome):
        """Решение и подпись. outcome: итог, который аналитик выбрал на сайте."""
        # Решение, подпись и ограничения стоят вместе, на одной странице.
        self.title_line("Решение аналитика", room=45)
        self.text_line(
            "      ".join(
                "{} {}".format("☒" if name.lower() == outcome.lower() else "☐", name)
                for name in OUTCOMES
            )
        )
        self.ln(5)
        self.text_line(
            "Аналитик ______________________    Дата ______________    "
            "Подпись ______________"
        )
        self.ln(3)
        self.text_line(LIMITS, 8.5, GRAY)

    def rows(self, header, rows, widths):
        self.set_font("DejaVu", size=9)
        self.set_text_color(*DARK)
        self.set_draw_color(200, 205, 212)
        self.set_fill_color(255, 255, 255)
        with self.table(col_widths=widths, line_height=5.6, text_align="LEFT") as table:
            for values in [header] + rows:
                line = table.row()
                for value in values:
                    line.cell(value)


def scheme_height(transfers, account):
    ys = [y for _, y in place_scheme(transfers, account).values()]
    return max(26, min(130, (max(ys) - min(ys)) * 0.17 + 26))


def draw_scheme(pdf, account, scheme, transfers, accounts):
    """account: чей узел обвести. Место под рисунок проверяет заголовок."""
    places = place_scheme(transfers, account)
    xs = [x for x, _ in places.values()]
    ys = [y for _, y in places.values()]
    height = scheme_height(transfers, account)
    top = pdf.get_y() + 4
    width = pdf.epw - 36
    step_x = width / (max(xs) - min(xs)) if max(xs) > min(xs) else 0
    step_y = (height - 24) / (max(ys) - min(ys)) if max(ys) > min(ys) else 0
    points = {}
    for name, (x, y) in places.items():
        points[name] = (
            pdf.l_margin + 18 + (x - min(xs)) * step_x,
            top + 7 + (max(ys) - y) * step_y,
        )

    pairs = {}
    for row in transfers:
        pairs.setdefault((row.sender_account, row.receiver_account), []).append(row)
    columns = Counter(x for x, _ in places.values())
    crowded = max(columns.values()) > 4
    for (sender, receiver), rows in pairs.items():
        if sender != receiver:
            label = format_money(sum(row.amount for row in rows))
            if len(rows) > 1:
                label += ", {} шт.".format(len(rows))
            _draw_arrow(pdf, points[sender], points[receiver], label, crowded)

    roles = scheme_roles(scheme)
    for name, (x, y) in points.items():
        row = accounts.loc[name]
        pdf.set_fill_color(*FILL[row["level"]])
        pdf.set_draw_color(*(DARK if name == account else (255, 255, 255)))
        pdf.set_line_width(0.9 if name == account else 0.2)
        pdf.ellipse(x - NODE, y - NODE, 2 * NODE, 2 * NODE, style="DF")
        _centered(pdf, x, y - 2, str(row["risk_score"]), 8, (255, 255, 255), "B")
        style = "B" if name == account else ""
        if columns[places[name][0]] > 4:
            # Узлы стоят вплотную, поэтому номер сбоку, а не снизу.
            side = -1 if places[name][0] == min(xs) else 1
            _centered(pdf, x + side * (NODE + 8), y - 1.8, name, 7, DARK, style)
            continue
        _centered(pdf, x, y + NODE + 0.3, name, 7, DARK, style)
        if roles.get(name):
            _centered(pdf, x, y + NODE + 3.6, roles[name], 6.5, GRAY)
    pdf.set_line_width(0.2)
    pdf.set_y(max(y for _, y in points.values()) + NODE + 7)


def _draw_arrow(pdf, start, end, label, crowded):
    length = hypot(end[0] - start[0], end[1] - start[1])
    if length <= 2 * NODE:
        return
    unit = ((end[0] - start[0]) / length, (end[1] - start[1]) / length)
    begin = (start[0] + unit[0] * (NODE + 0.6), start[1] + unit[1] * (NODE + 0.6))
    tip = (end[0] - unit[0] * (NODE + 0.6), end[1] - unit[1] * (NODE + 0.6))
    pdf.set_draw_color(*RED)
    pdf.set_fill_color(*RED)
    pdf.set_line_width(0.5)
    pdf.line(*begin, *tip)
    back = (tip[0] - unit[0] * 2.4, tip[1] - unit[1] * 2.4)
    side = (-unit[1] * 1.2, unit[0] * 1.2)
    pdf.polygon(
        [tip, (back[0] + side[0], back[1] + side[1]), (back[0] - side[0], back[1] - side[1])],
        style="F",
    )
    share = 0.3 if crowded else 0.5
    x = start[0] + (end[0] - start[0]) * share
    y = start[1] + (end[1] - start[1]) * share
    _centered(pdf, x, y - 4.2, label, 6.8, RED, background=True)


def _centered(pdf, x, y, text, size, color, style="", background=False):
    pdf.set_font("DejaVu", style, size)
    pdf.set_text_color(*color)
    width = pdf.get_string_width(text) + 1
    pdf.set_xy(x - width / 2, y)
    if background:
        pdf.set_fill_color(255, 255, 255)
    pdf.cell(width, 3.6, text, align="C", fill=background)
