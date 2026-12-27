"""Экран «Качество» и подсчёт ошибок."""

import pytest

from tests.test_app import open_demo
from trace_lite import VERSION
from trace_lite.quality import check
from trace_lite.quality_screen import FALSE_WHY, FILES, MISSED_WHY


@pytest.mark.parametrize("name", FILES.values())
def test_numbers_agree_with_lists(name):
    quality = check(name)
    assert len(quality.table) == 1000
    assert quality.table["transaction_id"].is_unique
    assert len(quality.missed) == quality.hidden - quality.found
    assert len(quality.false_alarms) == quality.marked - quality.found
    schemes, honest = quality.kinds(True), quality.kinds(False)
    assert schemes["total"].sum() == quality.hidden
    assert schemes["marked"].sum() == quality.found
    assert schemes["total"].sum() + honest["total"].sum() == 1000


@pytest.mark.parametrize("name", FILES.values())
def test_every_mistake_is_explained(name):
    quality = check(name)
    assert set(quality.missed["kind"]) <= set(MISSED_WHY)
    assert set(quality.false_alarms["kind"]) <= set(FALSE_WHY)


def test_version_is_always_visible():
    assert "Версия {}".format(VERSION) in [item.value for item in open_demo().caption]


def test_screen_opens_for_both_files():
    app = open_demo()
    app.session_state["screen"] = "Качество"
    app.run()
    assert [metric.value for metric in app.metric] == ["93%", "84%", "5", "12"]
    app.radio[0].set_value("Учебный файл").run()
    assert [metric.value for metric in app.metric] == ["100%", "93%", "0", "5"]
    assert not app.exception
