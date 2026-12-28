"""Ключ Gemini. На экране его не спрашиваем: без ключа отвечает программа."""

import os

import streamlit as st

KEY_NAME = "GEMINI_API_KEY"


def find_key():
    """Ключ из переменной окружения или из файла .streamlit/secrets.toml."""
    key = os.environ.get(KEY_NAME)
    if key:
        return key
    try:
        return st.secrets.get(KEY_NAME)
    except FileNotFoundError:
        # Файла нет или в нём опечатка: чат работает дальше без ИИ.
        return None
