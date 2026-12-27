from tests.test_rules import CHAIN, make
from trace_lite.graph import account_schemes, place_group, place_scheme
from trace_lite.groups import find_groups
from trace_lite.report import build_report
from trace_lite.rules import find_all
from trace_lite.scoring import score_file


def second_chain():
    moved = [("15:00", "K", "L"), ("15:20", "L", "M"), ("15:50", "M", "N")]
    return [row + (amount,) for row, (_, _, _, amount) in zip(moved, CHAIN)]


def test_separate_schemes_become_separate_groups():
    transactions = make(CHAIN + second_chain())
    scored, _ = score_file(transactions)
    groups = find_groups(scored, find_all(transactions))
    assert sorted(group.accounts for group in groups) == [list("ABCD"), list("KLMN")]
    assert groups[0].rules[0] == "chain"
    assert groups[0].roles["B"] == "посредник"


def test_no_groups_without_risk():
    transactions = make([])
    scored, _ = score_file(transactions)
    assert find_groups(scored, find_all(transactions)) == []


def test_large_group_with_cycle_has_place_for_everyone():
    rows = CHAIN + [("11:10", "D", "A", 275000)]
    rows += [("12:0{}".format(n), "A", "X{}".format(n), 9000) for n in range(6)]
    transfers = [
        row
        for row in make(rows).itertuples(index=False)
        if row.transaction_id.startswith("X")
    ]
    places = place_scheme(transfers, "A")
    assert len(places) == 10
    assert len(set(places.values())) == 10


def test_report_is_built_for_every_account():
    transactions = make(CHAIN + [("12:00", "D", "A", 275000), ("13:00", "Ә<b>", "A", 5)])
    findings = find_all(transactions)
    scored, accounts = score_file(transactions)
    accounts = accounts.set_index("account")
    for account in accounts.index:
        schemes = account_schemes(findings, transactions, account)
        scheme = schemes[0] if schemes else None
        ids = set(scheme.reasons) if scheme else set()
        chosen = transactions[transactions["transaction_id"].isin(ids)]
        report = build_report(
            account,
            accounts.loc[account],
            scheme,
            list(chosen.itertuples(index=False)),
            scored,
            accounts,
            True,
            "Позвонить владельцу",
        )
        assert report.startswith(b"%PDF")


def test_mixed_group_keeps_nodes_apart():
    rows = CHAIN + [("11:1{}".format(n), "A", "X{}".format(n), 9000) for n in range(4)]
    rows += [("12:1{}".format(n), "D", "Y{}".format(n), 9000) for n in range(4)]
    transfers = [
        row
        for row in make(rows).itertuples(index=False)
        if row.transaction_id.startswith("X")
    ]
    places = place_group(transfers, "A")
    assert len(places) == 12
    assert places == place_group(transfers, "A")
    points = list(places.values())
    for number, (x, y) in enumerate(points):
        for other_x, other_y in points[number + 1 :]:
            assert abs(x - other_x) > 0.2 or abs(y - other_y) > 40
