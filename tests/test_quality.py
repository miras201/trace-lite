"""Экран «Качество» и подсчёт ошибок."""

import io
from datetime import datetime

import pytest
from openpyxl import load_workbook

from tests.conftest import DEMO_FILE
from tests.test_app import open_demo
from trace_lite import VERSION
from trace_lite.loader import LoadError, load_transactions
from trace_lite.quality import (
    CHECK_FILES,
    RESULTS,
    check,
    compare,
    comparison_book,
    file_bytes,
    known_file,
    read_answers,
)
from trace_lite.quality_screen import FALSE_WHY, LIMITS, MISSED_WHY


def open_quality():
    app = open_demo()
    app.session_state["screen"] = "Качество"
    return app.run()


def rates(app):
    return [metric.value for metric in app.metric]


@pytest.mark.parametrize("name", CHECK_FILES)
def test_numbers_agree_with_lists(name):
    quality = check(name)
    assert len(quality.table) == 1000
    assert len(quality.missed) == quality.hidden - quality.found
    assert len(quality.false_alarms) == quality.marked - quality.found
    schemes, honest = quality.kinds(True), quality.kinds(False)
    assert schemes["total"].sum() == quality.hidden
    assert schemes["marked"].sum() == quality.found
    assert schemes["total"].sum() + honest["total"].sum() == 1000


@pytest.mark.parametrize("name", CHECK_FILES)
def test_every_mistake_is_explained(name):
    quality = check(name)
    assert set(quality.missed["kind"]) <= set(MISSED_WHY)
    assert set(quality.false_alarms["kind"]) <= set(FALSE_WHY)


def test_comparison_file_has_every_result():
    quality = check("control")
    sheet = load_workbook(io.BytesIO(comparison_book(quality))).active
    header, *lines = sheet.iter_rows(values_only=True)
    rows = [dict(zip(header, line)) for line in lines]
    counts = {name: 0 for name in RESULTS.values()}
    for row in rows:
        counts[row["Что вышло"]] += 1
    assert list(counts.values()) == [56, 3, 9, 932]
    assert all(isinstance(row["Дата и время"], datetime) for row in rows)
    assert sheet.column_dimensions["F"].width >= 16


def test_check_file_is_recognized_with_windows_line_ends():
    raw = file_bytes("hard_1").replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    assert known_file(load_transactions(raw).transactions) == "hard_1"
    demo = load_transactions(DEMO_FILE.read_bytes()).transactions
    assert known_file(demo) is None


def test_own_answers(demo_scores):
    scored, _ = demo_scores
    marked = scored.loc[scored["risk_score"] >= 70, "transaction_id"].tolist()
    calm = scored.loc[scored["risk_score"] < 70, "transaction_id"].tolist()
    lines = ["transaction_id;is_fraud"]
    lines += ["{};1".format(name) for name in marked[:50] + calm[:10]]
    lines += ["{};0".format(name) for name in marked[50:]]
    quality = compare(scored, read_answers("\n".join(lines).encode()))
    assert (quality.hidden, quality.marked, quality.found) == (60, len(marked), 50)
    assert len(quality.missed) == 10


@pytest.mark.parametrize(
    "text, message",
    [
        ("номер,is_fraud\nT1,1", "transaction_id"),
        ("transaction_id,note\nT1,1", "is_fraud"),
        ("transaction_id,is_fraud\nT1,может быть", "может быть"),
        ("transaction_id,is_fraud\nT1,1\nT1,0", "уже была"),
        ("transaction_id,is_fraud\nT1", "строка 2"),
    ],
)
def test_bad_answers_are_explained(text, message):
    with pytest.raises(LoadError, match=message):
        read_answers(text.encode())


def test_answers_to_another_file_are_rejected(demo_scores):
    with pytest.raises(LoadError, match="именно к нему"):
        compare(demo_scores[0], {"X1": (True, "")})


def test_version_is_always_visible():
    assert any("Версия {}".format(VERSION) in item.value for item in open_demo().markdown)


def test_system_grade_does_not_pretend_to_be_about_file():
    app = open_quality()
    assert app.radio[0].value == "Оценка самой системы"
    assert rates(app) == ["95%", "86%"]
    assert "а не про загруженный файл" in app.info[0].value
    app.radio[0].set_value("Проверка файла transactions.csv").run()
    assert rates(app) == []
    assert "Без них чисел здесь нет" in " ".join(item.value for item in app.markdown)
    assert not app.exception


def test_every_check_file_has_limits():
    assert set(LIMITS) == set(CHECK_FILES)
