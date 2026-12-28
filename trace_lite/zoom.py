"""Размер графа: меньше, больше или чтобы картинка поместилась целиком."""

import streamlit as st

from trace_lite.graph_figure import fit_scale

SCALES = [0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.25, 1.5, 2.0]


def zoom_buttons(chart_key, positions):
    """Рисует кнопки и возвращает выбранный размер, 1 это обычный."""
    zoom_key = "zoom {}".format(chart_key)
    fitted = fit_scale(positions)
    scale = st.session_state.get(zoom_key) or fitted
    smaller = [item for item in SCALES if item < scale - 0.01]
    bigger = [item for item in SCALES if item > scale + 0.01]

    minus, value, plus, whole, hint = st.columns(
        [1, 1, 1, 2, 6], vertical_alignment="center"
    )
    minus.button(
        "−",
        key="smaller {}".format(chart_key),
        help="Уменьшить картинку",
        disabled=not smaller,
        on_click=_set_scale,
        args=(zoom_key, smaller[-1] if smaller else scale),
        use_container_width=True,
    )
    value.markdown(":gray[{:.0%}]".format(scale), text_alignment="center")
    plus.button(
        "+",
        key="bigger {}".format(chart_key),
        help="Увеличить картинку",
        disabled=not bigger,
        on_click=_set_scale,
        args=(zoom_key, bigger[0] if bigger else scale),
        use_container_width=True,
    )
    whole.button(
        "Целиком",
        key="whole {}".format(chart_key),
        help="Подобрать размер, чтобы картинка поместилась на экран",
        disabled=abs(scale - fitted) < 0.01,
        on_click=_set_scale,
        args=(zoom_key, None),
        use_container_width=True,
    )
    if scale > 1:
        hint.caption("Картинку можно двигать мышкой.")
    return scale


def _set_scale(zoom_key, scale):
    st.session_state[zoom_key] = scale
