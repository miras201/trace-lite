from tests.test_rules import CHAIN, make
from trace_lite.graph import account_schemes, place_group, place_scheme
from trace_lite.groups import entered_amount, find_groups
from trace_lite.report import build_group_report, build_report, distinct_schemes
from trace_lite.scoring import score_file
from trace_lite.search import find_all

HISTORY = [
    {
        "time": "2026-12-28T19:40:05",
        "names": ["A"],
        "action": "комментарий",
        "text": "Позвонить владельцу",
    }
]


def second_chain():
    moved = [("15:00", "K", "L"), ("15:20", "L", "M"), ("15:50", "M", "N")]
    return [row + (amount,) for row, (_, _, _, amount) in zip(moved, CHAIN)]


def test_separate_schemes_become_separate_groups():
    transactions = make(CHAIN + second_chain())
    scored, _ = score_file(transactions)
    groups = find_groups(scored, find_all(transactions))
    assert sorted(group.accounts for group in groups) == [list("ABCD"), list("KLMN")]
    assert len(groups[0].story) == 1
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
        report = build_report(
            account,
            account_schemes(findings, transactions, account),
            transactions,
            scored,
            accounts,
            "не хватает данных",
            "Позвонить владельцу",
            HISTORY,
            "demo.csv, операций: 65",
        )
        assert report.startswith(b"%PDF")


def test_group_report_is_built():
    transactions = make(CHAIN + second_chain())
    findings = find_all(transactions)
    scored, accounts = score_file(transactions)
    for number, group in enumerate(find_groups(scored, findings), start=1):
        labels = {group.centre: "проверять дальше"}
        report = build_group_report(
            number,
            group,
            scored,
            accounts.set_index("account"),
            labels,
            {group.centre: "Ә<b>"},
            HISTORY,
            "demo.csv",
        )
        assert report.startswith(b"%PDF")


def test_same_story_is_told_once_in_report():
    """Транзит внутри цепочки это та же цепочка, второй круг это новая схема."""
    circle = [("15:00", "B", "X", 90000), ("15:20", "X", "Y", 88000)]
    transactions = make(CHAIN + circle + [("15:50", "Y", "B", 87000)])
    schemes = account_schemes(find_all(transactions), transactions, "B")
    rules = [scheme.rule for scheme in schemes]
    assert len(rules) > 2
    shown = distinct_schemes(schemes, "B")
    assert sorted(scheme.rule for scheme in shown) == ["chain", "cycle"]
    # Схема, открытая на экране, всегда первая.
    transit = [scheme for scheme in schemes if scheme.rule == "transit"]
    if transit:
        others = [scheme for scheme in schemes if scheme is not transit[0]]
        assert distinct_schemes(transit[:1] + others, "B")[0] is transit[0]


def test_who_only_paid_has_own_role():
    transactions = make(CHAIN + second_chain())
    scored, _ = score_file(transactions)
    group = find_groups(scored, find_all(transactions))[0]
    group.core_roles.clear()
    assert group.role_of(group.accounts[0]) == "только отправил"
    assert group.role_of(group.accounts[-1]) == "только получил"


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


def groups_of(rows):
    transactions = make(rows)
    scored, _ = score_file(transactions)
    return find_groups(scored, find_all(transactions))


def test_group_counts_money_once_and_names_the_end():
    group = groups_of(CHAIN)[0]
    assert group.amount == CHAIN[0][3]
    assert group.end == "D"
    assert group.centre in ("B", "C")
    assert "получил 280 000 ₸" in group.story[0]


def test_money_returned_by_circle_is_counted_once():
    rows = CHAIN[:2] + [("10:50", "C", "A", 280000)]
    transfers = [
        row
        for row in make(rows).itertuples(index=False)
        if row.transaction_id.startswith("X")
    ]
    assert entered_amount(transfers) == 300000


def test_payer_with_own_scheme_is_weakly_linked():
    income = [("1{}:00".format(n), "P{}".format(n), "BOX", 30000) for n in range(6)]
    rows = income + [("18:00", "BOX", "Z", 170000)]
    rows += [("08:00", "P1", "SHOP1", 9000), ("20:00", "P1", "NEW", 400000)]
    group = groups_of(rows)[0]
    assert group.centre == "BOX"
    assert group.end == "Z"
    assert group.weak_accounts == ["NEW"]
    assert len(group.weak_ids) == 1


def test_schemes_with_common_participant_are_one_group():
    rows = CHAIN + [("03:0{}".format(n), "A", "Y{}".format(n), 20000) for n in range(4)]
    groups = groups_of(rows)
    assert len(groups) == 1
    assert len(groups[0].story) == 2
    assert groups[0].amount == 380000
