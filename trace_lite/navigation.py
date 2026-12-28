"""Какой экран открыт: адрес страницы, кнопки браузера и прокрутка.

Открытый экран, группа и счёт записаны в адресе. Каждый переход попадает в
историю браузера, поэтому его кнопки «назад» и «вперёд» ходят по экранам,
а загруженный файл при этом остаётся на месте.
"""

import time
from urllib.parse import urlencode

import plotly.graph_objects as go
import streamlit as st

SCREEN_CODES = {
    "Данные": "data",
    "Риски": "risks",
    "Группы": "groups",
    "Находки": "findings",
    "Качество": "quality",
    "Отчёты": "reports",
}
SCREENS = list(SCREEN_CODES)
FIRST_SCREEN = SCREENS[0]

# Куда прокрутить страницу после перехода.
KEEP = "keep"  # остаться на той же высоте
START = "start"  # к началу нового экрана, меню вверху
RETURN = "return"  # туда, где экран оставили в прошлый раз

SCROLL = """
<script>
(() => {{
    const state = window.traceLite = window.traceLite || {{places: {{}}}};
    const page = document.querySelector('[data-testid="stMain"]');
    if (!page) {{ return; }}
    if (!state.ready) {{
        state.ready = true;
        const remember = () => {{ state.places[state.place] = state.page.scrollTop; }};
        const release = () => {{ state.hold = null; }};
        const quiet = {{capture: true, passive: true}};
        /* Высоту запоминаем до перехода: потом страница уже другая. */
        for (const name of ["pointerdown", "keydown", "popstate"]) {{
            window.addEventListener(name, remember, quiet);
        }}
        for (const name of ["pointerdown", "keydown", "wheel", "touchstart"]) {{
            window.addEventListener(name, release, quiet);
        }}
    }}
    state.page = page;
    /* Streamlit может выполнить скрипт повторно, поэтому номер запоминается. */
    if (state.visit === "{visit}") {{ return; }}
    const isFirst = state.visit === undefined;
    const before = state.places[state.place] ?? page.scrollTop;
    state.visit = "{visit}";
    state.place = "{place}";
    if (isFirst) {{ return; }}

    const start = () => {{
        const menu = document.querySelector(".st-key-screen");
        const gap = menu.getBoundingClientRect().top - page.getBoundingClientRect().top;
        return Math.max(0, page.scrollTop + gap - 70);
    }};
    const saved = state.places["{place}"];
    const goal = () => {{
        if ("{mode}" === "keep") {{ return before; }}
        if ("{mode}" === "return" && saved !== undefined) {{ return saved; }}
        return start();
    }};
    /* Экран появляется по частям. Держим высоту, пока он не дорисуется или
       пока человек не начнёт прокручивать сам. */
    const hold = state.hold = {{}};
    const until = performance.now() + 1500;
    const step = () => {{
        if (state.hold !== hold || performance.now() > until) {{ return; }}
        const place = goal();
        if (Math.abs(page.scrollTop - place) > 1) {{ page.scrollTop = place; }}
        requestAnimationFrame(step);
    }};
    step();
}})();
</script>
"""


def navigate(accounts, groups, file_code):
    """Сверяет экран с адресом. file_code: какой файл открыть после обновления."""
    old = st.session_state.get("address", {})
    current = {
        name: st.query_params[name]
        for name in ("screen", "group", "account")
        if name in st.query_params
    }
    if current != old:
        # Адрес поменяли не мы: нажаты кнопки браузера или обновлена страница.
        _open_address(current, accounts, groups)
    new = _address()
    is_new_file = st.session_state.get("address_file") != file_code
    if new != current or is_new_file:
        st.query_params.from_dict({"file": file_code, **new})
        st.session_state["address_file"] = file_code
    if new != old:
        st.session_state["address"] = new
        st.session_state["visit"] = time.time_ns()
        st.session_state["scroll"] = RETURN if current != old else _direction(old, new)
        if st.session_state.pop("to_start", False):
            # Открыли кнопкой «Посмотреть операции»: первая карточка сразу на виду.
            st.session_state["scroll"] = START


def _open_address(address, accounts, groups):
    screens = {code: screen for screen, code in SCREEN_CODES.items()}
    st.session_state["screen"] = screens.get(address.get("screen"), FIRST_SCREEN)
    number = address.get("group", "")
    is_group = number.isdecimal() and 0 < int(number) <= len(groups)
    st.session_state["group"] = int(number) - 1 if is_group else None
    account = address.get("account")
    st.session_state["graph_open"] = account in set(accounts["account"])
    if st.session_state["graph_open"]:
        st.session_state["account"] = account


def _address():
    """Первый экран это адрес без параметров."""
    screen = st.session_state["screen"]
    address = {} if screen == FIRST_SCREEN else {"screen": SCREEN_CODES[screen]}
    if screen == "Группы" and st.session_state["group"] is not None:
        address["group"] = str(st.session_state["group"] + 1)
    if st.session_state["graph_open"] and "account" in st.session_state:
        address["account"] = st.session_state["account"]
    return address


def _direction(old, new):
    if old.get("screen") != new.get("screen"):
        return KEEP
    if len(new) < len(old):
        return RETURN
    if len(new) > len(old):
        return START
    return KEEP


def keep_scroll():
    """Ставится сразу после меню: страница встаёт на место до отрисовки экрана."""
    st.html(
        SCROLL.format(
            visit=st.session_state.get("visit", 0),
            place=urlencode(st.session_state.get("address", {})),
            mode=st.session_state.get("scroll", KEEP),
        ),
        unsafe_allow_javascript=True,
    )


def warm_up_charts():
    """Один раз рисует пустой невидимый график.

    Библиотека графиков большая. Так браузер загружает её заранее, а не в
    момент, когда аналитик открыл граф.
    """
    if st.session_state.get("charts_ready"):
        return
    st.session_state["charts_ready"] = True
    with st.container(key="warm up"):
        st.plotly_chart(go.Figure(), key="empty chart")
