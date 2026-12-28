"""Как счета связаны со схемой и размер картинки."""

import pytest

from tests.test_app import click, open_demo
from tests.test_rules import CHAIN, make
from trace_lite.graph import (
    account_schemes,
    build_network,
    neighbours,
    place_neighbours,
    place_scheme,
)
from trace_lite.graph_figure import (
    SMALLEST_FIT,
    SMALLEST_TEXT,
    draw_graph,
    fit_scale,
)
from trace_lite.groups import find_groups
from trace_lite.links import CASUAL, STRONG, find_links, keep_important, link_text
from trace_lite.scoring import score_file
from trace_lite.search import find_all

# Ночная серия счёта N. Со счётом B из цепочки у него общий знакомый FRIEND.
NIGHT = [("03:0{}".format(n), "N", "Y{}".format(n), 30000) for n in range(4)]
FRIEND = [("12:00", "B", "FRIEND", 3000), ("12:30", "N", "FRIEND", 4000)]


def prepare(rows, account, steps=2):
    transactions = make(rows)
    findings = find_all(transactions)
    scored, accounts = score_file(transactions)
    network = build_network(transactions)
    accounts = accounts.set_index("account")
    scheme = account_schemes(findings, transactions, account)[0]
    ids = transactions["transaction_id"].isin(set(scheme.reasons))
    transfers = list(transactions[ids].itertuples(index=False))
    places = place_scheme(transfers, account)
    near, _ = neighbours(network, account, steps, accounts["risk_score"])
    scores = dict(zip(scored["transaction_id"], scored["risk_score"]))
    groups = find_groups(scored, findings)
    links = find_links(network, account, near, set(places), accounts, scores, groups)
    return network, near, places, accounts, transfers, links


def test_ordinary_transfers_are_called_casual():
    links = prepare(CHAIN + NIGHT + FRIEND, "B")[-1]
    assert [(link.account, link.strength) for link in links] == [("N", CASUAL)]
    assert "B → FRIEND 3 000 ₸; N → FRIEND 4 000 ₸" in link_text(links[0])


def test_common_participant_is_called_strong():
    rows = CHAIN + [("03:0{}".format(n), "A", "Y{}".format(n), 30000) for n in range(4)]
    rows += [("05:00", "Q", "Y1", 5000)]
    network, near, places, accounts, _, _ = prepare(rows, "A")
    scored, _ = score_file(make(rows))
    groups = find_groups(scored, find_all(make(rows)))
    # Смотрим на ночную серию: счёт B из цепочки связан с ней общим счётом A.
    night = {"A", "Y0", "Y1", "Y2", "Y3"}
    scores = dict(zip(scored["transaction_id"], scored["risk_score"]))
    links = find_links(network, "A", near, night, accounts, scores, groups)
    assert {link.account: link.strength for link in links}["B"] == STRONG


def test_only_important_accounts_are_kept():
    rows = CHAIN + NIGHT + FRIEND + [("13:00", "B", "QUIET", 2000)]
    network, near, places, accounts, _, _ = prepare(rows, "B")
    kept = keep_important(network, "B", near, set(places), accounts)
    assert "QUIET" in near
    assert "QUIET" not in kept
    assert {"FRIEND", "N"} <= set(kept)


@pytest.mark.parametrize("scale", [0.4, 1, 2])
def test_picture_changes_size(scale):
    network, near, places, accounts, transfers, _ = prepare(CHAIN + FRIEND, "B")
    places = place_neighbours(network, "B", places, near)
    usual = draw_graph(network, places, "B", transfers, {}, accounts, near)
    figure = draw_graph(
        network, places, "B", transfers, {}, accounts, near, scale=scale
    )
    for before, after in zip(usual.data, figure.data):
        if before.textfont.size is not None:
            # Подписи не бывают слишком мелкими.
            expected = before.textfont.size * max(scale, SMALLEST_TEXT)
            assert after.textfont.size == expected
    left, right = figure.layout.xaxis.range
    wide_left, wide_right = usual.layout.xaxis.range
    # Уменьшенная картинка по-прежнему занимает всю ширину.
    assert (right - left) * max(scale, 1) == pytest.approx(wide_right - wide_left)
    assert (figure.layout.height < usual.layout.height) == (scale < 1)


def test_tall_picture_is_made_smaller_to_fit():
    low = {"A": (0, 0), "B": (1, 0)}
    tall = {"A": (0, 0), "B": (1, 700)}
    endless = {"A": (0, 0), "B": (1, 9000)}
    assert fit_scale(low) == 1
    assert SMALLEST_FIT < fit_scale(tall) < 1
    assert fit_scale(endless) == SMALLEST_FIT


def test_size_buttons():
    app = open_demo()
    app.session_state["screen"] = "Риски"
    app.run()
    click(app, "Граф")
    texts = [item.value for item in app.markdown]
    assert ":gray[100%]" in texts
    click(app, "+")
    assert ":gray[125%]" in [item.value for item in app.markdown]
    click(app, "Целиком")
    assert ":gray[100%]" in [item.value for item in app.markdown]
    click(app, "−")
    assert ":gray[90%]" in [item.value for item in app.markdown]
    assert not app.exception
