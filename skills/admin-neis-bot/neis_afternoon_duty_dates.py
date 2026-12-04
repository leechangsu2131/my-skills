#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""로그인한 교사의 NEIS 개인 복무·출장 기록에서 오후 시간을 읽어 출력한다.

개인근무상황관리와 개인출장관리의 정상 조회 화면만 사용한다. 학생·동료 정보,
사유, 목적지, 연락처는 읽지 않으며 파일을 저장하거나 NEIS를 변경하지 않는다.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any

for _key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
    os.environ.pop(_key, None)
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"

DUTY_MENU = "개인근무상황관리"
TRIP_MENU = "개인출장관리"
DUTY_APP_ID = "edu/ga/srv/mym/mm/srv_mymmm00_m00"
TRIP_APP_ID = "edu/ga/srv/mym/mm/srv_mymmm03_m00"

_TIME_RE = re.compile(r"(?P<ampm>오전|오후)?\s*(?P<hour>\d{1,2})\s*(?::\s*(?P<minute>\d{2})|시(?:\s*(?P<minute_kr>\d{1,2})\s*분?)?)")
_DATE_RE = re.compile(r"(?P<year>20\d{2})[.\-/년 ]\s*(?P<month>\d{1,2})[.\-/월 ]\s*(?P<day>\d{1,2})")


@dataclass(frozen=True)
class DutyRecord:
    source: str
    start: date | None
    end: date | None
    kind: str
    period: str
    status: str
    afternoon: bool | None


def parse_hhmm(value: str) -> time:
    try:
        return datetime.strptime(value, "%H:%M").time()
    except ValueError as exc:
        raise argparse.ArgumentTypeError("시간은 HH:MM 형식이어야 합니다.") from exc


def parse_date(value: Any) -> date | None:
    raw = str(value or "").strip()
    digits = re.sub(r"\D", "", raw)
    if len(digits) >= 8:
        try:
            return datetime.strptime(digits[:8], "%Y%m%d").date()
        except ValueError:
            pass
    match = _DATE_RE.search(raw)
    if match:
        try:
            return date(int(match.group("year")), int(match.group("month")), int(match.group("day")))
        except ValueError:
            return None
    return None


def _clock_minutes(match: re.Match[str], previous_ampm: str | None) -> tuple[int, str | None]:
    ampm = match.group("ampm") or previous_ampm
    hour = int(match.group("hour"))
    minute = int(match.group("minute") or match.group("minute_kr") or 0)
    if minute > 59 or hour > 23:
        raise ValueError("시간 값이 범위를 벗어났습니다.")
    if ampm:
        if hour < 1 or hour > 12:
            raise ValueError("오전/오후 표기와 시각을 확인해 주세요.")
        if ampm == "오후" and hour != 12:
            hour += 12
        elif ampm == "오전" and hour == 12:
            hour = 0
    return hour * 60 + minute, ampm


def period_overlaps_afternoon(period: str, afternoon_start: time) -> bool | None:
    matches = list(_TIME_RE.finditer(period or ""))
    if len(matches) < 2:
        return None
    try:
        minutes: list[int] = []
        ampm = None
        for match in matches:
            minute, ampm = _clock_minutes(match, ampm)
            minutes.append(minute)
    except ValueError:
        return None
    threshold = afternoon_start.hour * 60 + afternoon_start.minute
    for index in range(0, len(minutes) - 1, 2):
        start_minute, end_minute = minutes[index:index + 2]
        if end_minute < start_minute:
            end_minute += 24 * 60
        if end_minute > threshold:
            return True
    return False


def _value(row: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = row.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def _in_range(start: date | None, end: date | None, from_day: date, to_day: date) -> bool:
    if start is None:
        return False
    end = end or start
    return start <= to_day and end >= from_day


def normalize_duty_rows(rows: list[dict[str, Any]], from_day: date, to_day: date, afternoon_start: time) -> list[DutyRecord]:
    records = []
    for row in rows:
        start = parse_date(_value(row, "bgngYmd"))
        end = parse_date(_value(row, "endYmd")) or start
        if not _in_range(start, end, from_day, to_day):
            continue
        period = _value(row, "workSittnPrd")
        if not period and start:
            start_hm = _value(row, "bgngHm")
            end_hm = _value(row, "endHm")
            period = f"{start.isoformat()} {start_hm} ~ {end.isoformat()} {end_hm}".strip()
        overlap = period_overlaps_afternoon(period, afternoon_start)
        if overlap is False:
            continue
        records.append(DutyRecord(
            source="복무", start=start, end=end,
            kind=_value(row, "workSittnSclfNm") or "복무 종류 확인 필요",
            period=period or "시간 확인 필요",
            status=_value(row, "prgStsNm") or "상태 확인 필요",
            afternoon=overlap,
        ))
    return records


def normalize_trip_rows(rows: list[dict[str, Any]], from_day: date, to_day: date, afternoon_start: time) -> list[DutyRecord]:
    records = []
    for row in rows:
        start = parse_date(_value(row, "bgngYmd"))
        end = parse_date(_value(row, "endYmd")) or start
        if not _in_range(start, end, from_day, to_day):
            continue
        period = _value(row, "bsrpPrd")
        overlap = period_overlaps_afternoon(period, afternoon_start)
        if overlap is False:
            continue
        records.append(DutyRecord(
            source="출장", start=start, end=end,
            kind=_value(row, "bsrpScNm") or "출장 종류 확인 필요",
            period=period or "시간 확인 필요",
            status=_value(row, "atrzStsNm") or "상태 확인 필요",
            afternoon=overlap,
        ))
    return records


async def _find_page(browser: Any) -> Any:
    candidates = []
    for context in browser.contexts:
        for page in context.pages:
            try:
                info = await page.evaluate("""() => {
                  if (typeof cpr === 'undefined') return null;
                  const apps = cpr.core.Platform.INSTANCE.getAllRunningAppInstances();
                  const ids = apps.map(ai => ai?.app?.id || '').filter(Boolean);
                  return {host: location.host, ids};
                }""")
            except Exception:
                continue
            if info and info["host"].endswith("neis.go.kr") and any("srv_mymmm" in app_id for app_id in info["ids"]):
                candidates.append(page)
    if len(candidates) != 1:
        raise RuntimeError("복무 화면이 열린 NEIS 탭을 하나로 정하지 못했습니다. 다른 나이스 탭을 닫거나 복무 화면을 연 탭만 남겨 주세요.")
    return candidates[0]


async def _app_info(page: Any, app_id: str) -> dict[str, Any] | None:
    return await page.evaluate("""appId => {
      const apps = cpr.core.Platform.INSTANCE.getAllRunningAppInstances();
      const matches = apps.filter(ai => ai?.app?.id === appId);
      return matches.length ? {count: matches.length} : null;
    }""", app_id)


async def _open_screen(page: Any, menu_label: str, app_id: str) -> None:
    if await _app_info(page, app_id):
        return
    menu = page.locator("a").filter(has_text=menu_label).first
    try:
        await menu.click(timeout=5000)
    except Exception as exc:
        raise RuntimeError(f"나이스 화면 메뉴 '{menu_label}'을 열지 못했습니다. 복무 메뉴를 펼쳐 주세요.") from exc
    for _ in range(40):
        if await _app_info(page, app_id):
            return
        await page.wait_for_timeout(250)
    raise RuntimeError(f"'{menu_label}' 화면이 열리지 않았습니다.")


async def _query_screen(page: Any, app_id: str, dataset_id: str, from_day: date, to_day: date, date_fields: tuple[str, str]) -> list[dict[str, Any]]:
    setup = await page.evaluate("""({appId, fromField, toField, fromValue, toValue}) => {
      const ai = cpr.core.Platform.INSTANCE.getAllRunningAppInstances().find(x => x?.app?.id === appId);
      const search = ai?.lookup('dmSearch');
      const button = ai?.lookup('btnSearch');
      if (!ai || !search || !button) return {error:'조회 조건 또는 조회 버튼을 찾지 못했습니다.'};
      search.setValue(fromField, fromValue);
      search.setValue(toField, toValue);
      return {ok:true};
    }""", {
        "appId": app_id,
        "fromField": date_fields[0],
        "toField": date_fields[1],
        "fromValue": from_day.strftime("%Y%m%d"),
        "toValue": to_day.strftime("%Y%m%d"),
    })
    if not setup or not setup.get("ok"):
        raise RuntimeError((setup or {}).get("error", "조회 조건을 설정하지 못했습니다."))
    async with page.expect_response(lambda response: ".do" in response.url and "srv_mym" in response.url, timeout=30000):
        await page.evaluate("""appId => cpr.core.Platform.INSTANCE.getAllRunningAppInstances().find(x => x?.app?.id === appId).lookup('btnSearch').click()""", app_id)
    await page.wait_for_timeout(350)
    result = await page.evaluate("""({appId, datasetId}) => {
      const ai = cpr.core.Platform.INSTANCE.getAllRunningAppInstances().find(x => x?.app?.id === appId);
      const ds = ai?.lookup(datasetId);
      if (!ds?.getRowCount) return {error:`${datasetId} 목록을 찾지 못했습니다.`};
      const columns = ds.getColumnNames?.() || [];
      const allowed = appId.endsWith('srv_mymmm00_m00')
        ? ['workSittnSclfNm','bgngYmd','bgngHm','endYmd','endHm','workSittnPrd','prgStsNm']
        : ['bsrpScNm','bgngYmd','endYmd','bsrpPrd','atrzStsNm'];
      const rows = [];
      for (let i=0; i<ds.getRowCount(); i++) {
        const row = {};
        for (const col of allowed) if (columns.includes(col)) row[col] = ds.getValue(i,col);
        rows.push(row);
      }
      return {rows};
    }""", {"appId": app_id, "datasetId": dataset_id})
    if result.get("error"):
        raise RuntimeError(result["error"])
    return result.get("rows", [])


async def run(args: argparse.Namespace) -> int:
    from_day, to_day = date.fromisoformat(args.start), date.fromisoformat(args.end)
    if to_day < from_day:
        raise ValueError("종료일은 시작일보다 빠를 수 없습니다.")
    if (to_day - from_day).days > 220:
        raise ValueError("조회 기간은 221일보다 짧게 지정해 주세요.")
    afternoon_start = args.afternoon_start
    from playwright.async_api import async_playwright

    async with async_playwright() as playwright:
        browser = await playwright.chromium.connect_over_cdp("http://127.0.0.1:9222")
        page = await _find_page(browser)
        await _open_screen(page, DUTY_MENU, DUTY_APP_ID)
        duty_rows = await _query_screen(page, DUTY_APP_ID, "dsMain", from_day, to_day, ("workYmdFrom", "workYmdTo"))
        await _open_screen(page, TRIP_MENU, TRIP_APP_ID)
        trip_rows = await _query_screen(page, TRIP_APP_ID, "dsBsrp", from_day, to_day, ("bsrpBgngYmd", "bsrpEndYmd"))
        records = normalize_duty_rows(duty_rows, from_day, to_day, afternoon_start)
        records.extend(normalize_trip_rows(trip_rows, from_day, to_day, afternoon_start))
        # NEIS 목록을 두 번 조회해 같은 항목이 중복된 경우만 제거한다.
        unique = {(r.source, r.start, r.end, r.kind, r.period, r.status): r for r in records}
        _print_records(list(unique.values()), from_day, to_day, afternoon_start)
        await browser.close()
    return 0


def _print_records(records: list[DutyRecord], from_day: date, to_day: date, afternoon_start: time) -> None:
    print(f"조회 기간: {from_day.isoformat()} ~ {to_day.isoformat()}")
    print(f"오후 기준: {afternoon_start.strftime('%H:%M')} 이후와 겹치는 개인 복무·출장")
    if not records:
        print("해당하는 복무 기록이 없습니다.")
        return
    print("날짜(기간) | 구분 | 복무 종류 | 시간 | 결재 상태 | 메모")
    print("-----------|------|-----------|------|-----------|-----")
    for item in sorted(records, key=lambda row: (row.start or date.min, row.source, row.kind, row.period, row.status)):
        dates = item.start.isoformat() if item.start == item.end else f"{item.start} ~ {item.end}"
        note = "시간 확인 필요" if item.afternoon is None else ""
        print(f"{dates} | {item.source} | {item.kind} | {item.period} | {item.status} | {note}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="학기 중 오후 개인 복무·출장 날짜와 시간을 읽어 출력합니다.")
    parser.add_argument("--start", required=True, help="조회 시작일(YYYY-MM-DD)")
    parser.add_argument("--end", required=True, help="조회 종료일(YYYY-MM-DD)")
    parser.add_argument("--afternoon-start", type=parse_hhmm, default=parse_hhmm("12:00"), help="오후 시작 시각(HH:MM, 기본 12:00)")
    return parser


def main() -> int:
    try:
        return asyncio.run(run(build_parser().parse_args()))
    except Exception as exc:
        print(f"조회하지 못했습니다: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
