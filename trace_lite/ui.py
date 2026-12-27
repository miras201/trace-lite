"""Общие части экранов."""

import re
import time
from base64 import b64encode
from html import escape

import streamlit as st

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


LEVEL_TEXT_COLORS = {"высокий": "#C62F3B", "средний": "#B45309", "низкий": "#64748B"}


def card_html(row, subject, money, labels=(), calm=""):
    """Карточка риска одним блоком: так страница рисуется быстрее.

    calm: подпись, которая не требует внимания, она серая, остальные красные.
    """
    badges = "".join(_badge_html(text, calm) for text in labels)
    columns = [
        (90, _score_html(row)),
        (190, _lines_html(subject) + badges),
        (180, _lines_html(money)),
    ]
    cells = [
        '<div style="flex: 0 0 {}px; line-height: 1.6;">{}</div>'.format(width, content)
        for width, content in columns
    ]
    cells.append(
        '<div style="flex: 1 1 320px;">{}</div>'.format(reasons_html(row.reasons))
    )
    return '<div style="display: flex; flex-wrap: wrap; gap: 4px 16px;">{}</div>'.format(
        "".join(cells)
    )


def _score_html(row):
    return '<b style="color: {}; font-size: 1.25rem;">{}</b><br>{}'.format(
        LEVEL_TEXT_COLORS[row.level], row.risk_score, row.level
    )


def _lines_html(lines):
    return "<br>".join(escape(line) for line in lines)


def _badge_html(text, calm):
    color = "#64748B" if text.lower().endswith(calm) else "#C62F3B"
    return (
        '<div style="margin-top: 6px;"><span style="display: inline-block; '
        'background: {}; color: white; line-height: 1.35; border-radius: 4px; '
        'padding: 3px 8px;">{}</span></div>'
    ).format(color, escape(text))


# Отмеченные карточки выделены красным. Крестики Streamlit очень маленькие:
# вид не меняем, но вокруг каждого есть невидимая область для нажатия.
STYLES = """
<style>
[class*="st-key-marked-card"] {
    border: 2px solid #C62F3B;
    background: rgba(198, 47, 59, 0.07);
}
[data-testid="stMultiSelect"] button[aria-label^="Remove"],
[data-testid="stMultiSelect"] [data-baseweb="tag"] [role="presentation"],
[data-testid="stMultiSelect"] button[aria-label="Clear all"],
[data-testid="stFileUploader"] button[aria-label^="Remove"] {
    position: relative;
}
[data-testid="stMultiSelect"] button[aria-label^="Remove"]::after,
[data-testid="stMultiSelect"] [data-baseweb="tag"] [role="presentation"]::after,
[data-testid="stFileUploader"] button[aria-label^="Remove"]::after {
    content: "";
    position: absolute;
    inset: -13px -9px;
}
[data-testid="stMultiSelect"] button[aria-label="Clear all"]::after {
    content: "";
    position: absolute;
    inset: -8px 0 -8px -12px;
}
[data-testid="stMultiSelect"] span:has(> button[aria-label^="Remove"]) {
    overflow: visible;
}
</style>
"""

SCROLL_TO_TOP = """
<script>
/* Streamlit может выполнить скрипт повторно, поэтому номер запоминается. */
if (window.traceLiteScroll !== "{0}") {{
    window.traceLiteScroll = "{0}";
    for (const delay of [0, 150, 500]) {{
        setTimeout(() => {{
            const page = document.querySelector('[data-testid="stMain"]');
            if (page) {{ page.scrollTo(0, 0); }}
        }}, delay);
    }}
}}
</script>
"""


def apply_styles():
    st.html(STYLES)


def scroll_to_top_on_new_screen(screen):
    """Streamlit оставляет прокрутку от прошлого экрана, поэтому поднимаем сами."""
    if st.session_state.get("shown_screen") != screen:
        st.session_state["shown_screen"] = screen
        st.session_state["scrolls"] = time.time_ns()
    st.html(
        SCROLL_TO_TOP.format(st.session_state["scrolls"]),
        unsafe_allow_javascript=True,
    )


START_DOWNLOAD = """
<script>
/* Streamlit может выполнить скрипт повторно, поэтому номер запоминается. */
if (window.traceLiteDownload !== "{0}") {{
    window.traceLiteDownload = "{0}";
    const bytes = Uint8Array.from(atob("{1}"), (char) => char.charCodeAt(0));
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([bytes], {{type: "{2}"}}));
    link.download = "{3}";
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
}}
</script>
"""


def start_download(data, name, mime):
    """Отдаёт файл, собранный уже после нажатия.

    Обычная кнопка скачивания берёт файл, готовый до нажатия, и в него
    не попадает только что написанный текст. В имени файла допустимы
    только буквы, цифры, точка, дефис и подчёркивание.
    """
    st.html(
        START_DOWNLOAD.format(
            time.time_ns(),
            b64encode(data).decode("ascii"),
            mime,
            re.sub(r"[^\w.-]", "_", name),
        ),
        unsafe_allow_javascript=True,
    )
