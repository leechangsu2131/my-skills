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
    ("ChatGPT 안정성을 위해 간단한 확인을 진행 중입니다. 12분 후 다시 시도하세요.", True),
    ("오류: Gemini 파일 추가 단추를 찾지 못했습니다. 진단 그림: C:/x/gemini-login-required.png", False),
    ("오류: 240초 안에 Gemini 응답이 끝나지 않았습니다.", False),
])
def test_stop_kind(message, stops):
    assert bool(cards.stop_kind(message)) is stops


def test_wait_hint():
    assert cards.wait_hint("ChatGPT 안정성을 위해 간단한 확인을 진행 중입니다. 12분 후 다시 시도하세요.") == "12분 후 다시 시도"
    assert cards.wait_hint("2시간 30분 후 다시 시도하세요.") == "2시간 30분 후 다시 시도"
    assert cards.wait_hint("간단한 확인 중입니다.") == ""


def test_read_wide_verdicts_shapes_and_guards():
    answer = "\n".join([
        "```",
        '항목1 | 맞음 | 대본 뒤쪽에 있음 | "겨울에는 물을 열흘에 한 번만 주세요"',
        "- **항목2** | 근거가 모자람 | 일부만 나옴 | -",
        "항목3 | 틀림 | 반대 내용",
        "항목4 | 맞음 | 근거에 세로줄 | 앞쪽 | 뒤쪽",
        "항목5 | 맞음 | 겹침1 | 대본의 문장 하나입니다",
        "항목5 | 틀림 | 겹침2 | -",
        "항목9 | 맞음 | 범위 밖 | 대본의 문장 하나입니다",
        "```",
    ])
    got = cards.read_wide_verdicts(answer, 6)
    assert got == {
        1: {"판정": "맞음", "까닭": "대본 뒤쪽에 있음", "근거": "겨울에는 물을 열흘에 한 번만 주세요"},
        2: {"판정": "근거가 모자람", "까닭": "일부만 나옴", "근거": ""},
        3: {"판정": "틀림", "까닭": "반대 내용", "근거": ""},
        4: {"판정": "맞음", "까닭": "근거에 세로줄", "근거": "앞쪽 | 뒤쪽"},
    }


def _seed_legacy_video(playlist, vid, title, script, card, verdicts):
    playlist.mkdir(parents=True, exist_ok=True)
    (playlist / f"{vid}.txt").write_text(script, encoding="utf-8")
    saved = {"id": vid, "제목": title, "대본해시": cards.digest(script), "정리": card}
    cards.write_json(playlist / f"{vid}.정리.json", saved)
    checked = cards.compare(card, cards.Script(script))
    cards.write_json(playlist / f"{vid}.견주기.json", checked)
    if verdicts is not None:
        cards.write_json(playlist / f"{vid}.확인.json", {"정리해시": cards.card_hash(saved), "판정": verdicts})
    return saved


def test_wide_verify_promotes_real_quote_and_rejects_fake_quote(playlist, monkeypatch, capsys):
    script = (
        "## 긴 화분 이야기\n- 채널: 가짜\n\n"
        "[0:00:00] 안녕하세요 화분에 물을 주는 기준을 알려 드립니다\n"
        + "[0:03:00] " + ("다른 이야기입니다. " * 20) + "\n"
        "[0:09:00] 겨울에는 화분 흙 속까지 완전히 마른 뒤 열흘에 한 번만 물을 주세요\n"
    )
    monkeypatch.setattr(cards, "videos", lambda name: (name, [{"id": "vid1", "title": "영상1"}]))
    monkeypatch.setattr(cards, "transcript", lambda v: (v["title"], script))
    card = good([
        item("안녕하세요 화분에 물을 주는 기준을", when="0:00:00", content="겨울엔 열흘마다 물을 준다"),
        item("안녕하세요 화분에 물을 주는 기준을", when="0:00:00", content="여름엔 매일 세 번 물을 준다"),
        item("안녕하세요 화분에 물을 주는 기준을", when="0:00:00", content="이미 맞은 항목"),
    ])
    card["쓸것"] = []
    # 지금 쌓인 파일 모양('두번째' 키 없음)
    _seed_legacy_video(playlist, "vid1", "영상1", script, card, {
        "핵심-1": {"판정": "근거가 모자람", "까닭": "앞뒤만 보니 부족"},
        "핵심-2": {"판정": "틀림", "까닭": "첫 판정 틀림"},
        "핵심-3": {"판정": "맞음", "까닭": "ok"},
    })
    cards.cmd_status("가짜목록")
    assert "챗GPT 확인됨 1 · 남음 0 · 다시 볼 것 2" in capsys.readouterr().out

    prompts = []
    answer = "\n".join([
        "항목1 | 맞음 | 대본 뒤쪽에 있음 | 겨울에는 화분 흙 속까지 완전히 마른 뒤 열흘에 한 번만 물을 주세요",
        "항목2 | 맞음 | 지어낸 근거 | 여름에는 매일 세 번씩 반드시 물을 줘야 합니다",
    ])
    monkeypatch.setattr(cards, "ask_chatgpt", chatgpt(answer, prompts))
    assert cards.cmd_verify("가짜목록", wide=True) == 0
    assert len(prompts) == 1
    assert "이미 맞은 항목" not in prompts[0]
    assert "겨울엔 열흘마다 물을 준다" in prompts[0] and "여름엔 매일 세 번 물을 준다" in prompts[0]

    saved_verdicts = json.loads((playlist / "vid1.확인.json").read_text(encoding="utf-8"))["판정"]
    # 첫 판정은 지우지 않고 그대로 둔다
    assert saved_verdicts["핵심-1"]["판정"] == "근거가 모자람"
    assert saved_verdicts["핵심-1"]["까닭"] == "앞뒤만 보니 부족"
    assert saved_verdicts["핵심-1"]["두번째"]["판정"] == "맞음"
    assert saved_verdicts["핵심-1"]["두번째"]["초"] == 540
    # 대본에 없는 말이면 '맞음' 으로 바꾸지 않는다
    assert saved_verdicts["핵심-2"]["판정"] == "틀림"
    assert saved_verdicts["핵심-2"]["두번째"]["판정"] == "틀림"
    assert saved_verdicts["핵심-2"]["두번째"]["대본확인"] == "없음"
    assert "대본에 없음" in saved_verdicts["핵심-2"]["두번째"]["까닭"]

    # 두 번째로 물은 항목은 다시 묻지 않는다
    assert cards.cmd_verify("가짜목록", wide=True) == 0 and len(prompts) == 1
    capsys.readouterr()
    cards.cmd_status("가짜목록")
    assert "챗GPT 확인됨 1 · 남음 0 · 다시 볼 것 0" in capsys.readouterr().out

    # 정리본은 두 번째 판정과 고친 시각을 쓴다
    cards.cmd_sheet("가짜목록")
    sheet = (playlist / "정리본.md").read_text(encoding="utf-8")
    body, dropped = sheet.split("## 뺀 것")
    assert "겨울엔 열흘마다 물을 준다" in body and "watch?v=vid1&t=540s" in body
    assert "시각은 두 번째 확인에서 고침" in body
    assert "근거가 모자람" not in body
    assert "여름엔 매일 세 번 물을 준다" in dropped


def test_wide_verify_long_script_second_chunk_and_boundary_quote(playlist, monkeypatch):
    filler_a = "가나다라마바사아자차카타파하 " * 8
    filler_b = "하파타카차자아사바마라다나가 " * 8
    boundary_quote = "경계에걸친중요한근거문장입니다"
    second_only = "둘째조각에만있는결정적근거문장"
    script = (
        "## 긴 대본\n- 채널: 가짜\n\n"
        f"[0:00:00] 도입말입니다 화분 이야기 {filler_a}\n"
        f"[0:04:00] 앞줄 끝 {boundary_quote} 뒷줄 시작 {filler_b}\n"
        f"[0:08:00] 마지막 대목 {second_only} 끝.\n"
    )
    monkeypatch.setattr(cards, "videos", lambda name: (name, [{"id": "vid1", "title": "긴영상"}]))
    monkeypatch.setattr(cards, "transcript", lambda v: (v["title"], script))
    card = good([
        item("도입말입니다 화분 이야기", when="0:00:00", content="경계 내용"),
        item("도입말입니다 화분 이야기", when="0:00:00", content="둘째 조각 내용"),
        item("도입말입니다 화분 이야기", when="0:00:00", content="어디에도 없는 내용"),
    ])
    card["쓸것"] = []
    _seed_legacy_video(playlist, "vid1", "긴영상", script, card, {
        "핵심-1": {"판정": "근거가 모자람", "까닭": "창 밖"},
        "핵심-2": {"판정": "근거가 모자람", "까닭": "창 밖"},
        "핵심-3": {"판정": "틀림", "까닭": "첫 판정 틀림"},
    })
    # 경계 quote 가 chunk 1 의 끝을 걸치도록 크기 설정
    body = cards.Script(script).text
    boundary_start = body.index(boundary_quote)
    chunk_size = boundary_start + 5
    overlap = 60
    chunks = cards.split_chunks(body, size=chunk_size, overlap=overlap)
    assert len(chunks) >= 2
    assert boundary_quote not in chunks[0] and boundary_quote in chunks[1]
    assert second_only not in chunks[0] and second_only in chunks[-1]

    prompts = []

    def fake(prompt, out, timeout):
        text = prompt.read_text(encoding="utf-8")
        prompts.append(text)
        lines = []
        # 현재 물음에 들어 있는 항목들만 번호대로 답한다
        count = text.count("\n내용: ")
        for n in range(1, count + 1):
            marker = f"\n항목{n}\n내용: "
            content = text.split(marker, 1)[1].split("\n", 1)[0]
            if content == "경계 내용" and boundary_quote in text:
                lines.append(f"항목{n} | 맞음 | 경계에서 찾음 | {boundary_quote}")
            elif content == "둘째 조각 내용" and second_only in text:
                lines.append(f"항목{n} | 맞음 | 둘째 조각에서 찾음 | {second_only}")
            else:
                lines.append(f"항목{n} | 근거가 모자람 | 이 조각에 없음 | -")
        out.write_text("\n".join(lines), encoding="utf-8")
        return 0, ""

    monkeypatch.setattr(cards, "ask_chatgpt", fake)
    assert cards.cmd_verify("가짜목록", wide=True, chunk_chars=chunk_size, overlap=overlap) == 0
    assert len(prompts) == len(chunks)
    assert "대본 조각 1/" in prompts[0] and "대본 조각 2/" in prompts[1]

    verdicts = json.loads((playlist / "vid1.확인.json").read_text(encoding="utf-8"))["판정"]
    assert verdicts["핵심-1"]["두번째"]["판정"] == "맞음" and verdicts["핵심-1"]["두번째"]["초"] == 240
    assert verdicts["핵심-2"]["두번째"]["판정"] == "맞음" and verdicts["핵심-2"]["두번째"]["초"] == 480
    assert verdicts["핵심-3"]["판정"] == "틀림"
    assert verdicts["핵심-3"]["두번째"]["판정"] == "근거가 모자람"


def test_wide_verify_missing_or_duplicate_number_keeps_first_verdict(playlist, monkeypatch):
    monkeypatch.setattr(cards, "videos", lambda name: (name, [{"id": "vid1", "title": "영상1"}]))
    monkeypatch.setattr(cards, "transcript", lambda v: (v["title"], SCRIPT))
    card = good([
        item("흙 겉이 마르면 그때 물을 흠뻑 주시면", content="첫 항목"),
        item("겨울에는 물을 열흘에 한 번만", when="0:05:00", content="둘째 항목"),
    ])
    card["쓸것"] = []
    _seed_legacy_video(playlist, "vid1", "영상1", SCRIPT, card, {
        "핵심-1": {"판정": "근거가 모자람", "까닭": "기존1"},
        "핵심-2": {"판정": "틀림", "까닭": "기존2"},
    })
    prompts = []
    # 항목1 빠짐, 항목2 겹침 → 둘 다 첫 판정 유지
    monkeypatch.setattr(cards, "ask_chatgpt", chatgpt("항목2 | 맞음 | 하나 | 겨울에는 물을 열흘에 한 번만 주세요\n항목2 | 틀림 | 둘 | -", prompts))
    assert cards.cmd_verify("가짜목록", wide=True) == 0
    verdicts = json.loads((playlist / "vid1.확인.json").read_text(encoding="utf-8"))["판정"]
    assert "두번째" not in verdicts["핵심-1"] and verdicts["핵심-1"]["판정"] == "근거가 모자람"
    assert "두번째" not in verdicts["핵심-2"] and verdicts["핵심-2"]["판정"] == "틀림"


@pytest.mark.parametrize("wide", [False, True])
def test_verify_stops_immediately_on_chatgpt_check_notice(playlist, monkeypatch, capsys, wide):
    listed = [{"id": f"vid{i}", "title": f"영상{i}"} for i in range(1, 5)]
    monkeypatch.setattr(cards, "videos", lambda name: (name, listed))
    monkeypatch.setattr(cards, "transcript", lambda v: (v["title"], SCRIPT))
    for v in listed:
        verdicts = {"핵심-1": {"판정": "근거가 모자람", "까닭": "부족"}} if wide else None
        _seed_legacy_video(playlist, v["id"], v["title"], SCRIPT, good(), verdicts)
    calls = []
    notice = "생각 방식: Think\n\nChatGPT 안정성을 위해 간단한 확인을 진행 중입니다. 12분 후 다시 시도하세요."

    def fake(prompt, out, timeout):
        calls.append(1)
        out.write_text(notice, encoding="utf-8")
        return 0, ""

    monkeypatch.setattr(cards, "ask_chatgpt", fake)
    assert cards.cmd_verify("가짜목록", wide=wide) == 2
    assert len(calls) == 1
    out = capsys.readouterr().out
    assert "멈췄습니다" in out and "12분 후 다시 시도" in out
    if wide:
        assert "--wide" in out
    else:
        assert not (playlist / "vid1.확인.json").exists()


@pytest.mark.parametrize("wide", [False, True])
def test_verify_stops_after_three_zero_verdicts_and_resumes(playlist, monkeypatch, wide):
    listed = [{"id": f"vid{i}", "title": f"영상{i}"} for i in range(1, 6)]
    monkeypatch.setattr(cards, "videos", lambda name: (name, listed))
    monkeypatch.setattr(cards, "transcript", lambda v: (v["title"], SCRIPT))
    for v in listed:
        card = good()
        card["쓸것"] = []
        verdicts = {"핵심-1": {"판정": "근거가 모자람", "까닭": "부족"}} if wide else None
        _seed_legacy_video(playlist, v["id"], v["title"], SCRIPT, card, verdicts)
    calls = []

    def bad(prompt, out, timeout):
        calls.append(1)
        out.write_text("죄송하지만 답 형식을 지키지 못했습니다.", encoding="utf-8")
        return 0, ""

    monkeypatch.setattr(cards, "ask_chatgpt", bad)
    assert cards.cmd_verify("가짜목록", per=1, wide=wide) == 2
    assert len(calls) == 3

    good_calls = []

    def ok(prompt, out, timeout):
        good_calls.append(1)
        if wide:
            out.write_text("항목1 | 맞음 | 찾음 | 흙 겉이 마르면 그때 물을 흠뻑 주시면 됩니다", encoding="utf-8")
        else:
            out.write_text("항목1 | 맞음 | ok", encoding="utf-8")
        return 0, ""

    monkeypatch.setattr(cards, "ask_chatgpt", ok)
    assert cards.cmd_verify("가짜목록", per=1, wide=wide) == 0
    assert len(good_calls) == 5
    # 모두 끝났으니 다시 돌리면 안 물음
    assert cards.cmd_verify("가짜목록", per=1, wide=wide) == 0
    assert len(good_calls) == 5


def test_run_again_limit_only_retries_limit_and_preserves_reason(playlist, monkeypatch):
    playlist.mkdir(parents=True, exist_ok=True)
    listed = [{"id": f"vid{i}", "title": f"영상{i}"} for i in range(1, 6)]
    monkeypatch.setattr(cards, "videos", lambda name: (name, listed))
    monkeypatch.setattr(cards, "transcript", lambda v: (v["title"], SCRIPT))
    cards.write_json(playlist / "다시필요.json", {
        "vid1": "Gemini 사용량 한도에 걸렸습니다.",
        "vid2": "gemini: 사람 확인 안내 — 2027-01-02 00:00까지",
        "vid3": "답 모양이 틀림 — JSON 이 없음",
        "vid4": "gemini: 같은 질문을 오늘 이미 보낸 뒤 답을 못 받았습니다. 까닭을 먼저 확인하고 --again 을 붙입니다.",
    })
    calls = []

    def fake(source, prompt, out, account, timeout, again=False):
        calls.append((source.stem, again))
        out.write_text(tree(good()), encoding="utf-8")
        return 0, ""

    monkeypatch.setattr(cards, "ask_gemini", fake)
    assert cards.cmd_run("가짜목록", lanes=1, again_limit=True) == 0
    assert calls == [("vid1", True), ("vid5", False)]
    remaining = json.loads((playlist / "다시필요.json").read_text(encoding="utf-8"))
    assert set(remaining) == {"vid2", "vid3", "vid4"}

    # '같은 질문' 오류로 기존 까닭을 덮어쓰지 않는다
    def repeat_err(source, prompt, out, account, timeout):
        return 2, "gemini: 같은 질문을 오늘 이미 보낸 뒤 답을 못 받았습니다. 까닭을 먼저 확인하고 --again 을 붙입니다."

    cards.write_json(playlist / "다시필요.json", {"vid2": "Gemini 사용량 한도에 걸렸습니다."})
    monkeypatch.setattr(cards, "ask_gemini", repeat_err)
    assert cards.cmd_run("가짜목록", lanes=1) == 0
    after = json.loads((playlist / "다시필요.json").read_text(encoding="utf-8"))
    assert after["vid2"] == "Gemini 사용량 한도에 걸렸습니다."


def test_ask_gemini_passes_again_flag(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(cards, "_call", lambda script, args, timeout: (seen.append((script, args)), (0, ""))[1])
    cards.ask_gemini(tmp_path / "a.txt", tmp_path / "p.txt", tmp_path / "o.md", "acc", 60, again=False)
    cards.ask_gemini(tmp_path / "a.txt", tmp_path / "p.txt", tmp_path / "o.md", "acc", 60, again=True)
    assert "--again" not in seen[0][1]
    assert "--again" in seen[1][1]


def test_main_flags_wire_through(monkeypatch):
    called = []
    monkeypatch.setattr(cards, "cmd_run", lambda *a, **kw: called.append(("run", kw)) or 0)
    monkeypatch.setattr(cards, "cmd_verify", lambda *a, **kw: called.append(("verify", kw)) or 0)
    assert cards.main(["run", "투자", "--again-limit"]) == 0
    assert cards.main(["verify", "투자", "--wide", "--limit", "3"]) == 0
    assert called == [("run", {"again_limit": True}), ("verify", {"wide": True})]
