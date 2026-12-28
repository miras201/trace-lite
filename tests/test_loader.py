from pathlib import Path

import pytest

from trace_lite.loader import LoadError, load_transactions, summarize

DEMO_FILE = Path(__file__).parent.parent / "data" / "transactions.csv"
HEADER = (
    "transaction_id,timestamp,sender_account,receiver_account,"
    "amount,channel,city,sender_account_age_days\n"
)
GOOD = "T1,2026-11-14 03:12:45,ACC1,ACC2,49900,mobile,Актобе,12\n"


def load(text, encoding="utf-8"):
    return load_transactions(text.encode(encoding))


def test_demo_file_loads_completely():
    result = load_transactions(DEMO_FILE.read_bytes())
    summary = summarize(result.transactions)
    assert summary["transactions"] == 1000
    assert summary["total_amount"] == 52570190
    assert len(result.problems) == 0


@pytest.mark.parametrize(
    "raw",
    [b"", b"  \n\n", b"hello", b"\x89PNG\r\n\x1a\n\x00\x00\x98", HEADER.encode()],
)
def test_unusable_file_gives_clear_error(raw):
    with pytest.raises(LoadError):
        load_transactions(raw)


def test_missing_column_is_named():
    with pytest.raises(LoadError, match="amount"):
        load(HEADER.replace("amount,", "") + GOOD)


@pytest.mark.parametrize(
    "bad_row",
    [
        GOOD,
        "T2,вчера,ACC1,ACC2,100,web,Актобе,12\n",
        "T2,2026-11-14 03:12:45,ACC1,ACC2,abc,web,Актобе,12\n",
        "T2,2026-11-14 03:12:45,ACC1,ACC2,-5,web,Актобе,12\n",
        "T2,2026-11-14 03:12:45,ACC1,ACC2,nan,web,Актобе,12\n",
        "T2,2026-11-14 03:12:45,,ACC2,100,web,Актобе,12\n",
        "T2,2026-11-14 03:12:45,ACC1\n",
    ],
)
def test_bad_row_is_skipped_and_reported(bad_row):
    result = load(HEADER + GOOD + bad_row)
    assert len(result.transactions) == 1
    assert result.problems["line"].tolist() == [3]


def test_excel_style_file():
    text = (HEADER + GOOD).replace(",", ";").replace("49900", "49 900,50")
    result = load(text, "cp1251")
    assert result.transactions.loc[0, "amount"] == 49900.5
    assert result.transactions.loc[0, "city"] == "Актобе"


def test_thousands_separator():
    result = load(HEADER + GOOD.replace("49900", '"1,250,000"'))
    assert result.transactions.loc[0, "amount"] == 1250000


def test_utf16_file_is_read():
    text = DEMO_FILE.read_text(encoding="utf-8-sig")
    result = load_transactions(text.encode("utf-16"))
    assert len(result.transactions) == 1000
