"""reply_watch 판단 부분 시험 (지비톡·윈도우 없이)."""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reply_watch as rw  # noqa: E402

QUOTE = "\n\n-------------------- 원본메시지 --------------------\n"


def watch(**kw):
    base = {"id": 1, "created": "2026-12-22T10:30", "status": "waiting", "to": "", "sent": "", "keywords": [],
            "done": rw.DEFAULT_DONE, "task": "", "cmd": "", "expires": "2026-12-25"}
    base.update(kw)
    return base


def test_split_reply():
    assert rw.split_reply("입력했습니다." + QUOTE + "영어 10번 평어 부탁드려요") == ("입력했습니다.", "영어 10번 평어 부탁드려요")
    assert rw.split_reply("그냥 쪽지\r\n둘째 줄") == ("그냥 쪽지\n둘째 줄", "")


def test_name_in_tolerates_ocr_spacing_and_one_wrong_letter():
    assert rw.name_in("강경 실 교사(영양) (화전조 =", "강경실")
    assert rw.name_in("김정신 교사(초등)", "김정선")      # 한 글자 틀림
    assert not rw.name_in("강경 실 교사(영양)", "김정선")
    assert not rw.name_in("", "김정선")


def test_reply_to_my_note_is_sure_even_when_minimized():
    w = watch(to="김정선", sent="영어 10번 평어 부탁드려요")
    hit = rw.judge(w, "네 입력했어요~" + QUOTE + "영어  10번 평어\n부탁드려요", None)
    assert hit and hit["done"] and hit["how"].startswith("내가 보낸 글")


def test_reply_without_done_word_is_reported_but_not_done():
    hit = rw.judge(watch(sent="영어 10번 평어"), "언제까지 하면 될까요?" + QUOTE + "영어 10번 평어", None)
    assert hit and not hit["done"]


def test_done_word_only_in_quote_does_not_count():
    hit = rw.judge(watch(sent="입력 부탁"), "네 알겠습니다" + QUOTE + "입력 부탁드려요. 완료되면 알려 주세요", None)
    assert hit and not hit["done"]


def test_sender_by_ocr():
    w = watch(to="김정선")
    assert rw.judge(w, "결재 완료했습니다", "김정선 교사(초등)(화천초)")["done"]
    assert rw.judge(w, "결재 완료했습니다", "강경실 교사(영양)") is None


def test_other_reply_with_known_sent_text_is_ignored():
    w = watch(to="김정선", sent="영어 10번 평어")
    assert rw.judge(w, "감사합니다 했어요" + QUOTE + "친목회 회비 안내", None) is None


def test_minimized_reply_without_sent_text_asks_as_unsure():
    w = watch(to="김정선")
    hit = rw.judge(w, "네 했습니다" + QUOTE + "무엇이든", None)
    assert hit and hit.get("unsure")
    assert rw.judge(w, "네 알겠어요" + QUOTE + "무엇이든", None) is None   # '했다'가 없으면 묻지 않음
    assert rw.judge(w, "오늘 회식 있습니다 완료", None) is None             # 회신 아님 + 보낸 사람 모름


def test_keywords_when_sender_unknown():
    w = watch(keywords=["평어"])
    assert rw.judge(w, "10번 평어 넣었어요", None)["done"]


def test_expire():
    ws = [watch(expires="2026-12-21"), watch(id=2, expires="2026-12-22")]
    assert rw.expire(ws, date(2026, 12, 22))
    assert [w["status"] for w in ws] == ["expired", "waiting"]


def test_prompt_has_task_reply_and_original():
    w = watch(to="김정선", task="일괄저장 이어서")
    body = "입력했어요" + QUOTE + "영어 10번 평어 부탁"
    text = rw.build_prompt(w, body, rw.judge(watch(sent="영어 10번"), body, None))
    assert "일괄저장 이어서" in text and "입력했어요" in text and "영어 10번 평어 부탁" in text
    assert "먼저 묻는다" in text


def test_session_handover_writes_prompt_and_log_without_terminal(tmp_path, monkeypatch):
    monkeypatch.setattr(rw, "folder", lambda: tmp_path)
    monkeypatch.setattr(rw.subprocess, "Popen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("터미널을 켜면 안 됨")))
    w = watch(to="김정선", task="이어서", hand="session")
    msg = rw.hand_over(w, "완료했습니다", {"how": "시험", "done": True, "reply": "완료했습니다"})
    assert msg.startswith("맡김(대화창)")
    assert "맡김(대화창)" in (tmp_path / "events.log").read_text(encoding="utf-8")
    assert list((tmp_path / "runs").glob("*-w1.md"))
