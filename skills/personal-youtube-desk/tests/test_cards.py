"""cards.py — 인터넷·크롬 없이. 두 웹 도구를 부르는 자리만 대역으로 바꾼다. 대본은 지어낸 것."""
import importlib.util
import json
import os
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("MY_SKILLS_DATA_DIR", tempfile.mkdtemp(prefix="cards-test-"))
_spec = importlib.util.spec_from_file_location("youtube_desk_cards", Path(__file__).parents[1] / "cards.py")
cards = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cards)

SCRIPT = """## 지어낸 영상
- 채널: 가짜
- 올린 날: 확인 안 됨
- 주소: https://example.invalid
- 길이: 6:00
- 대본: 자동 자막(auto.txt)

[0:00:00] 안녕하세요 오늘은 화분에 물 주는 법을 말합니다
### 0:02:00 흙 살피기
[0:02:00] 흙 겉이 마르면 그때 물을
흠뻑 주시면 됩니다
[0:05:00] 겨울에는 물을 열흘에 한 번만 주세요
"""


def item(quote, when="0:02:00", content="겉흙이 마르면 물을 줍니다"):
    return {"내용": content, "근거": quote, "시각": when}


def good(core=None):
    return {"한줄": "물 주는 법", "핵심": core or [item("흙 겉이 마르면 그때 물을 흠뻑 주시면")],
            "쓸것": [{"방법": "겉흙을 만져 본다", "언제": "물 주기 전", "근거": "흙 겉이 마르면 그때 물을", "시각": "0:02:00"}],
            "조심": [], "자막의심": []}


def tree(card, cut=False):
    """제미나이 화면이 펼친 모양(닫는 괄호 없음, 줄마다 Copy path)."""
    lines = ["JSON", "Tree", "코드", "{"]

    def walk(key, value):
        lines.extend([str(key), ":"])
        if isinstance(value, str):
            lines.append(json.dumps(value, ensure_ascii=False))
        elif isinstance(value, dict):
            lines.append("{")
            for k, v in value.items():
                walk(k, v)
        else:
            lines.append("[" if value else "[]")
            for i, v in enumerate(value):
                walk(i, v)

    for key, value in card.items():
        walk(key, value)
    if cut:
        lines[-1] = '"끊긴 값'
    return "\nCopy path\n".join(lines)


@pytest.mark.parametrize("answer", [
    tree(good()),
    "```json\n" + json.dumps(good(), ensure_ascii=False) + "\n```",
    "JSON\n" + json.dumps(good(), ensure_ascii=False, indent=1),
])
def test_parse_both_shapes(answer):
    assert cards.parse(answer) == good()


def test_parse_tree_keeps_quotes_and_lists():
    card = good([item('그는 "마르면" 이라고 했습니다')])
    card["조심"] = ["광고가 있음"]
    assert cards.parse(tree(card)) == card


def test_parse_rejects_cut_value_and_missing_field():
    with pytest.raises(ValueError, match="끊김"):
        cards.parse(tree(good(), cut=True))
    with pytest.raises(ValueError, match="끊김|없음|Expecting|Unterminated"):
        cards.parse(json.dumps(good(), ensure_ascii=False)[:40])
    missing = good()
    del missing["조심"]
    for answer in (tree(missing), json.dumps(missing, ensure_ascii=False)):
        with pytest.raises(ValueError, match="빠진 칸"):
            cards.parse(answer)
    half = good()
    del half["쓸것"][0]["시각"]
    with pytest.raises(ValueError, match="빠진 칸"):
        cards.parse(tree(half))


def test_compare_catches_missing_changed_and_wrong_time():
    card = good([
        item("흙 겉이 마르면 그때 물을 흠뻑 주시면"),             # 줄이 바뀌는 곳을 지남
        item("물은 날마다 꼭 주어야 합니다"),                      # 없는 말
        item("흙 겉이 마르면 그때 물을 듬뿍 주시면"),              # 한 낱말 바뀜
        item("겨울에는 물을 열흘에 한 번만", when="0:00:00"),      # 틀린 시각
        item("겨울에는 물을 열흘에 한 번만", when="모름"),
        item("지어낸 영상"),                                      # 머리말은 대본이 아니고 너무 짧기도 함
    ])
    card["핵심"].append(item("흙 겉이 마르면 그때 물울 흠뻑"))      # 한 글자 바뀜
    result = cards.compare(card, cards.Script(SCRIPT))
    assert [result[f"핵심-{i}"]["결과"] for i in range(1, 8)] == ["통과", "없음", "없음", "시각", "시각", "없음", "없음"]
    assert result["핵심-4"]["초"] == 300 and "5:00" in result["핵심-4"]["까닭"]


def test_transcript_uses_render_video_without_making_folders(tmp_path, monkeypatch):
    (tmp_path / "auto.txt").write_text("[0:01] 화분 이야기를 시작합니다\n", encoding="utf-8")
    monkeypatch.setattr(cards.nb.yt, "find_existing_folder", lambda vid: tmp_path if vid == "a" else None)
    title, text = cards.transcript({"id": "a", "title": "가짜 [제목]"})
    assert title == "가짜 [제목]" and "[0:00:01] 화분 이야기를" in text and "· 영상:" not in text
    assert cards.transcript({"id": "b", "title": "없음"}) == ("없음", "")


@pytest.fixture
def playlist(tmp_path, monkeypatch):
    listed = [{"id": f"vid{i}", "title": f"영상{i}"} for i in range(1, 8)]
    monkeypatch.setattr(cards, "videos", lambda name: (name, listed))
    monkeypatch.setattr(cards, "transcript", lambda v: (v["title"], SCRIPT))
    monkeypatch.setattr(cards.nb.yt, "data_dir", lambda *a: tmp_path)
    return tmp_path / "영상정리" / "가짜목록"


def gemini(asked, fail_at=None, error="오류: Gemini 사용량 한도에 걸렸습니다.", card=None):
    def fake(source, prompt, out, account, timeout):
        asked.append(source.stem)
        if len(asked) == fail_at:
            return 2, error
        out.write_text(tree(card or good()), encoding="utf-8")
        return 0, ""
    return fake


@pytest.mark.parametrize("error", [
    "오류: Gemini 사용량 한도에 걸렸습니다.",
    "오류: 로그인이 필요합니다. `python gemini_web.py login`으로 로그인하세요.",
    "오류: gemini: 사람 확인 안내 — 2027-01-02 00:00까지 진단 그림: /x/y.png",
    "오류: gemini: 계정 정지 안내 — 2027-01-08 00:00까지",
])
def test_run_stops_then_resumes_without_asking_again(playlist, monkeypatch, capsys, error):
    asked = []
    monkeypatch.setattr(cards, "ask_gemini", gemini(asked, fail_at=5, error=error))
    assert cards.cmd_run("가짜목록", lanes=1) == 2
    out = capsys.readouterr().out
    assert asked == [f"vid{i}" for i in range(1, 6)]
    assert "멈췄습니다" in out and 'run "가짜목록"' in out
    again = []
    monkeypatch.setattr(cards, "ask_gemini", gemini(again))
    assert cards.cmd_run("가짜목록", lanes=2) == 0
    assert sorted(again) == ["vid5", "vid6", "vid7"]
    assert not list(playlist.glob(".tmp-*"))


def test_run_bad_shape_skips_only_that_video_and_limit(playlist, monkeypatch):
    def fake(source, prompt, out, account, timeout):
        out.write_text("죄송합니다" if source.stem == "vid1" else tree(good()), encoding="utf-8")
        return 0, ""
    monkeypatch.setattr(cards, "ask_gemini", fake)
    assert cards.cmd_run("가짜목록", limit=3, lanes=1) == 0
    assert list(json.loads((playlist / "다시필요.json").read_text(encoding="utf-8"))) == ["vid1"]
    assert sorted(p.name.split(".")[0] for p in playlist.glob("*.정리.json")) == ["vid2", "vid3"]
    assert "AI에게" in (playlist / "지시문.txt").read_text(encoding="utf-8")


def test_run_stops_after_repeated_tool_failures(playlist, monkeypatch):
    asked = []
    monkeypatch.setattr(cards, "ask_gemini", lambda s, p, o, a, t: (asked.append(s), (2, "오류: 알 수 없는 문제"))[1])
    assert cards.cmd_run("가짜목록", lanes=1) == 2 and len(asked) == 3


def test_investment_prompt(playlist, monkeypatch):
    monkeypatch.setattr(cards, "ask_gemini", gemini([]))
    cards.cmd_run("투자", limit=1)
    assert "종목 추천은 넣지 않습니다" in (playlist.parent / "투자" / "지시문.txt").read_text(encoding="utf-8")


def chatgpt(answer, prompts):
    def fake(prompt, out, timeout):
        prompts.append(prompt.read_text(encoding="utf-8"))
        out.write_text(answer, encoding="utf-8")
        return 0, ""
    return fake


def test_read_verdicts_missing_and_duplicate_numbers():
    answer = "생각 방식: 가짜\n\n항목1 | 맞음 | 그대로\n- **항목2** | 틀림 | 반대\n항목3 | 맞음\n항목3 | 틀림\n항목5 | 맞음 / 틀림\n항목9 | 맞음"
    assert cards.read_verdicts(answer, 5) == {1: {"판정": "맞음", "까닭": "그대로"}, 2: {"판정": "틀림", "까닭": "반대"}}


def test_verify_sheet_status(playlist, monkeypatch, capsys):
    card = good([item("흙 겉이 마르면 그때 물을 흠뻑 주시면", content="맞는 내용"),
                 item("대본에는 없는 긴 말입니다", content="지어낸 내용"),
                 item("겨울에는 물을 열흘에 한 번만", when="0:00:00", content="반대 내용"),
                 item("안녕하세요 오늘은 화분에", when="0:00:00", content="빈 근거 내용")])
    monkeypatch.setattr(cards, "ask_gemini", gemini([], card=card))
    cards.cmd_run("가짜목록", limit=1)
    prompts = []
    # 항목: 1 맞는 내용, 2 반대 내용, 3 빈 근거, 4 쓸것(답에서 빠짐)
    monkeypatch.setattr(cards, "ask_chatgpt", chatgpt("항목1 | 맞음 | ok\n항목2 | 틀림 | 반대임\n항목3 | 근거가 모자람 | 인사말", prompts))
    assert cards.cmd_verify("가짜목록") == 0
    assert "지어낸 내용" not in prompts[0] and "(쓸 방법) 겉흙을 만져 본다" in prompts[0]
    capsys.readouterr()
    cards.cmd_sheet("가짜목록")
    sheet = (playlist / "정리본.md").read_text(encoding="utf-8")
    body, dropped = sheet.split("## 뺀 것")
    assert "맞는 내용" in body and "watch?v=vid1&t=120s" in body
    assert "[근거가 모자람: 인사말]" in body and "[확인 못 함:" in body
    assert "지어낸 내용" in dropped and "반대 내용" in dropped and "반대 내용" not in body
    cards.cmd_status("가짜목록")
    assert "대본 있음 7 · 정리됨 1 · 견주기 통과 0 · 챗GPT 확인됨 0 · 남음 7" in capsys.readouterr().out
    # 다시 돌리면 못 받은 항목만 묻는다
    monkeypatch.setattr(cards, "ask_chatgpt", chatgpt("항목1 | 맞음 | ok", prompts))
    cards.cmd_verify("가짜목록")
    assert "반대 내용" not in prompts[1] and "겉흙을 만져 본다" in prompts[1]
    capsys.readouterr()
    cards.cmd_status("가짜목록")
    assert "챗GPT 확인됨 1 · 남음 6" in capsys.readouterr().out
    assert cards.cmd_verify("가짜목록") == 0 and len(prompts) == 2


def test_verify_two_videos_per_question_and_stop_on_limit(playlist, monkeypatch, capsys):
    monkeypatch.setattr(cards, "ask_gemini", gemini([]))
    cards.cmd_run("가짜목록", limit=5, lanes=1)
    calls = []

    def fake(prompt, out, timeout):
        calls.append(prompt.read_text(encoding="utf-8").count("\n내용: "))
        if len(calls) == 2:
            return 1, "You've reached your limit. Try later."
        out.write_text("\n".join(f"항목{i} | 맞음 | ok" for i in range(1, 5)), encoding="utf-8")
        return 0, ""

    monkeypatch.setattr(cards, "ask_chatgpt", fake)
    assert cards.cmd_verify("가짜목록") == 2
    assert calls == [4, 4] and 'verify "가짜목록"' in capsys.readouterr().out
    assert len(list(playlist.glob("*.확인.json"))) == 2


@pytest.mark.parametrize("message, stops", [   # 두 도구가 실제로 내는 글
    ("오류: Chrome 실행 파일을 찾지 못했습니다.", True),
    ("오류: 전용 Chrome(9223)을 시작하지 못했습니다.", True),
    ("chatgpt: 로그인 안 됨", True),
    ("chatgpt: 로그인된 계정이 1번 계정이 아니거나 확인할 수 없어 보내지 않았습니다.", True),
    ("오류: gemini: 정지 기록의 날짜를 읽지 못해 멈춤 상태입니다.", True),
    ("오류: Gemini 파일 추가 단추를 찾지 못했습니다. 진단 그림: C:/x/gemini-login-required.png", False),
    ("오류: 240초 안에 Gemini 응답이 끝나지 않았습니다.", False),
])
def test_stop_kind(message, stops):
    assert bool(cards.stop_kind(message)) is stops
