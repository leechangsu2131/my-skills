"""scenes.py 시험 — 유튜브에 접속하지 않고 가짜 영상을 만들어 쓴다 (T303)."""
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import sys

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

SKILL = Path(__file__).parents[1]
sys.path.insert(0, str(SKILL))
import scenes  # noqa: E402

_spec = importlib.util.spec_from_file_location("youtube_desk_yt_scenes", SKILL / "yt.py")
yt = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = yt
_spec.loader.exec_module(yt)

VID = "abcdefghijk"
W, H, FPS = 640, 360, 5


def person(i: int):
    """배경 앞에서 살색 타원(얼굴)이 조금씩 움직이는 장면. 아래에는 박힌 자막."""
    frame = np.tile(np.linspace(60, 110, W, dtype=np.uint8)[None, :, None], (H, 1, 3))
    dx, dy = int(6 * math.sin(i / 3)), int(3 * math.cos(i / 4))
    cv2.rectangle(frame, (210 + dx, 250 + dy), (430 + dx, H), (80, 50, 40), -1)
    cv2.ellipse(frame, (320 + dx, 170 + dy), (70, 95), 0, 0, 360, (130, 165, 215), -1)
    for x in (295, 345):
        cv2.circle(frame, (x + dx, 150 + dy), 7, (40, 30, 30), -1)
    cv2.ellipse(frame, (320 + dx, 215 + dy), (25, 6 + i % 5), 0, 0, 360, (70, 60, 150), -1)
    cv2.putText(frame, "today we talk about it", (150, 338), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    return frame


def shelf_person(i: int):
    """책장 앞의 사람 — 선과 윤곽이 많아도 그래프가 아니다."""
    frame, books = person(i), np.random.default_rng(1)
    for y in (110, 200):
        for x in range(10, 620, 24):
            width, height = int(books.integers(8, 22)), int(books.integers(40, 70))
            color = tuple(int(v) for v in books.integers(30, 200, 3))
            if not 200 < x < 420:
                cv2.rectangle(frame, (x, y - height), (x + width, y), color, -1)
        for x in (0, 440):
            cv2.line(frame, (x, y + 1), (x + 200, y + 1), (20, 30, 40), 4)
    return frame


def graph(_i: int):
    frame = np.full((H, W, 3), 245, np.uint8)
    cv2.putText(frame, "ROE trend 2018-2026 (%)", (60, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (20, 20, 20), 2)
    for k, y in enumerate(range(80, 281, 40)):
        cv2.line(frame, (70, y), (600, y), (190, 190, 190), 1)
        cv2.putText(frame, str(25 - k * 5), (35, y + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (30, 30, 30), 1)
    cv2.line(frame, (70, 70), (70, 280), (0, 0, 0), 2)
    cv2.line(frame, (70, 280), (600, 280), (0, 0, 0), 2)
    points = [(90 + k * 60, y) for k, y in enumerate((240, 210, 225, 170, 190, 130, 150, 100, 110))]
    cv2.polylines(frame, [np.array(points)], False, (200, 80, 20), 3)
    for k, point in enumerate(points):
        cv2.circle(frame, point, 5, (200, 80, 20), -1)
        cv2.putText(frame, str(2018 + k), (point[0] - 18, 300), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (30, 30, 30), 1)
    return frame


def table(_i: int):
    frame = np.full((H, W, 3), 250, np.uint8)
    cv2.putText(frame, "Valuation table", (60, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (20, 20, 20), 2)
    for y in range(65, 306, 40):
        cv2.line(frame, (50, y), (590, y), (60, 60, 60), 1)
    for x in range(50, 591, 135):
        cv2.line(frame, (x, 65), (x, 305), (60, 60, 60), 1)
    for r in range(6):
        for c in range(4):
            cv2.putText(frame, f"{r * 7 + c * 13 + 10}.{c}x", (75 + c * 135, 92 + r * 40),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (20, 20, 20), 1)
    return frame


def make_video(path: Path, parts: list[tuple[float, object]], seconds: int = 60) -> Path:
    """parts: [(시작 초, 장면 함수 | ('fade', 앞, 뒤))] — 다음 시작까지 이어진다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    assert writer.isOpened()
    starts = [s for s, _ in parts] + [seconds]
    for n, (start, scene) in enumerate(parts):
        count = int((starts[n + 1] - start) * FPS)
        for k in range(count):
            i = int(start * FPS) + k
            if isinstance(scene, tuple):
                share = (k + 1) / (count + 1)
                frame = cv2.addWeighted(scene[1](i), 1 - share, scene[2](i), share, 0)
            else:
                frame = scene(i)
            writer.write(frame)
    writer.release()
    return path


def looks_like(image, scene) -> bool:
    got = cv2.resize(image, (160, 90)).astype(int)
    want = cv2.resize(scene(0), (160, 90)).astype(int)
    return float(np.mean(np.abs(got - want))) < 12


def pick(tmp_path, parts, seconds):
    video = make_video(tmp_path / "v.mp4", parts)
    cap = cv2.VideoCapture(str(video))
    try:
        return scenes.choose_scenes(scenes.sample_window(cap, seconds), seconds)
    finally:
        cap.release()


def test_graph_that_appears_6s_late(tmp_path):
    picks = pick(tmp_path, [(0, person), (26, graph), (45, person)], 20)
    assert picks[0]["graph"] and looks_like(picks[0]["frame"], graph)
    assert 26 <= picks[0]["at"] < 45


def test_graph_that_left_3s_early(tmp_path):
    picks = pick(tmp_path, [(0, person), (10, graph), (17, person)], 20)
    assert picks[0]["graph"] and looks_like(picks[0]["frame"], graph)
    assert 15 <= picks[0]["at"] < 17


def test_person_only_is_no_graph(tmp_path):
    picks = pick(tmp_path, [(0, person)], 20)
    assert not picks[0]["graph"]
    assert abs(picks[0]["at"] - 20) < 0.5


def test_bookshelf_person_is_no_graph_and_graph_beats_it(tmp_path):
    assert not pick(tmp_path, [(0, shelf_person)], 20)[0]["graph"]
    picks = pick(tmp_path, [(0, shelf_person), (26, graph), (45, shelf_person)], 20)
    assert picks[0]["graph"] and looks_like(picks[0]["frame"], graph)


def test_table_and_graph_are_separate_candidates_and_fade_is_skipped(tmp_path):
    picks = pick(tmp_path, [(0, person), (16, ("fade", person, graph)), (24, graph), (32, table)], 18)
    assert len(picks) == 3
    assert sum(looks_like(p["frame"], graph) for p in picks) == 1
    assert sum(looks_like(p["frame"], table) for p in picks) == 1
    assert all(not 16.5 < p["at"] < 23.5 for p in picks)


# ── 글에서 시각 뽑기 ──────────────────────────────────────────

def parsed(text):
    return [(x["seconds"], x["desc"]) for x in scenes.parse_scene_text(text)]


def test_markdown_table():
    text = """| 번호 | 시각 | 화면 | 이유 |
|---|---|---|---|
| 1 | **12:42** ★ | ROE 표 | 핵심 |
| 2 | 1:02:03 | 금리 그래프 | |
| 3 | 13:00~13:10 | PER 비교 | |"""
    assert parsed(text) == [(762, "ROE 표"), (780, "PER 비교"), (3723, "금리 그래프")]
    assert [x["star"] for x in scenes.parse_scene_text(text)] == [True, False, False]


def test_tab_table():
    text = "시각\t내용\n12:42\tROE 표\n★ 19:49\t투자 규모"
    assert parsed(text) == [(762, "ROE 표"), (1189, "투자 규모")]


def test_bullets():
    text = """## 캡처하면 좋은 곳
- **12:42** ★ ROE 표 — 업종 비교
* `1:02:03` : 금리 그래프
3. 19:49~20:10 투자 규모 추이
- 환율 흐름: 27:04
**30:00**
수출 비중 원그래프"""
    assert parsed(text) == [(762, "ROE 표 — 업종 비교"), (1189, "투자 규모 추이"), (1624, "환율 흐름"),
                            (1800, "수출 비중 원그래프"), (3723, "금리 그래프")]


def test_many_times_in_one_sentence():
    assert parsed("19:49(투자 규모), 27:04(설비투자(CAPEX) 추이), 33:10(결론)을 보세요.") == [
        (1189, "투자 규모"), (1624, "설비투자(CAPEX) 추이"), (1990, "결론")]
    assert parsed("투자 규모(19:49), 금리 전망(27:04)") == [(1189, "투자 규모"), (1624, "금리 전망")]
    assert parsed("19:49에는 투자 규모, 27:04에는 금리 전망") == [(1189, "투자 규모"), (1624, "금리 전망")]


def test_clock_times_are_not_video_times():
    text = """오후 6:45 에 물어봤던 내용
2027-01-01 18:49
2027. 1. 1. 오전 9:05
1월 1일 (금) 18:49 작성, 6:45 PM, 화면비 16:9
- 12:42 ROE 표"""
    assert parsed(text) == [(762, "ROE 표")]


def test_labels_video_length_and_tail_words():
    text = """## 캡처 구간 (총 28:16)
- 시각: 12:42~13:10
- 내용: 업체별 설비투자 표
25:30 부근의 PER 밴드 차트"""
    assert parsed(text) == [(762, "업체별 설비투자 표"), (1530, "PER 밴드 차트")]


def test_same_time_keeps_longer_description():
    assert parsed("- 12:42 표\n- 12:42 업종별 ROE 표") == [(762, "업종별 ROE 표")]


# ── 명령 전체 ────────────────────────────────────────────────

@pytest.fixture
def desk(tmp_path, monkeypatch):
    """받아 둔 영상이 있는 폴더. 유튜브를 부르면 시험이 실패한다."""
    folder = tmp_path / f"가짜 영상 {VID}"
    make_video(folder / "video" / f"{VID}.1080.mp4",
               [(0, person), (10, graph), (22, person), (40, table), (50, person)])
    (folder / "info.json").write_text(json.dumps({"title": "가짜 <영상>", "duration": 60}), encoding="utf-8")
    monkeypatch.setattr(yt, "saved_root", lambda: tmp_path)
    monkeypatch.setattr(yt, "maybe_reexec", lambda: None)
    monkeypatch.setattr(yt, "yt_dlp", lambda *a, **k: pytest.fail("영상을 받으면 안 됨"))
    monkeypatch.setattr(yt, "cmd_get", lambda *a: pytest.fail("유튜브를 부르면 안 됨"))
    return folder


def test_command_saves_keeps_and_does_not_revive(desk, tmp_path, capsys):
    ask = tmp_path / "답.txt"
    ask.write_text("- 0:12 ROE: 그래프?\n- 0:42 밸류 표\n- 9:59 없는 곳", encoding="utf-8")
    assert yt.main(["scenes", VID, "--from", str(ask)]) == 0
    said = capsys.readouterr().out
    assert "2곳 중 1곳" in said and "9:59" in said

    out = desk / "장면"
    first, second = out / "01_0-12_ROE 그래프.jpg", out / "02_0-42_밸류 표.jpg"
    assert first.exists() and second.exists()
    page = (out / "고르기.html").read_text(encoding="utf-8")
    assert "data:image/jpeg;base64," in page and "http" not in page.replace("http-equiv", "")
    assert "가짜 &lt;영상&gt;" in page and "--keep" in page
    assert "| 1 |" in (out / "장면.md").read_text(encoding="utf-8")

    state = json.loads((out / "장면.json").read_text(encoding="utf-8"))
    other = state["items"][1]["cands"][1]
    assert yt.main(["scenes", VID, "--keep", "2b"]) == 0
    assert not first.exists() and (out / "뺀것" / first.name).exists()
    assert second.read_bytes() == (out / "후보" / other["file"]).read_bytes()

    assert yt.main(["scenes", VID, "--from", str(ask)]) == 0
    assert not first.exists()
    assert second.read_bytes() == (out / "후보" / other["file"]).read_bytes()
    assert "되살리지 않아요: 1" in capsys.readouterr().out
    assert 'data-no="1"' not in (out / "고르기.html").read_text(encoding="utf-8")


def test_hand_deleted_photo_stays_deleted(desk):
    assert yt.main(["scenes", VID, "0:12"]) == 0
    photo = desk / "장면" / "01_0-12.jpg"
    photo.unlink()
    assert yt.main(["scenes", VID, "0:12"]) == 0
    assert not photo.exists()


def test_bad_keep_changes_nothing(desk, capsys):
    assert yt.main(["scenes", VID, "0:12"]) == 0
    assert yt.main(["scenes", VID, "--keep", "7"]) == 1
    assert yt.main(["scenes", VID, "--keep", ""]) == 1
    assert (desk / "장면" / "01_0-12.jpg").exists()


def test_clipboard_without_times_ends_before_download(desk, monkeypatch, capsys):
    monkeypatch.setattr(yt, "ensure_folder", lambda *a: pytest.fail("받기 전에 끝나야 함"))
    monkeypatch.setattr(scenes, "read_clipboard", lambda: "\n좋은 영상이네요\n오후 6:45")
    assert yt.main(["scenes", VID, "--clip"]) == 1
    assert "시각을 못 찾았어요. 받은 글 첫 줄: 좋은 영상이네요" in capsys.readouterr().out


def test_id_starting_with_dash_still_takes_keep(monkeypatch):
    seen = []
    monkeypatch.setattr(yt, "maybe_reexec", lambda: None)
    monkeypatch.setattr(scenes, "cmd_scenes", lambda _yt, value, *rest: seen.append((value, rest)) or 0)
    assert yt.main(["scenes", "-bcdefghijk", "--keep", "1"]) == 0
    assert yt.get_id(seen[0][0]) == "-bcdefghijk" and seen[0][1][-1] == "1"


def test_failed_download_uses_largest_existing(tmp_path, monkeypatch, capsys):
    folder = tmp_path / f"영상 {VID}"
    make_video(folder / "video" / f"{VID}.720.mp4", [(0, graph)], seconds=3)
    calls = []

    def fail(*args, **kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args, 1, "", "403")

    monkeypatch.setattr(yt, "yt_dlp", fail)
    assert scenes.get_video(yt, VID, folder) == folder / "video" / f"{VID}.720.mp4"
    assert calls and "height<=1080" in " ".join(calls[0])
    assert f"{H}p" in capsys.readouterr().out
