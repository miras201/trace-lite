"""Вид окна чата: его двигают за заголовок и растягивают за края.

Streamlit так не умеет, поэтому здесь есть скрипт для браузера. Место и размер
хранятся в браузере и не пропадают, когда страница обновляется.
"""

import streamlit as st

# Ключ st.container(key="chat panel") становится классом st-key-chat-panel.
STYLES = """
<style>
.st-key-chat { position: fixed; right: 24px; bottom: 24px; width: auto; z-index: 1000; }
.st-key-chat-panel {
    width: min(400px, calc(100vw - 32px));
    max-height: calc(100vh - 32px);
    overflow: hidden auto;
    padding: 14px 16px;
    border: 1px solid #D5DAE1;
    border-radius: 12px;
    background: white;
    box-shadow: 0 8px 28px rgba(31, 41, 55, 0.18);
}
/* Уголок подсказывает, что окно растягивается. */
.st-key-chat:has(.st-key-chat-panel)::after {
    content: "";
    position: absolute;
    right: 5px;
    bottom: 5px;
    width: 9px;
    height: 9px;
    border: solid #9AA4B2;
    border-width: 0 2px 2px 0;
    border-bottom-right-radius: 6px;
    pointer-events: none;
}
.st-key-chat-head { cursor: move; user-select: none; touch-action: none; }
.trace-chat-busy, .trace-chat-busy * { user-select: none !important; }
.trace-chat-edge * { cursor: var(--trace-chat-cursor) !important; }
.trace-question, .trace-answer {
    width: fit-content;
    max-width: 92%;
    padding: 8px 12px;
    border-radius: 10px;
    font-size: 0.95rem;
    line-height: 1.5;
    overflow-wrap: anywhere;
    white-space: pre-line;
}
.trace-question { margin-left: auto; background: #C62F3B; color: white; }
.trace-answer { background: #F1F3F6; }
</style>
"""

SCRIPT = """
<script>
(() => {
    /* Streamlit выполняет скрипт повторно, а слушатели нужны один раз. */
    if (window.traceLiteChat) { return; }
    window.traceLiteChat = true;

    const EDGE = 9;         /* ширина края, за который тянут */
    const CORNER = 20;      /* угол больше края: он скруглён, и попасть в него труднее */
    const OUTSIDE = 4;      /* насколько можно промахнуться мимо окна */
    const GAP = 8;          /* отступ от края экрана */
    const MIN_WIDTH = 300;
    const MIN_TALK = 120;
    const STORE = "trace-lite-chat";
    const find = (name) => document.querySelector(".st-key-chat-" + name);
    const between = (value, low, high) => Math.max(low, Math.min(value, high));

    /* panel: x, y, width, height, talk. button: x, y. Пусто: место по умолчанию. */
    let saved = {};
    try { saved = JSON.parse(localStorage.getItem(STORE)) || {}; } catch { saved = {}; }
    const save = () => {
        try { localStorage.setItem(STORE, JSON.stringify(saved)); } catch { return; }
    };

    /* Размеры лежат в отдельной таблице стилей: Streamlit её не перерисовывает. */
    const sheet = document.head.appendChild(document.createElement("style"));
    const draw = () => {
        const rules = [];
        const place = (box, isOpen) => {
            const x = between(box.x, GAP, Math.max(GAP, innerWidth - box.width - GAP));
            const y = between(box.y, GAP, Math.max(GAP, innerHeight - box.height - GAP));
            const open = ":has(.st-key-chat-panel)";
            rules.push(".st-key-chat" + (isOpen ? open : ":not(" + open + ")")
                + " { left: " + x + "px; top: " + y + "px; right: auto; bottom: auto; }");
            return y;
        };
        if (saved.panel) {
            const y = place(saved.panel, true);
            const width = Math.min(saved.panel.width, innerWidth - 2 * GAP);
            rules.push(".st-key-chat-panel { width: " + width + "px !important; "
                + "max-height: " + (innerHeight - y - GAP) + "px !important; }");
            const talk = saved.panel.talk + "px !important; ";
            rules.push(".st-key-chat-talk { height: " + talk + "}");
            rules.push("div:has(> .st-key-chat-talk) { height: " + talk
                + "flex-basis: " + talk + "}");
        }
        if (saved.button) { place(saved.button, false); }
        sheet.textContent = rules.join("\\n");
    };

    const measure = () => {
        const box = find("panel").getBoundingClientRect();
        return {
            x: box.left, y: box.top, width: box.width, height: box.height,
            talk: find("talk").getBoundingClientRect().height,
        };
    };

    /* За какой край взялись: пусто, если указатель внутри окна или вне его. */
    const sides = (event) => {
        const panel = find("panel");
        if (!panel) { return null; }
        const box = panel.getBoundingClientRect();
        const far = {
            left: event.clientX - box.left,
            right: box.right - event.clientX,
            top: event.clientY - box.top,
            bottom: box.bottom - event.clientY,
        };
        if (Math.min(...Object.values(far)) < -OUTSIDE) { return null; }
        const pick = (size) => Object.fromEntries(
            Object.entries(far).map(([name, value]) => [name, value < size]));
        const corner = pick(CORNER);
        if ((corner.left || corner.right) && (corner.top || corner.bottom)) {
            /* На кнопке «Закрыть» и в поле вопроса углом не считаем. */
            if (!event.target.closest(".st-key-chat-panel button, textarea, input")) {
                return corner;
            }
        }
        const near = pick(EDGE);
        return Object.values(near).includes(true) ? near : null;
    };
    const cursor = (near) => {
        const across = near.left || near.right;
        if (!across) { return "ns-resize"; }
        if (!near.top && !near.bottom) { return "ew-resize"; }
        return near.left === near.top ? "nwse-resize" : "nesw-resize";
    };

    let action = null;

    const resize = (start, near, dx, dy) => {
        const box = {...start};
        if (near.right) {
            box.width = between(start.width + dx, MIN_WIDTH, innerWidth - start.x - GAP);
        }
        if (near.left) {
            box.width = between(start.width - dx, MIN_WIDTH, start.x + start.width - GAP);
            box.x = start.x + start.width - box.width;
        }
        let grown = 0;
        if (near.bottom) {
            grown = Math.min(dy, innerHeight - start.y - start.height - GAP);
        }
        if (near.top) { grown = Math.min(-dy, start.y - GAP); }
        grown = Math.max(grown, MIN_TALK - start.talk);
        box.talk = start.talk + grown;
        box.height = start.height + grown;
        if (near.top) { box.y = start.y - grown; }
        return box;
    };

    document.addEventListener("pointerdown", (event) => {
        if (event.button !== 0) { return; }
        const button = find("show");
        const near = sides(event);
        const isHead = event.target.closest(".st-key-chat-head")
            && !event.target.closest("button");
        if (near || isHead) {
            action = {name: "panel", near, start: measure()};
        } else if (button && button.contains(event.target)) {
            const box = button.getBoundingClientRect();
            const start = {x: box.left, y: box.top, width: box.width, height: box.height};
            action = {name: "button", near: null, start};
        } else {
            return;
        }
        action.x = event.clientX;
        action.y = event.clientY;
        action.moved = false;
    }, true);

    document.addEventListener("pointermove", (event) => {
        if (!action) {
            const near = sides(event);
            const page = document.documentElement;
            page.classList.toggle("trace-chat-edge", Boolean(near));
            if (near) { page.style.setProperty("--trace-chat-cursor", cursor(near)); }
            return;
        }
        const dx = event.clientX - action.x;
        const dy = event.clientY - action.y;
        /* Дрожание руки при обычном нажатии не считаем движением. */
        if (!action.moved && Math.hypot(dx, dy) < 5) { return; }
        action.moved = true;
        document.documentElement.classList.add("trace-chat-busy");
        const start = action.start;
        if (action.near) {
            saved.panel = resize(start, action.near, dx, dy);
        } else {
            saved[action.name] = {
                ...start,
                x: between(start.x + dx, GAP, innerWidth - start.width - GAP),
                y: between(start.y + dy, GAP, innerHeight - start.height - GAP),
            };
        }
        draw();
    }, true);

    const finish = () => {
        if (!action) { return; }
        if (action.moved) {
            save();
            if (action.name === "button" || action.near) {
                /* Кнопку передвинули, а не нажали: чат не открываем. То же, если
                   край отпустили над чем-то на странице. */
                const stop = (event) => { event.stopPropagation(); event.preventDefault(); };
                document.addEventListener("click", stop, {capture: true, once: true});
                setTimeout(() => document.removeEventListener("click", stop, true), 50);
            }
        }
        action = null;
        document.documentElement.classList.remove("trace-chat-busy");
    };
    document.addEventListener("pointerup", finish, true);
    document.addEventListener("pointercancel", finish, true);

    /* Двойной щелчок по заголовку возвращает окно и кнопку на место. */
    document.addEventListener("dblclick", (event) => {
        if (event.target.closest(".st-key-chat-head") && !event.target.closest("button")) {
            saved = {};
            save();
            draw();
        }
    });
    window.addEventListener("resize", draw);
    draw();
})();
</script>
"""


def prepare_window():
    # Вместе, а не двумя блоками: почему, написано в ui.apply_styles.
    st.html(STYLES + SCRIPT, unsafe_allow_javascript=True)
