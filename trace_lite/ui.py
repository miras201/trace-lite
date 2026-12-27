"""Общие части экранов."""

from html import escape

LEVEL_COLORS = {"высокий": "red", "средний": "orange", "низкий": "gray"}


def reasons_html(text):
    """Каждая причина на своей строке, между причинами линия."""
    lines = []
    for number, reason in enumerate(text.split("\n")):
        border = "" if number == 0 else "border-top: 1px solid rgba(128, 128, 128, 0.35);"
        # Номера счетов приходят из чужого файла, поэтому текст экранируется.
        lines.append(
            '<div style="padding: 6px 0; {}">{}</div>'.format(border, escape(reason))
        )
    return "".join(lines)
