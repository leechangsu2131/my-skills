# 자료를 어디서 받나 (2026-12-25 에 써 본 것)

| 찾는 것 | 어디서 | 메모 |
|---|---|---|
| 주가·지수·환율·금 | `claimcheck.py prices` (야후) | 배당을 넣은 수정 종가. 원화 환율 `KRW=X`, 변동성 `^VIX`, 금 `GC=F`, 미국 10년 금리 `^TNX` |
| 미국 금리·고용·신용 | `claimcheck.py fred` (키 필요 없음) | `DGS10` 10년 금리, `ICSA` 실업수당 청구, `BAA10Y` 회사채 금리 차(1986\~). `BAMLH0A0HYM2` 는 최근 몇 해만 줌 |
| 집값 | FRED 의 국제결제은행 지수 | 전국 명목 `QKRN628BIS`(한국)·`QAUN628BIS`(호주)·`QCAN628BIS`(캐나다), 실질은 `QKRR628BIS`. **서울이 아니라 전국**, 분기 자료 |
| 한국 금리 | FRED | 단기 `IRSTCI01KRM156N`, 10년 `IRLTLT01KRM156N`. 한국은행 기준금리와 조금 다름 |
| 서울 집값 주간·연령대별 | 한국부동산원을 옮긴 기사 | 기간을 꼭 적는다. 임대 제외인지, 매매인지 전세인지 |
| 한국 돈의 양(M2) | 한국은행 ECOS | FRED 쪽은 2017·2023년에서 끊김 → 쓰지 않는다 |
| 미국 기업 공시 | SEC EDGAR | 검색으로 정확한 문서 주소(`sec.gov/Archives/…`)를 찾아 `web-fetch` 로 연다(12-25 여섯 건 모두 열림). 긴 10-Q 는 뒤가 잘리니 주석 숫자는 못 봤으면 못 봤다고 적는다 |
| 미국 기업의 해마다 숫자 | `company_history.py` (SEC `data.sec.gov` companyfacts, 키 없음) | 2008년 무렵부터. 그 앞은 연간보고서 원문. `www.sec.gov` 의 기호 목록은 403 이라 회사 번호(CIK)를 넣는다 |
| 업종별 자본비용·투자수익률 | 다모다란 `pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/` 의 `wacc.html`·`roc.html` | 해마다 1월에 바뀜. 기준 달을 적는다 |
| 아주 큰 투자설명서(424B4) | 듀엣이나 반중력에 맡김 | `web-fetch` 는 10MB 를 넘으면 못 연다. 둘이 따로 읽어 같은지로 확인 |
| 매출 크기별 성장률 분포 | The Base Rate Book(2016) PDF | `pdftotext -layout`, 표는 21쪽 언저리. 물가를 뺀 성장률 |
| 등급별 부도율 | 다모다란 엑셀 'Failure Rate worksheet' 탭 | 1\~10년 누적. S&P 원문은 못 열어 봄 |
| 미국 은행 이익률 | FDIC 'Statistics At A Glance: Historical Trends' PDF | 자기자본이익률 2005년부터 |
| 한국 기업 공시 | DART | 투자 저장소 `scripts/dart_deep.py`. 받은 것은 드라이브 `invest/data/finance/dart_deep/<종목>/`. **배당 표는 당기·전기·전전기 칸**을 확인하고, 최대주주는 본인과 특수관계인 합계를 나눠 적는다 |

**막힌 곳**: oracle.com·PwC·BusinessWire(403), 국가법령정보센터 별표. 같은 주소를 되풀이해 두드리지 말고 다른 출처로 간다.

**견줄 때 자주 틀리는 것**: 시작점(폭락 바로 뒤에서 시작하면 뭐든 좋아 보인다), 명목과 실질, 원화와 달러, 분기와 연간, 지금까지 살아남은 종목만 세기.
