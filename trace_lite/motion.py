"""Движение на странице: меню, отметки, чат и показ пути денег.

Движение здесь только помогает понять, что изменилось. Если в системе человека
анимации отключены, всё появляется сразу, а путь денег показывается по шагам.
"""

import streamlit as st

STYLES = """
<style>
/* Пока подсветка едет, сама кнопка меню не подсвечена. */
.st-key-screen [role="radiogroup"] { position: relative; }
.trace-sliding button { transition: color 200ms ease !important; }
.trace-sliding button[aria-checked="true"] {
    background: white !important;
    border-color: rgb(220, 216, 212) !important;
}
.trace-slide { position: absolute; inset: 0; overflow: hidden; pointer-events: none; z-index: 2; }
.trace-slide i { position: absolute; top: 0; bottom: 0; left: 0; transform-origin: 0 0; }
.trace-slide i:first-child {
    width: 100px;
    background: rgba(197, 57, 72, 0.1);
    border: solid rgb(197, 57, 72);
    border-width: 1px 0;
}
.trace-slide i:not(:first-child) { width: 1px; background: rgb(197, 57, 72); }

.trace-play {
    font: inherit;
    font-size: 0.875rem;
    padding: 0.35rem 0.75rem;
    min-height: 2.5rem;
    border: 1px solid #C62F3B;
    border-radius: 0.5rem;
    background: white;
    color: #C62F3B;
    cursor: pointer;
    transition: transform 160ms cubic-bezier(0.23, 1, 0.32, 1), background-color 160ms ease;
}
.trace-play:active { transform: scale(0.97); }
.trace-play:focus-visible { outline: 2px solid #C62F3B; outline-offset: 2px; }
@media (hover: hover) and (pointer: fine) {
    .trace-play:hover { background: rgba(198, 47, 59, 0.07); }
}
@media (prefers-reduced-motion: reduce) {
    .trace-play:active { transform: none; }
}
.trace-step { margin-left: 12px; font-variant-numeric: tabular-nums; }
.trace-rest { visibility: hidden; }
</style>
"""

SCRIPT = """
<script>
(() => {
    /* Streamlit выполняет скрипт повторно, а слушатели нужны один раз. */
    if (window.traceLiteMotion) { return; }
    window.traceLiteMotion = true;

    const EASE_OUT = "cubic-bezier(0.23, 1, 0.32, 1)";
    const EASE_IN_OUT = "cubic-bezier(0.77, 0, 0.175, 1)";
    const calm = matchMedia("(prefers-reduced-motion: reduce)");
    const now = () => performance.now();
    const pause = (time) => new Promise((done) => setTimeout(done, time));

    /* На нажатие мышью отвечаем движением, на клавиши и кнопки браузера сразу. */
    let pressed = {time: -Infinity, target: null};
    addEventListener("pointerdown", (event) => {
        pressed = {time: now(), target: event.target};
    }, {capture: true, passive: true});
    const justPressed = (selector) => now() - pressed.time < 2000
        && Boolean(pressed.target?.closest?.(selector));

    /* 1. Подсветка меню едет к новому разделу. Двигаются только transform:
       пока страница перерисовывается, такое движение не дёргается. */
    let slide = null;
    const parts = ({x, width}) => [
        "translateX(" + x + "px) scaleX(" + width / 100 + ")",
        "translateX(" + x + "px)",
        "translateX(" + (x + width - 1) + "px)",
    ];
    const placeOf = (button, group) => {
        const box = button.getBoundingClientRect();
        return {x: box.left - group.getBoundingClientRect().left, width: box.width};
    };
    const moveHighlight = (from, to) => {
        const group = to.parentElement;
        let start = placeOf(from, group);
        if (slide) {
            /* Нажали ещё раз на полпути: едем дальше оттуда, где подсветка сейчас. */
            const [, left, right] = slide.lines.map((line) => line.getBoundingClientRect());
            const base = group.getBoundingClientRect().left;
            start = {x: left.left - base, width: right.right - left.left};
            slide.stop();
        }
        const box = document.createElement("div");
        box.className = "trace-slide";
        box.style.borderRadius = "8px";
        const lines = [0, 1, 2].map(() => box.appendChild(document.createElement("i")));
        group.appendChild(box);
        group.classList.add("trace-sliding");
        const first = parts(start);
        const last = parts(placeOf(to, group));
        const moves = lines.map((line, index) => line.animate(
            {transform: [first[index], last[index]]},
            {duration: 250, easing: EASE_IN_OUT, fill: "both"}));
        const current = {lines, stop: () => {
            moves.forEach((move) => move.cancel());
            box.remove();
            group.classList.remove("trace-sliding");
            if (slide === current) { slide = null; }
        }};
        slide = current;
        moves[0].finished.then(current.stop, () => null);
    };
    const onMenu = (changes) => {
        const inMenu = changes.filter(({target}) => target.closest(".st-key-screen"));
        const from = inMenu.find(({target}) => target.getAttribute("aria-checked") === "false");
        const to = inMenu.find(({target}) => target.getAttribute("aria-checked") === "true");
        if (from && to && !calm.matches && justPressed("button")) {
            moveHighlight(from.target, to.target);
        }
    };

    /* 2. Карточка мягко становится красной или снова обычной. Streamlit рисует её
       заново, поэтому помним, какой она была. */
    const marks = new Map();
    const onCard = (card) => {
        const [, marked, name] = card.className.match(/st-key-(marked-)?card-(\\S+)/) || [];
        if (!name) { return; }
        const before = marks.get(name);
        marks.set(name, Boolean(marked));
        if (before === undefined || before === Boolean(marked)) { return; }
        const usual = {
            borderColor: "rgb(220, 216, 212)",
            backgroundColor: "rgba(198, 47, 59, 0)",
            boxShadow: "inset 0 0 0 1px rgba(198, 47, 59, 0)",
        };
        const red = {
            borderColor: "rgb(198, 47, 59)",
            backgroundColor: "rgba(198, 47, 59, 0.07)",
            boxShadow: "inset 0 0 0 1px rgb(198, 47, 59)",
        };
        card.animate(marked ? [usual, red] : [red, usual], {duration: 200, easing: "ease"});
    };

    /* 3. Окно чата растёт из кнопки «Спросить» и уходит обратно в неё. */
    const small = () => ({opacity: 0, transform: calm.matches ? "none" : "scale(0.95)"});
    const onPanel = (panel) => {
        if (!justPressed(".st-key-chat-show")) { return; }
        panel.style.transformOrigin = "bottom right";
        panel.animate([small(), {opacity: 1, transform: "none"}],
            {duration: 200, easing: EASE_OUT});
    };
    addEventListener("click", (event) => {
        const panel = event.target.closest?.(".st-key-chat-hide")
            && document.querySelector(".st-key-chat-panel");
        if (!panel || !justPressed(".st-key-chat-hide")) { return; }
        const leave = panel.animate([{opacity: 1, transform: "none"}, small()],
            {duration: 150, easing: EASE_OUT, fill: "forwards"});
        /* Если окно почему-то не закрылось, возвращаем его. */
        setTimeout(() => leave.cancel(), 1500);
    }, true);

    /* 4. Новый ответ печатается. Место под весь текст занято сразу, поэтому кнопки
       под ним не прыгают. Нажатие на ответ показывает его целиком. */
    const typed = new Set();
    /* Длинный ответ видно с начала, вместе с вопросом. Streamlit сам прокручивает к
       концу, поэтому держим место, пока ответ печатается или пока человек не покрутит. */
    const showStart = (bubble) => {
        const talk = bubble.closest(".st-key-chat-talk");
        const question = [...talk.querySelectorAll(".trace-question")].at(-1);
        let isFree = false;
        const release = () => { isFree = true; };
        for (const name of ["wheel", "touchstart", "pointerdown"]) {
            talk.addEventListener(name, release, {once: true, passive: true});
        }
        const until = now() + 2000;
        const hold = () => {
            if (isFree || !question.isConnected || now() > until) { return; }
            const shift = question.getBoundingClientRect().top - talk.getBoundingClientRect().top;
            if (Math.abs(shift) > 1) { talk.scrollTop += shift; }
            requestAnimationFrame(hold);
        };
        hold();
    };

    const type = (bubble) => {
        const id = bubble.dataset.answer;
        if (typed.has(id)) { return; }
        typed.add(id);
        showStart(bubble);
        if (calm.matches) { return; }
        const html = bubble.innerHTML;
        const walker = document.createTreeWalker(bubble, NodeFilter.SHOW_TEXT);
        const texts = [];
        while (walker.nextNode()) { texts.push(walker.currentNode); }
        let total = 0;
        const pieces = texts.map((node) => {
            const rest = document.createElement("span");
            rest.className = "trace-rest";
            const piece = {node, rest, text: node.data, from: total};
            total += node.data.length;
            node.after(rest);
            return piece;
        });
        const show = (count) => {
            for (const {node, rest, text, from} of pieces) {
                const size = Math.max(0, Math.min(text.length, count - from));
                node.data = text.slice(0, size);
                rest.textContent = text.slice(size);
            }
        };
        const time = Math.max(300, Math.min(total * 12, 1500));
        const start = now();
        let isDone = false;
        const finish = () => { isDone = true; bubble.innerHTML = html; };
        const step = () => {
            if (isDone) { return; }
            const count = Math.floor(total * (now() - start) / time);
            if (count >= total) { finish(); return; }
            show(count);
            requestAnimationFrame(step);
        };
        bubble.addEventListener("pointerdown", () => { if (!isDone) { finish(); } });
        show(0);
        requestAnimationFrame(step);
    };

    /* 5. Путь денег: стрелки появляются по порядку переводов. */
    let show = null;
    const playPath = async (plot, caption) => {
        show?.stop();
        const {steps, nodes} = plot.layout.meta;
        const effects = [];
        let isStopped = false;
        const current = {stop: () => {
            isStopped = true;
            effects.forEach((effect) => effect.cancel());
            caption.textContent = "";
            if (show === current) { show = null; }
        }};
        show = current;
        const play = (element, frames, options) => {
            if (!element) { return; }
            effects.push(element.animate(frames, {fill: "both", ...options}));
        };
        const note = (index) => plot.querySelector('.annotation[data-index="' + index + '"]');
        const sample = note(steps[0].arrow);
        /* Граф перерисовали (другой размер, другие соседи): показ больше не нужен. */
        const isOver = () => {
            if (!isStopped && !sample.isConnected) { current.stop(); }
            return isStopped;
        };
        const circles = [...plot.querySelectorAll(".scatterlayer .trace")].at(-1);
        const node = (index) => [
            circles.querySelectorAll("path.point")[index],
            circles.querySelectorAll(".textpoint")[index],
            note(nodes[index]),
        ];
        const inside = new Set(steps.flatMap((step) => [step.from, step.to]));
        const lit = new Set([steps[0].from]);
        const light = (index, delay) => {
            if (lit.has(index)) { return; }
            lit.add(index);
            node(index).forEach((part) => play(part, {opacity: [0.2, 1]},
                {duration: 200, delay}));
        };
        /* Сначала всё, кроме первого отправителя, бледное. */
        for (const index of inside) {
            if (lit.has(index)) { continue; }
            node(index).forEach((part) => play(part, {opacity: [1, 0.2]}, {duration: 200}));
        }
        steps.forEach(({arrow, label}) => [note(arrow), note(label)].forEach(
            (part) => play(part, {opacity: [1, 0]}, {duration: 200})));
        await pause(350);

        /* Короткую цепочку показываем не спеша, а сбор с десяти счетов быстрее. */
        const beat = Math.max(280, Math.min(850, 6000 / steps.length));
        const draw = beat * 0.65;
        for (const [number, step] of steps.entries()) {
            if (isOver()) { return; }
            caption.textContent = (number + 1) + " из " + steps.length + ": " + step.text;
            light(step.from, 0);
            const [line, head] = note(step.arrow).querySelectorAll(".annotation-arrow-g path");
            play(note(step.arrow), {opacity: [1, 1]}, {duration: 1});
            if (!calm.matches && line && head) {
                const full = getComputedStyle(line).strokeDasharray;
                const dash = full.split(",").map((item) => item.trim());
                if (dash.length === 4) {
                    const none = [dash[0], dash[1], "0px", dash[3]].join(", ");
                    play(line, {strokeDasharray: [none, full]},
                        {duration: draw, easing: EASE_IN_OUT});
                }
                play(head, {opacity: [0, 1]}, {duration: 80, delay: draw * 0.85});
            }
            play(note(step.label), {opacity: [0, 1]}, {duration: 200, delay: draw * 0.3});
            /* Получатель загорается, когда до него дошла стрелка. */
            light(step.to, calm.matches ? 0 : draw * 0.85);
            await pause(beat);
        }
        await pause(400);
        if (isOver()) { return; }
        const last = caption.textContent;
        current.stop();
        caption.textContent = last;
    };
    addEventListener("click", (event) => {
        const button = event.target.closest?.(".trace-play");
        if (!button) { return; }
        const plot = [...document.querySelectorAll(".js-plotly-plot")].find(
            (item) => item.clientWidth && item.layout?.meta?.steps);
        if (plot) { playPath(plot, button.parentElement.querySelector(".trace-step")); }
    });

    /* Один наблюдатель на всё: срабатывает до того, как браузер покажет новое. */
    const each = (root, selector, action) => {
        if (root.matches(selector)) { action(root); }
        root.querySelectorAll(selector).forEach(action);
    };
    new MutationObserver((changes) => {
        const checked = changes.filter(({type}) => type === "attributes");
        if (checked.length) { onMenu(checked); }
        for (const {addedNodes} of changes) {
            for (const added of addedNodes) {
                if (added.nodeType !== Node.ELEMENT_NODE) { continue; }
                each(added, '[class*="st-key-card-"], [class*="st-key-marked-card-"]', onCard);
                each(added, ".st-key-chat-panel", onPanel);
                each(added, ".trace-answer[data-answer]", type);
            }
        }
    }).observe(document.body, {
        childList: true, subtree: true, attributes: true, attributeFilter: ["aria-checked"],
    });
})();
</script>
"""

PLAY = (
    '<div style="display: flex; align-items: center;">'
    '<button type="button" class="trace-play">▶ Показать путь денег</button>'
    '<span class="trace-step" aria-live="polite"></span></div>'
)


def prepare_motion(styles):
    st.html(styles + STYLES + SCRIPT, unsafe_allow_javascript=True)


def play_button():
    """Кнопка работает в браузере: сервер не ждёт, страница не перерисовывается."""
    st.html(PLAY)
