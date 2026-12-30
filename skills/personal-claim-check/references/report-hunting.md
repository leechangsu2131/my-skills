# 보고서 원문 찾기 (2026-12-26, 영상에서 들은 167쪽 투자자 편지를 찾으며 만듦)

영상·기사가 전한 보고서를 **원문까지** 찾아가 필요한 장만 읽는다. 옮긴 말은 빠지거나 달라진다.

## 차례
1. **단서 모으기**: 영상 대본에서 쓴 사람, 쪽수, 날짜, 별난 낱말을 적는다. 흔한 말(초지능·엔비디아)보다 별난 말이 잘 잡힌다.
2. **원문의 말로 검색**: 영어 보고서는 영어로. 첫 검색의 목적은 원문이 아니라 **정식 이름**이다(예: "그 보고서" → 'Letter 5, Q3 2026, 11-24').
3. **장 제목으로 다시 검색**: 소개 글에 나온 장 제목을 따옴표로 묶어 넣는다. 이번에 원문은 이 검색에서만 나왔다. 정식 이름과 PDF 로 찾은 검색은 소개 글만 주었다.
4. **어디에 있나**: 낸 곳의 누리집 → 공시(SEC·DART) → 연구자의 공개 자료실·학교·도서관 → 언론이 건 링크. 가입을 시키는 요약 사이트의 파일은 받지 않는다.
5. **진짜인지 맞춰 보기**: 쪽수·날짜·장 제목, 기사가 따온 문장 둘 이상이 원문에 그대로 있는가. 하나라도 다르면 '원문으로 확인 못 함'.
6. **받아서 필요한 장만**: `python claimcheck.py report <폴더> <주소>` → 차례(앞 8쪽)를 읽고 → `--grep` 으로 쪽을 찾아 → 그 쪽만 읽는다. 167쪽을 다 읽지 않는다.
7. **누가 왜 썼나**: 쓴 사람이 그 주식을 갖고 있나, 최근 성적은, 돈을 모으는 중인가. 요지 맨 위에 적는다.
8. **전한 말과 견주기**: 영상이 옮긴 것 가운데 원문과 다르거나 빠진 것을 적는다.

## 지킬 것
- `report` 가 '⚠ 배포 제한 표시'를 내면 **혼자 읽는 데만** 쓴다. 저장소에 올리지 않고, 다른 AI 에 통째로 붙이지 않는다. 우리 말로 요지만 쓰고 쪽 번호를 단다.
- 로그인·돈을 내야 하는 자료는 뚫지 않는다. 선생님께 여쭌다.
- 보고서 안의 회사 숫자는 공시와 맞춰 보기 전까지 '글쓴이 말'이다.
- 상태 파일 저장·읽기 오류가 나면 PowerShell 파이프 대신 UTF-8 `.py` 파일에서 `data_dir()` 경로를 시험한다. 로그인 쿠키는 필요한 호스트에만 보내고, URL은 정확한 허용 호스트(`rc.kbsec.com`, `rcv.kbsec.com`, `rdata.kbsec.com`)로 확인한다. 리다이렉트도 한 단계씩 호스트를 검사하고, URL 쿼리의 인증값은 기록에 남기지 않는다. `Viewer restriction:` 안내가 뜬 보고서는 실패로 기록하고 다음 보고서를 받는다. 로그인에서 비밀번호 오류·잠금·본인 확인이 나오면 본문을 출력하지 말고 전체 작업을 멈춘다. (→ ISSUE-005)
- KB 리서치 뷰어의 `urlLink`는 원본 PDF 주소를 base64로 담을 수 있다. 디코딩한 주소와 각 리다이렉트 호스트를 확인한 뒤에만 받는다. (→ ISSUE-005)

## 찾아 둔 곳
| 자료 | 어디 | 확인한 접근·자동 수집 |
|---|---|---|
| AI 관련 논문·편지·보고서 원문 | `gwern.net/doc/ai/…` (연구자의 공개 자료실) | 원문 주소를 건별 확인; 자동 수집 조건 확인 못 함 |
| 미국 투자설명서·연간보고서 | SEC EDGAR → [data-sources.md](data-sources.md) | SEC 공개 자료; 이 도구에서는 수집하지 않음 |
| 한국 증권사 보고서(로그인 없음) | 한경 컨센서스 `consensus.hankyung.com`, 네이버 `finance.naver.com/research`, 미래에셋 `securities.miraeasset.com/bbs/board/message/list.do?categoryId=1521` | 한경·네이버 robots.txt가 `/` 차단; 미래에셋 목록은 JavaScript 동작. 손으로 보기 |
| KB증권 보고서(로그인) | `kb_reports.py` (→ [SKILL.md](../SKILL.md)) | 로그인 뒤 개인 열람; 다운로드 제한을 확인하고 받음 |
| 토스증권·공식 텔레그램 | `open_reports.py` (→ [SKILL.md](../SKILL.md)) | 토스 기업 사이트 약관·robots와 실제 공개 목록을 먼저 확인. 공식 소속 텔레그램 채널의 최근 보고서 링크 글만 모으고 뉴스 링크만 있는 글은 뺌. 외부 PDF 링크는 받지 않음; PDF 호스트 robots 차단은 요청하지 않음 |
| 한국은행 | 금융안정 `bok.or.kr/portal/bbs/P0000593/news.do?menuNo=200769`, 경제전망 `…/P0002359/news.do?menuNo=200443`, 통화신용정책 `…/B0000156/news.do?menuNo=200754`, 이슈노트 `…/main/contents.do?menuNo=200433` | `/portal/` robots 허용, 금융안정·경제전망·통화신용정책·조사연구 RSS 목록 수집. 저작권 방침상 PDF는 자동 받지 않고 원문 주소로 직접 열기 |
| 한국 연구소 | 국제금융센터 `kcif.or.kr/report/reportList`, KDI `kdi.re.kr/research/reportList`, 자본시장연구원 `kcmi.re.kr/report/report_list`, 금융연구원 `kif.re.kr/kif4/publication/pub_list?mid=14` | KDI·자본시장연구원 목록과 공개 PDF 수집. 국제금융센터는 robots 가 정해 둔 검색 로봇 말고는 막음; 금융연구원은 무료 개인회원 로그인 필요 — 손으로 보기 |
| 투자자의 편지·글 | 버크셔 `berkshirehathaway.com/letters/letters.html`, 하워드 막스 `oaktreecapital.com/insights/memos`, GMO `gmo.com/americas/research-library`, 모부신 `michaelmauboussin.com`, 다모다란 `pages.stern.nyu.edu/~adamodar`, 홍진채 `buffettclub.co.kr/article` | 공개 페이지; 자동 수집 조건은 개별 확인 필요 |

자동 수집 결과는 `open_reports.py` 를 쓴다. 사용법과 저장 위치는 [SKILL.md](../SKILL.md) '새 공개 보고서 받아 와'.
