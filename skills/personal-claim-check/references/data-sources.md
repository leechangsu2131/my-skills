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
| 한국 기업 공시 | DART | 투자 저장소 `scripts/dart_deep.py`. 받은 것은 드라이브 `invest/data/finance/dart_deep/<종목>/`. **배당 표는 당기·전기·전전기 칸**을 확인하고, 최대주주는 본인과 특수관계인 합계를 나눠 적는다. **추가상장·변경상장(소각 완료)은 DART 목록에 없고 한국거래소 KIND(`kind.krx.co.kr`)에만 있다**(12-30) |

**막힌 곳**: oracle.com·PwC·BusinessWire(403), 국가법령정보센터 별표. 같은 주소를 되풀이해 두드리지 말고 다른 출처로 간다.

- 옛 10-K·10-Q(1990년대)가 companyfacts 에 없음 → 2007년 매출까지 빠져 있음 → SEC EDGAR 원문(.txt/.htm)으로 바로 연다(PTC 1995~2006·오토데스크 1995 10-K 열림)
- Form 4 주소가 안 열림 → `xslF345X05/form4.xml` 같은 고정 경로는 바뀜 → `submissions/CIK*.json` 의 `primaryDocument` 값을 쓴다
- 발표회 녹취·공식 자료·블로그가 403 → adobe.com·roic.ai·microsoft.com·Justia 가 403 차단 → 녹취는 fool.com·gloom.sh 두 곳을 대조한다(gloom.sh 는 단어 누락·오탈자 있음, 나머지는 검색 글 표시)
- 증권사 설문 원문을 못 엶 → 기관 전용이거나 news.futunn.com 처럼 자바스크립트 필수 → 외부 공개 PDF 를 찾고(키뱅크 420명 설문 PDF 열림), 없으면 표본 수·질문 원문·순위는 못 찾음으로 남긴다
- 옛 잡지 가격 원문이 안 보임 → 요약 글만 보면 조건이 빠짐 → archive.org 스캔 면을 연다(PC Magazine 1987-04-14 열림; PC Week 1991·LA Times 1998 은 미열람)
- companyfacts 숫자가 예전 보도와 다름 → 같은 결산일에 최초·중단영업·ASC 606 재작성 값이 섞임 → `filed` 날짜별로 나눠 계속영업 기준을 맞춘다

**견줄 때 자주 틀리는 것**: 시작점(폭락 바로 뒤에서 시작하면 뭐든 좋아 보인다), 명목과 실질, 원화와 달러, 분기와 연간, 지금까지 살아남은 종목만 세기.
