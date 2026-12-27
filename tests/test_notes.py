import sys

from trace_lite import notes


def test_notes_keep_place_and_text(tmp_path, monkeypatch):
    monkeypatch.setattr(notes, "NOTES_FILE", tmp_path / "notes.json")
    assert notes.load_notes() == []
    notes.add_note("Граф → путь денег", " Крупнее шрифт ")
    notes.add_note("Данные", "Убрать")
    text = notes.notes_as_text(notes.load_notes())
    assert "1. Где: Граф → путь денег" in text
    assert "Что: Крупнее шрифт" in text
    notes.delete_note(0)
    assert [note["place"] for note in notes.load_notes()] == ["Данные"]


def test_broken_file_is_kept_aside(tmp_path, monkeypatch):
    monkeypatch.setattr(notes, "NOTES_FILE", tmp_path / "notes.json")
    (tmp_path / "notes.json").write_text("{", encoding="utf-8")
    assert notes.load_notes() == []
    assert (tmp_path / "notes.broken.json").exists()


def test_notes_are_off_by_default(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["app.py"])
    assert not notes.notes_enabled()
