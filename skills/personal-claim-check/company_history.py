"""회사의 해마다 매출·영업이익률·재투자 효율·투자수익률을 SEC 공시 숫자로 뽑는다 (비교군 만들기).

  python company_history.py MSFT AMZN --from 2008
  python company_history.py CSCO --span 2008 2018     두 해를 견줘 몇 배·해마다 몇 %·늘어난 매출÷늘어난 자본
키 없음. 2008년 무렵부터만 있다(그 앞은 연간보고서 원문을 따로 찾는다).
투하자본 = 자기자본 + 이자 내는 빚 + 리스 빚 - 현금·단기투자. 장기로 분류한 투자자산은 못 빼서 회사끼리 견주는 어림값이다.
투자수익률은 세율 21% 로 어림. 회사마다 항목 이름이 달라 빚·리스를 놓칠 수 있다. 카드에 쓸 회사는 '※' 를 보고, 다른 계산과 한 번 견준다.
값이 터무니없으면(투하자본이 0 근처) '-'.
"""
import argparse, datetime as dt, json, sys, urllib.request

# 기호 목록 파일(www.sec.gov)은 403 이라 쓰지 않는다. 없는 회사는 번호를 직접 넣는다: python company_history.py 1045810
CIK = {"MSFT": 789019, "AMZN": 1018724, "GOOGL": 1652044, "NVDA": 1045810, "AAPL": 320193, "CSCO": 858877, "INTC": 50863,
       "ORCL": 1341439, "META": 1326801, "KO": 21344, "IBM": 51143, "TSLA": 1318605, "T": 732717, "VZ": 732712,
       "UBER": 1543151, "CRM": 1108524, "ADBE": 796343, "AMD": 2488, "WMT": 104169}
UA = {"User-Agent": "research-client/1.0"}   # 이름·메일을 넣지 않는다
REV = ["Revenues", "SalesRevenueNet", "RevenueFromContractWithCustomerExcludingAssessedTax",
       "RevenueFromContractWithCustomerIncludingAssessedTax"]


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.load(r)


def _latest(rows):
    """같은 날짜가 여러 번 나오면 가장 나중에 낸 공시 값."""
    out = {}
    for u in rows:
        if u["form"].startswith("10-K") and (u["end"] not in out or u["filed"] >= out[u["end"]][1]):
            out[u["end"]] = (u["val"], u["filed"])
    return {k: v[0] for k, v in out.items()}


def _rows(facts, tag):
    return facts["facts"].get("us-gaap", {}).get(tag, {}).get("units", {}).get("USD", [])


def yearly(facts, tags):
    """tags 는 앞쪽이 우선 — 같은 날 낸 공시에 둘 다 있으면 앞 것(Revenues=총매출, 계약 매출은 그 일부일 수 있음)."""
    def full(u):
        return u.get("start") and 350 <= (dt.date.fromisoformat(u["end"]) - dt.date.fromisoformat(u["start"])).days <= 380
    return _latest([u for t in reversed(tags) for u in _rows(facts, t) if full(u)])  # _latest 는 같은 날이면 뒤의 것


def history(facts):
    """[{end, revenue, margin, capital, turn, roic}] — 단위는 십억 달러."""
    at = lambda t: _latest(_rows(facts, t))
    rev, op = yearly(facts, REV), yearly(facts, ["OperatingIncomeLoss"])
    eq = [at("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"), at("StockholdersEquity")]
    lt = [at("LongTermDebtNoncurrent"), at("LongTermDebtAndCapitalLeaseObligations"), at("NotesPayableNoncurrent"),
          at("LongTermNotesPayable"), at("LongTermNotesAndLoans")]
    total, dcur = at("LongTermDebt"), at("DebtCurrent")
    cur = [at("LongTermDebtCurrent"), at("LongTermDebtAndCapitalLeaseObligationsCurrent"), at("NotesPayableCurrent")]
    short = [at("CommercialPaper"), at("ShortTermBorrowings")]
    # 리스 빚은 합계만 적는 회사(마이크로소프트)와 나눠 적는 회사가 있다. 둘 중 큰 쪽.
    lease = [(at(k + "LeaseLiability"), at(k + "LeaseLiabilityCurrent"), at(k + "LeaseLiabilityNoncurrent")) for k in ("Operating", "Finance")]
    cash_all, cash = at("CashCashEquivalentsAndShortTermInvestments"), at("CashAndCashEquivalentsAtCarryingValue")
    sec = [at("MarketableSecuritiesCurrent"), at("ShortTermInvestments"), at("AvailableForSaleSecuritiesCurrent"),
           at("AvailableForSaleSecuritiesDebtSecuritiesCurrent"), at("AvailableForSaleSecuritiesDebtSecurities")]
    pick = lambda e, ds: next((d[e] for d in ds if e in d), 0)
    out = []
    for e in sorted(rev):
        row = {"end": e, "revenue": rev[e] / 1e9, "margin": op[e] / rev[e] if e in op and rev[e] else None,
               "capital": None, "turn": None, "roic": None, "nodebt": False}
        if any(e in d for d in eq):
            now = pick(e, cur)
            debt = (pick(e, lt) or max(total.get(e, 0) - now, 0)) + (dcur.get(e) or now + pick(e, short))
            c = pick(e, eq) + debt + sum(max(t.get(e, 0), a.get(e, 0) + b.get(e, 0)) for t, a, b in lease) - (cash_all.get(e) or cash.get(e, 0) + pick(e, sec))
            row["capital"] = c / 1e9
            row["nodebt"] = debt == 0
            if c > rev[e] * 0.05:
                row["turn"] = rev[e] / c
                row["roic"] = op[e] * 0.79 / c if e in op else None
        out.append(row)
    return out


def span(rows, a, b):
    """a 해에서 b 해까지: (몇 배, 해마다 성장, 늘어난 매출÷늘어난 자본)"""
    x, y = (next(r for r in rows if r["end"][:4] == str(k)) for k in (a, b))
    times = y["revenue"] / x["revenue"]
    more = (y["capital"] - x["capital"]) if None not in (x["capital"], y["capital"]) else 0
    return times, times ** (1 / (b - a)) - 1, (y["revenue"] - x["revenue"]) / more if more > 0 else None


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tickers", nargs="+"); ap.add_argument("--from", dest="start", type=int, default=2008)
    ap.add_argument("--span", nargs=2, type=int)
    a = ap.parse_args()
    f = lambda v, s: "-" if v is None else format(v, s)
    for t in a.tickers:
        cik = int(t) if t.isdigit() else CIK.get(t.upper())
        if cik is None:
            print(f"{t}: 모르는 기호. SEC 회사 번호(CIK)를 숫자로 넣는다"); continue
        rows = history(get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"))
        print(f"\n{t.upper()}  (결산 | 매출 십억 달러 | 영업이익률 | 매출÷투하자본 | 투자수익률)")
        if a.span:
            n, g, m = span(rows, *a.span)
            print(f"  {a.span[0]}→{a.span[1]}: {n:.1f}배, 해마다 {g:.0%}, 늘어난 매출÷늘어난 자본 {f(m, '.2f')}")
            continue
        for r in rows:
            if int(r["end"][:4]) >= a.start:
                print(f"  {r['end'][:7]} | {r['revenue']:.1f} | {f(r['margin'], '.0%')} | {f(r['turn'], '.2f')} | {f(r['roic'], '.0%')}{'  ※빚 항목 못 찾음' if r['nodebt'] else ''}")


if __name__ == "__main__":
    main()
