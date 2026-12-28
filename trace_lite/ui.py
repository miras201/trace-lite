"""Общие части экранов."""

import re
import time
from base64 import b64encode
from html import escape

import streamlit as st

from trace_lite.text import keep_numbers_whole

LEVEL_CLASSES = {"высокий": "high", "средний": "medium", "низкий": "low"}


def reasons_html(text):
    """Каждая причина на своей строке, между причинами линия."""
    # Номера счетов приходят из чужого файла, поэтому текст экранируется.
    lines = [
        "<li>{}</li>".format(escape(reason))
        for reason in keep_numbers_whole(text).split("\n")
    ]
    return '<ul class="trace-reasons">{}</ul>'.format("".join(lines))


def card_html(row, subject, money, labels=(), calm=""):
    """Строка риска одним блоком: так страница рисуется быстрее.

    money: второй столбец, его может не быть, тогда причинам больше места.
    calm: подпись, которая не требует внимания, она серая, остальные красные.
    """
    badges = "".join(_badge_html(text, calm) for text in labels)
    cells = [
        score_html(row.risk_score, row.level),
        "<div>{}{}</div>".format(_lines_html(subject), badges),
        "<div>{}</div>".format(_lines_html(money)) if money else "",
        reasons_html(row.reasons),
    ]
    kind = "trace-row" if money else "trace-row trace-short"
    return '<div class="{}">{}</div>'.format(kind, "".join(cells))


def score_html(score, level):
    return '<div class="trace-score {}"><b>{}</b><br>{}</div>'.format(
        LEVEL_CLASSES[level], score, level
    )


def _lines_html(lines):
    return "<br>".join(escape(line) for line in lines)


def _badge_html(text, calm):
    kind = "low" if text.lower().endswith(calm) else "high"
    return '<br><span class="trace-badge {}">{}</span>'.format(kind, escape(text))


# Цвета и шрифты приложения заданы в .streamlit/config.toml, здесь только то,
# чего нет в настройках темы.
STYLES = """
<style>
.high { --risk: #F0736A; }
.medium { --risk: #E6B84C; }
.low { --risk: #A5A293; }
[data-testid="stHeader"] { background: transparent; pointer-events: none; }
[data-testid="stHeader"] button { pointer-events: auto; }
[data-testid="stMainBlockContainer"] { padding-left: 3rem; padding-right: 3rem; }
button[kind="primary"] { color: #24251F; }
button[kind="primary"]:hover { color: #24251F; background: #D6FF83; border-color: #D6FF83; }
[data-testid="stPlotlyChart"], .stCustomComponentV1 { border-radius: 10px; overflow: hidden; }

.st-key-topbar { padding-bottom: 14px; border-bottom: 1px solid #4B4C41; }
.trace-brand { display: flex; align-items: baseline; gap: 12px; margin-right: 12px; white-space: nowrap; }
.trace-brand b { font-size: 1.5rem; font-weight: 600; }
.trace-brand span { color: #A5A293; font-size: .9rem; }

.st-key-start { background: #EAE6DA; border-radius: 10px; padding: 24px; }
.st-key-start :is(p, label, small, span) { color: #24251F; }
.st-key-start [data-testid="stFileUploaderDropzone"] { background: #F5F2E9; border: 1px dashed #8C8B79; }
.st-key-start [data-testid="stFileUploader"] button { background: transparent; border-color: #8C8B79; color: #24251F; }
.st-key-start [data-testid="stFileUploader"] button:hover { background: #DEDACB; border-color: #24251F; }
/* Streamlit пишет подписи загрузки по-английски и не даёт их поменять. */
[data-testid="stFileUploaderDropzone"] button p, [data-testid="stFileUploaderDropzoneInstructions"] span { font-size: 0; }
[data-testid="stFileUploaderDropzone"] button p::after { content: "Выбрать файл"; font-size: 1rem; }
[data-testid="stFileUploaderDropzoneInstructions"] span::after { content: "или перетащите сюда CSV до 200 МБ"; font-size: .9rem; }

.trace-path { display: flex; padding: 44px 32px; border-radius: 10px; background: #EAE6DA; color: #24251F; line-height: 1.45; text-align: center; }
.trace-node { flex: none; width: 124px; }
.trace-node b { display: grid; place-items: center; width: 56px; height: 56px; margin: 0 auto 8px; border-radius: 50%; background: #B93A32; color: white; font-weight: 500; }
.trace-arrow { position: relative; flex: 1; display: grid; place-items: center; height: 56px; margin: 0 -30px; color: #A8322B; font-size: .9rem; }
.trace-arrow::before { content: ""; position: absolute; inset: 50% 8px auto 0; border-top: 3px solid; }
.trace-arrow::after { content: ""; position: absolute; right: 0; border: 7px solid transparent; border-left: 13px solid; border-right: 0; }
.trace-arrow span { position: relative; padding: 0 8px; background: #EAE6DA; }

.trace-row { display: grid; grid-template-columns: 90px 210px 180px minmax(0, 1fr); gap: 4px 20px; line-height: 1.6; }
.trace-score { color: #A5A293; }
.trace-score b { color: var(--risk); font-size: 1.75rem; line-height: 1.2; font-weight: 600; }
.trace-short { grid-template-columns: 90px 210px minmax(0, 1fr); }
.trace-row .trace-reasons { list-style: none; margin: 0; padding: 0; }
.trace-row .trace-reasons li { margin: 0; padding: 6px 0; line-height: 1.5; border-top: 1px solid #4B4C41; }
.trace-row .trace-reasons li:first-child { padding-top: 0; border-top: 0; }
.trace-badge { display: inline-block; margin-top: 6px; padding: 2px 8px; border: 1px solid; border-radius: 6px; color: var(--risk); line-height: 1.4; }
[class*="st-key-marked-card"] { border-color: #F0736A; background: rgba(240, 115, 106, 0.09); }

.trace-result { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 20px; margin-bottom: 14px; line-height: 1.5; }
.trace-result b { display: block; font-weight: 600; }
.trace-result b:first-child { color: var(--risk, inherit); font-size: 2.6rem; line-height: 1.2; }
.trace-result span { color: #B8B4A6; }

[data-testid="stFileUploader"] button[aria-label^="Remove"] { position: relative; }
[data-testid="stFileUploader"] button[aria-label^="Remove"]::after { content: ""; position: absolute; inset: -13px -9px; }
.st-key-warm-up { display: none; }
@media (max-width: 1100px) {
    .trace-row, .trace-short { grid-template-columns: 80px minmax(0, 1fr) minmax(0, 1fr); }
    .trace-row .trace-reasons { grid-column: 1 / -1; }
}
@media (max-width: 800px) {
    [data-testid="stMainBlockContainer"] { padding-left: 1rem; padding-right: 1rem; }
    h1 { font-size: 2.1rem !important; }
    .st-key-topbar > div { flex: 1 1 100%; }
    .trace-path { flex-direction: column; align-items: center; gap: 12px; }
    .trace-arrow { flex: none; margin: 0; }
    .trace-arrow::before, .trace-arrow::after { display: none; }
}
</style>
"""


def apply_styles():
    st.html(STYLES)


def show_brand(place, version):
    place.html(
        '<div class="trace-brand"><b>TRACE Lite</b><span>версия {}</span></div>'.format(
            version
        ),
        width="content",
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
