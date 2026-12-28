import pytest

from tests.test_rules import CHAIN, DEMO_FILE, make
from trace_lite.graph import (
    MAX_NEIGHBOURS,
    account_schemes,
    build_network,
    looks_like_shop,
    neighbours,
    place_group,
    place_neighbours,
    place_scheme,
    scheme_roles,
)
from trace_lite.graph_figure import Canvas, draw_graph, fit_scale
from trace_lite.groups import find_groups
from trace_lite.loader import load_transactions
from trace_lite.rules import RULE_NAMES
from trace_lite.scenarios import SCENARIOS
from trace_lite.scoring import score_file
from trace_lite.search import find_all


def rows_of(transactions, finding):
    chosen = transactions[transactions["transaction_id"].isin(finding.reasons)]
    return list(chosen.itertuples(index=False))


def test_every_rule_has_scenario():
    assert set(SCENARIOS) == set(RULE_NAMES)


def test_transfers_of_one_pair_become_one_arrow():
    network = build_network(make([("10:00", "A", "B", 100), ("11:00", "A", "B", 50)]))
    assert network.edges["A", "B"]["amount"] == 150
    assert len(network.edges["A", "B"]["transfers"]) == 2


def test_chain_goes_left_to_right_with_roles():
    transactions = make(CHAIN)
    scheme = account_schemes(find_all(transactions), transactions, "B")[0]
    assert scheme.rule == "chain"
    places = place_scheme(rows_of(transactions, scheme), "B")
    assert sorted(places, key=lambda name: places[name][0]) == ["A", "B", "C", "D"]
    roles = scheme_roles(scheme)
    assert roles["A"] == "начало цепочки"
    assert roles["B"] == roles["C"] == "посредник"


def test_neighbours_by_steps_do_not_pass_through_shop():
    rows = [("10:00", "A", "B", 100), ("11:00", "B", "C", 100), ("12:00", "A", "MALL", 9)]
    rows += [("13:00", "P{}".format(n), "MALL", 9) for n in range(12)]
    transactions = make(rows)
    network = build_network(transactions)
    scores = {name: 0 for name in network}
    assert looks_like_shop(network, "MALL")
    assert neighbours(network, "A", 0, scores) == ({}, 0)
    assert set(neighbours(network, "A", 1, scores)[0]) == {"B", "MALL"}
    assert set(neighbours(network, "A", 2, scores)[0]) == {"B", "MALL", "C"}


def test_too_many_neighbours_are_counted():
    rows = [("10:00", "P{}".format(n), "A", 100) for n in range(MAX_NEIGHBOURS + 5)]
    network = build_network(make(rows))
    shown, hidden = neighbours(network, "A", 1, {name: 0 for name in network})
    assert len(shown) == MAX_NEIGHBOURS
    assert hidden == 5


@pytest.mark.parametrize("steps", [0, 1, 2])
def test_figure_is_drawn_for_every_account(steps):
    transactions = make(CHAIN + [("12:00", "D", "A", 275000), ("13:00", "A", "A", 5)])
    findings = find_all(transactions)
    accounts = score_file(transactions)[1].set_index("account")
    network = build_network(transactions)
    for account in accounts.index:
        schemes = account_schemes(findings, transactions, account)
        transfers = rows_of(transactions, schemes[0]) if schemes else []
        roles = scheme_roles(schemes[0]) if schemes else {}
        near, _ = neighbours(network, account, steps, accounts["risk_score"])
        places = place_neighbours(
            network, account, place_scheme(transfers, account), near
        )
        assert set(near) <= set(places)
        assert len(set(places.values())) == len(places)
        draw_graph(network, places, account, transfers, roles, accounts, near)


def test_money_path_knows_order_and_arrows():
    """Показ пути в браузере находит стрелки и подписи по номерам из meta."""
    transactions = load_transactions(DEMO_FILE.read_bytes()).transactions
    accounts = score_file(transactions)[1].set_index("account")
    findings = find_all(transactions)
    network = build_network(transactions)
    for account in ("ACC0200", "ACC0089", "ACC0188"):
        scheme = account_schemes(findings, transactions, account)[0]
        transfers = rows_of(transactions, scheme)
        places = place_neighbours(network, account, place_scheme(transfers, account), {})
        figure = draw_graph(
            network, places, account, transfers, scheme_roles(scheme), accounts, {}
        )
        notes = figure.layout.annotations
        path = figure.layout.meta
        times = [step["time"] for step in path["steps"]]
        assert times == sorted(times)
        assert len(times) == len({(row.sender_account, row.receiver_account) for row in transfers})
        for step in path["steps"]:
            assert notes[step["arrow"]].showarrow
            assert not notes[step["label"]].showarrow
            assert notes[step["label"]].text.split("<br>")[0] in step["text"]
            for side in ("from", "to"):
                name = list(places)[step[side]]
                assert name in step["text"]
                assert name in notes[path["nodes"][step[side]]].text


def test_labels_of_large_group_do_not_cover_each_other():
    transactions = load_transactions(DEMO_FILE.read_bytes()).transactions
    findings = find_all(transactions)
    scored, _ = score_file(transactions)
    for group in find_groups(scored, findings):
        transfers = list(group.transfers.itertuples(index=False))
        places = place_group(transfers, group.centre)
        canvas = Canvas(places, None, fit_scale(places))
        names = [
            canvas.box(point, "{}<br>участник круга".format(name), 11, 30)
            for name, point in places.items()
        ]
        for number, box in enumerate(names):
            canvas.taken = names[:number]
            # Соседние строки могут соприкасаться, но номер закрыт не бывает.
            assert canvas.overlap(box) < 300, group.accounts


def test_amount_moves_to_free_place():
    canvas = Canvas({"A": (0, 0), "B": (2, 300)}, None, 1)
    canvas.taken = [canvas.box((1, 150), "100 000 ₸", 13)]
    assert canvas.best_share((0, 0), (2, 300), "100 000 ₸", 13) != 0.5
