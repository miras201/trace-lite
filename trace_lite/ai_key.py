"""Ключ Gemini: где его взять и куда вставить."""

import os

import streamlit as st

KEY_PAGE = "https://aistudio.google.com/apikey"
KEY_NAME = "GEMINI_API_KEY"


def find_key():
    """Ключ из поля на экране, из переменной окружения или из secrets.toml."""
    key = st.session_state.get("ai_key") or os.environ.get(KEY_NAME)
    if key:
        return key
    try:
        return st.secrets.get(KEY_NAME)
    except FileNotFoundError:
        return None


def forget_key():
    st.session_state.pop("ai_key", None)


def ask_for_key():
    st.write(
        "Нужен бесплатный ключ Gemini. Создайте его на [aistudio.google.com/apikey]({}) "
        "и вставьте сюда. Без ключа всё остальное работает как обычно.".format(KEY_PAGE)
    )
    with st.form("ai key", border=False):
        key = st.text_input("Ключ Gemini", type="password", autocomplete="off")
        sent = st.form_submit_button("Готово", type="primary")
    st.caption("Ключ хранится только до закрытия страницы и никуда не записывается.")
    if sent and key.strip():
        st.session_state["ai_key"] = key.strip()
        st.rerun(scope="fragment")
