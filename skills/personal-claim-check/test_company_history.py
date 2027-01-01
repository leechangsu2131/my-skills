import company_history as c


def u(val, end, start=None, filed="2020-02-01", form="10-K"):
    return {"val": val, "end": end, "filed": filed, "form": form, **({"start": start} if start else {})}


def facts(**tags):
    return {"facts": {"us-gaap": {k: {"units": {"USD": v}} for k, v in tags.items()}}}


def test_uses_full_years_and_latest_filing():
    f = facts(Revenues=[u(100e9, "2019-12-31", "2019-01-01"), u(110e9, "2019-12-31", "2019-01-01", filed="2021-02-01"),
                        u(30e9, "2019-12-31", "2019-10-01"), u(9e9, "2018-12-31", "2018-01-01", form="10-Q")])
    assert [(r["end"], r["revenue"]) for r in c.history(f)] == [("2019-12-31", 110.0)]


def test_capital_margin_and_span():
    def y(n):
        return f"{n}-12-31", f"{n}-01-01"
    f = facts(Revenues=[u(100e9, *y(2010)), u(200e9, *y(2020))], OperatingIncomeLoss=[u(20e9, *y(2010)), u(50e9, *y(2020))],
              StockholdersEquity=[u(40e9, "2010-12-31"), u(80e9, "2020-12-31")], LongTermDebtNoncurrent=[u(20e9, "2020-12-31")],
              CashAndCashEquivalentsAtCarryingValue=[u(10e9, "2020-12-31")])
    a, b = c.history(f)
    assert (a["capital"], b["capital"]) == (40, 90) and a["margin"] == 0.2 and round(b["roic"], 3) == round(50 * .79 / 90, 3)
    n, g, m = c.span([a, b], 2010, 2020)
    assert n == 2 and round(g, 3) == 0.072 and m == 2


def test_tiny_capital_is_blank():
    f = facts(Revenues=[u(100e9, "2015-12-31", "2015-01-01")], StockholdersEquity=[u(1e9, "2015-12-31")])
    assert c.history(f)[0]["turn"] is None


def test_lease_total_only_and_notes_payable_are_counted():
    f = facts(Revenues=[u(100e9, "2025-12-31", "2025-01-01")], StockholdersEquity=[u(40e9, "2025-12-31")],
              FinanceLeaseLiability=[u(30e9, "2025-12-31")], FinanceLeaseLiabilityNoncurrent=[u(25e9, "2025-12-31")],
              LongTermNotesPayable=[u(50e9, "2025-12-31")])
    r = c.history(f)[0]
    assert r["capital"] == 120 and not r["nodebt"]


def test_total_revenue_wins_over_contract_revenue_filed_together():
    """월마트처럼 한 공시에 총매출(Revenues)과 계약 매출(순매출)이 함께 있으면 총매출 — 더 늦게 낸 공시는 그대로 앞선다."""
    y25 = ("2026-01-31", "2025-02-01")
    y24 = ("2025-01-31", "2024-02-01")
    f = facts(Revenues=[u(713e9, *y25, filed="2026-03-13"), u(681e9, *y24, filed="2025-03-14")],
              RevenueFromContractWithCustomerExcludingAssessedTax=[u(706e9, *y25, filed="2026-03-13"), u(674e9, *y24, filed="2026-03-13")])
    assert [r["revenue"] for r in c.history(f)] == [674.0, 713.0]
