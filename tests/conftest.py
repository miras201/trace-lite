from pathlib import Path

import pytest

from trace_lite import reviews
from trace_lite.loader import load_transactions
from trace_lite.scoring import score_file

DEMO_FILE = Path(__file__).parent.parent / "data" / "transactions.csv"


@pytest.fixture(autouse=True)
def temporary_reviews(tmp_path, monkeypatch):
    """Тесты не видят и не меняют настоящие отметки аналитика."""
    monkeypatch.setattr(reviews, "FOLDER", tmp_path / "reviews")


@pytest.fixture
def demo_scores():
    return score_file(load_transactions(DEMO_FILE.read_bytes()).transactions)
