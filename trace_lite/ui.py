"""Общие части экранов."""

import re
import time
from base64 import b64encode
from html import escape

import streamlit as st

from trace_lite.motion import prepare_motion
from trace_lite.text import format_number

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


def risk_bar_html(counts):
    """Сколько операций каждого уровня, одной полосой. counts: уровень -> число."""
    levels = [("низкий", "Низкий"), ("средний", "Средний"), ("высокий", "Высокий")]
    pieces, legend = [], []
    for level, title in levels:
        count = int(counts.get(level, 0))
        color = LEVEL_TEXT_COLORS[level]
        if count:
            # Даже 3 операции из тысячи должны быть видны.
            pieces.append(
                '<div style="flex: {} 1 6px; background: {};"></div>'.format(count, color)
            )
        legend.append(
            '<span><i style="display: inline-block; width: 10px; height: 10px; '
            'border-radius: 2px; margin-right: 6px; background: {};"></i>'
            "{} <b>{}</b></span>".format(color, title, format_number(count))
        )
    return (
        '<div style="margin: 8px 0 12px;"><div style="margin-bottom: 8px;">'
        "Операции по уровню риска</div>"
        '<div style="display: flex; gap: 2px; height: 12px; border-radius: 4px; '
        'overflow: hidden;">{}</div>'
        '<div style="display: flex; flex-wrap: wrap; gap: 4px 24px; margin-top: 8px;">'
        "{}</div></div>"
    ).format("".join(pieces), "".join(legend))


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
    border-color: #C62F3B;
    box-shadow: inset 0 0 0 1px #C62F3B;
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
/* Подписи загрузчика файлов у Streamlit только на английском. */
[data-testid="stFileUploaderDropzone"] > span button p,
[data-testid="stFileUploaderDropzoneInstructions"] span {
    font-size: 0;
}
[data-testid="stFileUploaderDropzone"] > span button p::after {
    content: "Выбрать файл";
    font-size: 1rem;
}
[data-testid="stFileUploaderDropzoneInstructions"] span::after {
    content: "или перетащите CSV сюда";
    font-size: 0.875rem;
}
/* Без своего фона браузер на обычном экране рисует всю страницу заново на каждый
   шаг колеса. С непрозрачным фоном он сдвигает уже готовую картинку. */
[data-testid="stMain"], .st-key-chat-talk {
    background-color: #FFFFFF;
}
/* Сверху у Streamlit много пустого места, а карточки рисков уходят под экран. */
[data-testid="stMainBlockContainer"] {
    padding-top: 2.5rem;
}
.st-key-warm-up {
    display: none;
}
</style>
"""


def apply_styles():
    """Стили и движение. Стили отдаём вместе со скриптом, отдельно нельзя.

    Блок из одних стилей Streamlit кладёт туда же, где показывает st.toast, и первое
    всплывающее сообщение стирало их: у отмеченных карточек пропадала красная рамка.
    """
    prepare_motion(STYLES)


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
