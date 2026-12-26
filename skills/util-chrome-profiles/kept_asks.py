"""창을 닫아도 세로줄 '답할 것'이 남게 — 닫힌 창의 할 일 목록(ISSUE-260). 화면 없는 것만.

대화 주소마다 한 건을 이 PC 의 state/kept_asks.json 에 적는다. 열린 창에 있는 동안은 보이지 않고(열린 줄이 이미 있음),
창이 닫히면 보인다. 답한 것·끝난 것·다른 대화로 옮긴 것은 지운다.
"""
from __future__ import annotations

import json
from pathlib import Path

import atomic_file

FILE_NAME = "kept_asks.json"
KEEP_SECONDS = 7 * 24 * 3600
RUNNING = ("답하는 중", "보낸 뒤 대기")
READ = ("끝남", "내 답 필요")


def load(path: Path) -> dict[str, dict]:
    """파일이 없거나 깨졌으면 빈 목록."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return {url: {**rec, "closed_at": float(rec.get("closed_at") or 0), "since": float(rec.get("since") or 0)}
                for url, rec in data.items() if isinstance(rec, dict) and rec.get("key") and rec.get("url") == url}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def _card_verdict(card: dict) -> str:
    """'답할 것'이 아닌 열린 카드의 대화를 어떻게 할까: 'drop'(답했거나 끝남) / 'keep'(그대로 두고 안 보임)."""
    status = str(card.get("status") or "")
    if status in RUNNING or card.get("put_away") or card.get("settled"):
        return "drop"
    if card.get("viewing"):   # 확인차 다른 대화를 보는 중 — 그 대화의 답은 지금 못 읽었다(ISSUE-131)
        return "keep"
    if card.get("old") and (card.get("kind") == "ask" or card.get("mine")):
        return "keep"
    # '끝남' 상태여도 답에 선생님 몫이 남아 있으면 닫힌 뒤 보여 준다.
    if card.get("mine"):
        return "keep"
    if status in READ and card.get("kind") not in ("stopped", "unread"):   # 소진·끊김은 물음이 풀린 것이 아니다
        return "drop"
    return "keep"


class KeptAsks:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.records = load(self.path)
        self._saved = self._dump()
        self._marks: dict[str, str] = {}

    def _dump(self) -> str:
        return json.dumps(self.records, ensure_ascii=False, sort_keys=True)

    def save(self) -> bool:
        """바뀐 때만 쓴다. 못 쓰면 다음 차례에 다시."""
        text = self._dump()
        if text == self._saved:
            return False
        try:
            atomic_file.write_text(self.path, text)
        except OSError:
            return False
        self._saved = text
        return True

    def drop(self, url: str) -> dict | None:
        rec = self.records.pop(url, None)
        self.save()
        return rec

    def update(self, asks: list[dict], cards: list[dict], windows: list[dict], now: float, *, done, mark) -> tuple[list[dict], list[str]]:
        """한 바퀴. asks = 지금 '답할 것' 줄(`side_bar.ask_rows`), cards = 열린 카드 전부,
        windows = [{hwnd, key, url, away, status, unread, full}], done(rec) = 닫힌 뒤 풀렸나, mark(답 글) = 같은 답 견줄 글.
        (보일 줄 — 오래 기다린 것부터, 이번에 처음 닫힌 것으로 남긴 이름들)을 돌려준다."""
        by_hwnd = {w["hwnd"]: w for w in windows}
        by_url: dict[str, list[dict]] = {}
        for w in windows:
            if w["url"]:
                by_url.setdefault(w["url"], []).append(w)
        card_by_url = {str(c.get("chat_url")): c for c in cards if c.get("chat_url")}
        unread_keys = {w["key"] for w in windows if w["unread"]}

        asking = set()
        for row in asks:
            url = row.get("url")
            if not url:
                continue
            asking.add(url)
            old = self.records.get(url) or {}
            win = by_hwnd.get(row["hwnd"])
            full = win["full"] if win and win["url"] == url else str(old.get("reply_full") or "")
            same = bool(old) and old.get("reply_full") == full
            self.records[url] = {
                "url": url, "key": row["key"], "name": row["name"], "group": row["group"], "title": row["title"],
                "text": row["snippet"], "ask_text": row["ask_text"], "mine": list(row["mine"]), "reply_full": full,
                "since": old["since"] if same else (row["since"] or now), "hwnd": row["hwnd"], "closed_at": 0.0,
            }

        shown, newly = [], []
        for url, rec in list(self.records.items()):
            if url in asking:
                continue
            card = card_by_url.get(url)
            if card is not None:
                if _card_verdict(card) == "drop":
                    del self.records[url]
                continue
            here = by_url.get(url)
            if here:   # 같은 계정의 다른 창(카드가 고르지 않은 창)에 떠 있음
                if any(w["status"] in RUNNING or (w["status"] in READ and w["full"] and rec.get("reply_full")
                                                  and self._mark(w["full"], mark) != self._mark(rec["reply_full"], mark))
                       for w in here):
                    del self.records[url]
                continue
            if rec["key"] in unread_keys:
                continue
            win = by_hwnd.get(rec.get("hwnd"))
            if not rec["closed_at"] and win and win["key"] == rec["key"]:   # 창은 그대로인데 이 대화가 아님
                if win["url"] or win.get("away"):   # 다른 대화·새 채팅으로 옮김. 다른 사이트 탭이 앞에 있는 것뿐이면 그대로 둔다
                    del self.records[url]
                continue
            if done(rec) or (rec["closed_at"] and now - rec["closed_at"] > KEEP_SECONDS):
                del self.records[url]
                continue
            if not rec["closed_at"]:
                rec["closed_at"] = now
                newly.append(str(rec.get("name") or ""))
            shown.append(rec)
        self.save()
        shown.sort(key=lambda r: (r["since"], r["url"]))
        return [{k: v for k, v in r.items() if k != "reply_full"} for r in shown], newly

    def _mark(self, text: str, mark) -> str:
        """답 글이 그대로면 다시 계산하지 않는다(1~3초마다 도는 자리)."""
        found = self._marks.get(text)
        if found is None:
            if len(self._marks) > 500:
                self._marks.clear()
            found = self._marks[text] = mark(text)
        return found
