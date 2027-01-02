"""scenes.py 시험 — 유튜브에 접속하지 않고 가짜 영상을 만들어 쓴다 (T303)."""
import importlib.util
import json
import math
from pathlib import Path
import shutil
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


def make_video(path: Path, parts: list[tuple[float, object]], seconds: int = 60, size=(W, H)) -> Path:
    """parts: [(시작 초, 장면 함수 | ('fade', 앞, 뒤))] — 다음 시작까지 이어진다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, size)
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


# ── 진짜 영상·검토에서 나온 화면 (1280×720) ────────────────────

def _face(frame):
    cv2.rectangle(frame, (440, 520), (840, 720), (80, 50, 40), -1)
    cv2.ellipse(frame, (640, 340), (130, 180), 0, 0, 360, (130, 165, 215), -1)
    for x in (590, 690):
        cv2.circle(frame, (x, 300), 14, (40, 30, 30), -1)
    cv2.ellipse(frame, (640, 430), (45, 14), 0, 0, 360, (70, 60, 150), -1)


def _write(frame, text, at, scale, color, thick):
    cv2.putText(frame, text, at, cv2.FONT_HERSHEY_SIMPLEX, scale, color, thick)


def news_person(_i: int, band=True, frames=True):
    """단색 배경의 사람 + 속보 띠 + 액자 테두리 + 가로줄."""
    frame = np.full((720, 1280, 3), (120, 90, 60), np.uint8)
    _face(frame)
    if frames:
        for x in (60, 1000):
            cv2.rectangle(frame, (x, 120), (x + 220, 420), (230, 230, 230), 3)
        cv2.line(frame, (0, 500), (1280, 500), (230, 230, 230), 3)
    if band:
        cv2.rectangle(frame, (0, 540), (1280, 600), (255, 255, 255), -1)
        _write(frame, "BREAKING: CENTRAL BANK HOLDS RATE AT 3.5 PERCENT", (40, 585), 1.2, (10, 10, 10), 3)
    return frame


def curtain_person(_i: int, fold=18):
    """회색 커튼 앞 사람 + 화면 아래 큰 두 줄 자막(세로 73~92%, 폭 85%)."""
    gray = (110 + fold * np.sin(np.linspace(0, 40 * np.pi, 1280) / 1.5)).astype(np.uint8)
    frame = np.repeat(np.repeat(gray[None, :, None], 720, 0), 3, 2).copy()
    _face(frame)
    for y, text in ((585, "SO THE IMPORTANT THING IS THAT"), (655, "WE SHOULD LOOK AT CASH FLOW")):
        (width, height), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 1, 2)
        scale = min(0.85 * 1280 / width, 60 / height)
        _write(frame, text, (96, y), scale, (0, 0, 0), 12)
        _write(frame, text, (96, y), scale, (255, 255, 255), 4)
    return frame


def title_person(_i: int):
    frame = np.full((720, 1280, 3), (120, 90, 60), np.uint8)
    _face(frame)
    _write(frame, "WHY CASH FLOW MATTERS", (150, 90), 2, (255, 255, 255), 5)
    _write(frame, "MORE THAN PROFIT", (150, 160), 2, (255, 255, 255), 5)
    return frame


def dark_chart(_i: int):
    frame = np.full((720, 1280, 3), (30, 22, 18), np.uint8)
    _write(frame, "KOSPI PER 2015-2026", (100, 80), 1.3, (220, 220, 220), 2)
    for k, y in enumerate(range(150, 600, 90)):
        cv2.line(frame, (120, y), (1200, y), (70, 62, 58), 1)
        _write(frame, str(20 - k * 3), (60, y + 8), 0.8, (170, 170, 170), 2)
    points = [(150 + k * 95, y) for k, y in enumerate((500, 430, 470, 350, 390, 300, 330, 220, 260, 190, 230, 170))]
    cv2.polylines(frame, [np.array(points)], False, (0, 220, 255), 4)
    for k, (x, _y) in enumerate(points):
        _write(frame, str(2015 + k), (x - 30, 640), 0.6, (170, 170, 170), 1)
    return frame


def text_slide(_i: int):
    frame = np.full((720, 1280, 3), 245, np.uint8)
    for y, text in ((110, "Three reasons to watch cash flow"), (250, "1. Earnings can be adjusted"),
                    (370, "2. Debt cost is rising"), (490, "3. Capex comes before profit")):
        _write(frame, text, (100, y), 1.6, (20, 20, 20), 3)
    return frame


def dense_table(_i: int):
    return cv2.resize(table(0), (1280, 720))


def wide(scene):
    return lambda i: cv2.resize(scene(i), (1280, 720))


NOT_GRAPHS = [news_person, lambda i: news_person(i, frames=False), lambda i: news_person(i, band=False),
              curtain_person, lambda i: curtain_person(i, fold=5), title_person]


@pytest.mark.parametrize("scene", NOT_GRAPHS, ids=["news", "band", "frames", "curtain", "flat_curtain", "title"])
def test_person_with_band_or_captions_is_no_graph(scene):
    assert scenes.frame_score(scene(0)) < scenes.GRAPH_MIN


@pytest.mark.parametrize("person_scene", [news_person, curtain_person])
def test_dark_chart_beats_person_with_overlay(tmp_path, person_scene):
    video = make_video(tmp_path / "v.mp4", [(0, person_scene), (20, dark_chart), (35, person_scene)],
                       size=(1280, 720))
    cap = cv2.VideoCapture(str(video))
    try:
        picks = scenes.choose_scenes(scenes.sample_window(cap, 20), 20)
    finally:
        cap.release()
    assert picks[0]["graph"] and looks_like(picks[0]["frame"], dark_chart)


@pytest.mark.parametrize("between", [wide(person), None], ids=["person_between", "straight_cut"])
def test_slide_shown_after_the_words_beats_the_previous_one(tmp_path, between):
    # 11:13 을 물었는데 11:10 의 앞 슬라이드(촘촘한 표)가 이기던 일
    middle = [(13, between), (27, text_slide)] if between else [(15, text_slide)]
    video = make_video(tmp_path / "v.mp4", [(0, dense_table), *middle], size=(1280, 720))
    cap = cv2.VideoCapture(str(video))
    try:
        picks = scenes.choose_scenes(scenes.sample_window(cap, 13), 13)
    finally:
        cap.release()
    assert looks_like(picks[0]["frame"], text_slide)
    assert any(looks_like(p["frame"], dense_table) for p in picks[1:])


def test_previous_slide_wins_when_only_a_person_follows(tmp_path):
    picks = pick(tmp_path, [(0, table), (15, person)], 13)
    assert picks[0]["graph"] and looks_like(picks[0]["frame"], table)


# ── 진행자와 차트가 한 화면 (검토 claude-web-179) ─────────────

def presenter_chart(_i: int):
    """화면 A: 왼쪽 860×484 막대 차트(눈금·숫자) + 오른쪽 진행자."""
    frame = np.full((720, 1280, 3), (120, 90, 60), np.uint8)
    cv2.rectangle(frame, (20, 40), (880, 524), (245, 245, 245), -1)
    _write(frame, "Operating profit by year (bn)", (60, 90), 1.1, (20, 20, 20), 2)
    for k, y in enumerate(range(140, 461, 64)):
        cv2.line(frame, (110, y), (850, y), (180, 180, 180), 1)
        _write(frame, str(50 - k * 10), (50, y + 7), 0.7, (30, 30, 30), 2)
    cv2.line(frame, (110, 130), (110, 460), (0, 0, 0), 2)
    for k, top in enumerate((390, 340, 360, 280, 300, 220, 200, 160)):
        x = 135 + k * 90
        cv2.rectangle(frame, (x, top), (x + 50, 460), (190, 100, 30), -1)
        _write(frame, str(2019 + k), (x - 5, 495), 0.6, (30, 30, 30), 1)
        _write(frame, str((460 - top) // 7), (x + 8, top - 8), 0.6, (30, 30, 30), 1)
    cv2.rectangle(frame, (960, 520), (1220, 720), (80, 50, 40), -1)
    cv2.ellipse(frame, (1090, 360), (95, 135), 0, 0, 360, (130, 165, 215), -1)
    for x in (1055, 1125):
        cv2.circle(frame, (x, 330), 10, (40, 30, 30), -1)
    return frame


def area_chart(fill):
    """선 아래를 칠한 영역 차트. fill 은 BGR."""
    def scene(_i: int):
        frame = np.full((720, 1280, 3), 248, np.uint8)
        _write(frame, "Cumulative net inflow (bn)", (100, 70), 1.2, (20, 20, 20), 2)
        for k, y in enumerate(range(140, 501, 90)):
            cv2.line(frame, (130, y), (1180, y), (190, 190, 190), 1)
            _write(frame, str(40 - k * 10), (60, y + 8), 0.8, (30, 30, 30), 2)
        line = [(130, 420), (280, 360), (430, 390), (580, 280), (730, 310), (880, 210), (1030, 240), (1180, 170)]
        cv2.fillPoly(frame, [np.array(line + [(1180, 500), (130, 500)])], fill)
        cv2.line(frame, (130, 500), (1180, 500), (0, 0, 0), 2)
        for k, (x, _y) in enumerate(line):
            _write(frame, str(2019 + k), (x - 30, 540), 0.6, (30, 30, 30), 1)
        return frame
    return scene


blue_area = area_chart((200, 140, 60))
orange_area = area_chart((100, 160, 230))
beige_area = area_chart((140, 180, 220))


def pick_wide(tmp_path, parts, seconds):
    video = make_video(tmp_path / "v.mp4", parts, size=(1280, 720))
    cap = cv2.VideoCapture(str(video))
    try:
        return scenes.choose_scenes(scenes.sample_window(cap, seconds), seconds)
    finally:
        cap.release()


@pytest.mark.parametrize("before", [blue_area, dense_table], ids=["area", "dense_table"])
def test_chart_with_presenter_beats_the_slide_already_gone(tmp_path, before):
    picks = pick_wide(tmp_path, [(0, before), (18, presenter_chart), (45, wide(person))], 20)
    assert looks_like(picks[0]["frame"], presenter_chart)
    assert picks[0]["check"]  # 얼굴이 있는 화면은 표시는 남긴다


def test_chart_with_presenter_beats_a_later_table(tmp_path):
    picks = pick_wide(tmp_path, [(0, wide(person)), (12, presenter_chart), (38, dense_table)], 20)
    assert looks_like(picks[0]["frame"], presenter_chart)
    assert any(looks_like(p["frame"], dense_table) for p in picks[1:])


@pytest.mark.parametrize("chart", [orange_area, beige_area], ids=["orange", "beige"])
def test_warm_area_chart_wins_even_if_read_as_skin(tmp_path, chart):
    # 살색으로 읽혀도 점수가 충분하면 말할 때 떠 있는 차트가 1등
    assert scenes.face_share(scenes._score_area(chart(0))) > 0.2
    picks = pick_wide(tmp_path, [(0, blue_area), (18, chart), (45, wide(person))], 20)
    assert looks_like(picks[0]["frame"], chart)


# 점수가 경계값을 넘나드는 그림은 putText 를 쓰지 않는다 — OpenCV 4.13 과 5.0 은 글자 모양이 달라
# 같은 코드로 그려도 점수가 두 배 넘게 벌어진다(점수 계산은 같은 그림이면 두 버전이 같다).
def _glyphs(frame, x, y, count, color):
    """글자 대신 작은 네모. 어느 버전에서나 같은 화소."""
    for k in range(count):
        cv2.rectangle(frame, (x + k * 34, y), (x + k * 34 + 16, y + 24), color, 3)


def _small_presenter(frame):
    cv2.ellipse(frame, (1150, 330), (70, 95), 0, 0, 360, (130, 165, 215), -1)
    return frame


def sparse_presenter_chart(_i: int):
    """점수는 충분하지만 촘촘한 표의 절반이 안 되는 진행자+차트."""
    frame = np.full((720, 1280, 3), 248, np.uint8)
    line = [(130, 420), (280, 360), (430, 390), (580, 280), (730, 310), (880, 210), (1000, 240)]
    cv2.fillPoly(frame, [np.array(line + [(1000, 480), (130, 480)])], (200, 140, 60))
    cv2.line(frame, (130, 482), (1000, 482), (0, 0, 0), 3)
    _glyphs(frame, 130, 70, 10, (20, 20, 20))
    _glyphs(frame, 40, 230, 3, (20, 20, 20))
    _glyphs(frame, 130, 140, 9, (20, 20, 20))
    return _small_presenter(frame)


def dim_presenter_chart(_i: int):
    """글자가 적고 흐린 차트(0.30 아래) + 진행자."""
    frame = np.full((720, 1280, 3), (30, 22, 18), np.uint8)
    cv2.line(frame, (120, 482), (1000, 482), (170, 170, 170), 3)
    for y in (60, 140, 220):
        _glyphs(frame, 140, y, 4, (220, 220, 220))
    points = [(150, 440), (300, 360), (450, 380), (600, 300), (750, 320), (950, 180)]
    cv2.polylines(frame, [np.array(points)], False, (0, 220, 255), 4)
    return _small_presenter(frame)


def test_sparse_presenter_chart_is_not_pushed_behind_a_later_dense_table(tmp_path):
    score = scenes.frame_score(sparse_presenter_chart(0))
    assert scenes.SURE_MIN <= score < scenes.frame_score(dense_table(0)) / 2
    assert scenes.face_share(scenes._score_area(sparse_presenter_chart(0))) > 0
    picks = pick_wide(tmp_path, [(0, wide(person)), (12, sparse_presenter_chart), (38, dense_table)], 20)
    assert looks_like(picks[0]["frame"], sparse_presenter_chart) and picks[0]["check"]


def test_winner_is_marked_when_a_face_screen_was_put_back(tmp_path):
    # 점수가 모자란 얼굴 화면은 계속 뒤로 미루되, 그래서 올라온 1등에 표시한다
    assert scenes.GRAPH_MIN <= scenes.frame_score(dim_presenter_chart(0)) < scenes.SURE_MIN
    assert scenes.face_share(scenes._score_area(dim_presenter_chart(0))) > 0
    picks = pick_wide(tmp_path, [(0, dense_table), (18, dim_presenter_chart), (45, wide(person))], 20)
    assert looks_like(picks[0]["frame"], dense_table) and picks[0]["check"]


def test_winner_is_not_marked_when_nothing_was_put_back(tmp_path):
    picks = pick_wide(tmp_path, [(0, wide(person)), (18, dense_table), (45, wide(person))], 20)
    assert looks_like(picks[0]["frame"], dense_table) and not picks[0]["check"]


# ── 후보 사진을 지운 뒤 ───────────────────────────────────────

def test_missing_candidates_do_not_crash(desk, capsys):
    out = desk / "장면"
    assert yt.main(["scenes", VID, "0:12", "0:42"]) == 0
    before = (out / "장면.json").read_text(encoding="utf-8")
    for path in (out / "후보").iterdir():
        path.unlink()
    (out / "후보").rmdir()

    assert yt.main(["scenes", VID, "--keep", "1,2b"]) == 1  # b 는 되살릴 수 없다
    assert "후보 사진이 없어" in capsys.readouterr().out
    assert (out / "장면.json").read_text(encoding="utf-8") == before

    assert yt.main(["scenes", VID, "--keep", "2"]) == 0  # 고른 사진은 남아 있다
    assert (out / "02_0-42.jpg").exists() and (out / "뺀것" / "01_0-12.jpg").exists()
    assert yt.main(["scenes", VID, "--keep", "1,2"]) == 0  # 뺀 것은 뺀것/ 에서 되돌린다
    assert (out / "01_0-12.jpg").exists()

    assert yt.main(["scenes", VID, "0:52"]) == 0
    assert 'data-no="1"' in (out / "고르기.html").read_text(encoding="utf-8")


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
작성 시각 18:49
오늘 18:49 에 물어봄, 작성 시간: 20:05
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


# ── 슬라이드와 발표자가 번갈아 (T309) ─────────────────────────
# 글자 대신 도형만 쓴다 — OpenCV 4 와 5 는 글자 모양이 달라 점수가 갈린다.

def _checks(frame, x0, y0, x1, y1, dx, dy):
    """무늬 옷. 몸과 함께 움직인다."""
    cv2.rectangle(frame, (x0 + dx, y0 + dy), (x1 + dx, y1), (110, 70, 60), -1)
    for x in range(x0, x1, 28):
        cv2.line(frame, (x + dx, y0 + dy), (x + dx, y1), (225, 225, 225), 3)
    for y in range(y0, y1, 28):
        cv2.line(frame, (x0 + dx, y + dy), (x1 + dx, y + dy), (40, 30, 30), 3)


def check_person(i: int):
    """(가) 밝은 벽 앞의 발표자만 크게 — 무늬 셔츠와 노트북. 점수가 0.3 을 넘는다."""
    frame = np.full((720, 1280, 3), (215, 220, 225), np.uint8)
    dx, dy = int(14 * math.sin(i / 3)), int(8 * math.cos(i / 4))
    _checks(frame, 400, 340, 880, 720, dx, dy)
    cv2.ellipse(frame, (640 + dx, 240 + dy), (75, 100), 0, 0, 360, (130, 165, 215), -1)
    for x in (610, 670):
        cv2.circle(frame, (x + dx, 220 + dy), 9, (40, 30, 30), -1)
    cv2.rectangle(frame, (150, 420), (370, 500), (60, 60, 60), 3)  # 노트북(안 움직임)
    for row in range(2):
        _glyphs(frame, 165, 432 + row * 34, 5, (40, 40, 40))
    return frame


def dark_host(i: int):
    """어두운 책상 앞의 양복 진행자 — 얼굴을 못 찾는데 점수는 높다."""
    frame = np.full((720, 1280, 3), (35, 28, 24), np.uint8)
    dx, dy = int(16 * math.sin(i / 3)), int(9 * math.cos(i / 4))
    for row in range(4):  # 옷 무늬가 작은 조각과 긴 선으로 읽힌다
        _glyphs(frame, 380 + dx, 280 + row * 56 + dy, 15, (235, 235, 235))
        cv2.line(frame, (370 + dx, 316 + row * 56 + dy), (900 + dx, 316 + row * 56 + dy), (200, 200, 200), 3)
    cv2.ellipse(frame, (640 + dx, 180 + dy), (70, 85), 0, 0, 360, (150, 150, 150), -1)
    for x in (610, 670):
        cv2.circle(frame, (x + dx, 165 + dy), 10, (20, 20, 20), -1)
    cv2.line(frame, (0, 520), (1280, 520), (190, 190, 190), 4)  # 책상
    return frame


def slide(kind: int):
    """(나) 남색 바탕, 왼쪽 큰 슬라이드 + 오른쪽 작은 발표자. kind 마다 내용이 다르다."""
    def scene(i: int):
        frame = np.full((720, 1280, 3), (70, 35, 20), np.uint8)
        cv2.rectangle(frame, (30, 60), (930, 500), (250, 250, 250), -1)
        _glyphs(frame, 70, 90, 12 + kind * 3, (20, 20, 20))
        if kind == 0:  # 글 슬라이드
            for row in range(4):
                _glyphs(frame, 90, 170 + row * 70, 18, (30, 30, 30))
        elif kind == 1:  # 막대 차트
            cv2.line(frame, (100, 440), (880, 440), (0, 0, 0), 3)
            for k, top in enumerate((380, 300, 330, 220, 250, 170)):
                cv2.rectangle(frame, (140 + k * 125, top), (210 + k * 125, 440), (190, 100, 30), -1)
                _glyphs(frame, 145 + k * 125, 455, 2, (30, 30, 30))
        else:  # 표
            for y in range(160, 461, 60):
                cv2.line(frame, (70, y), (890, y), (60, 60, 60), 2)
            for x in range(70, 891, 205):
                cv2.line(frame, (x, 160), (x, 460), (60, 60, 60), 2)
            for row in range(5):
                for column in range(4):
                    _glyphs(frame, 100 + column * 205, 178 + row * 60, 3, (20, 20, 20))
        dx, dy = int(8 * math.sin(i / 3)), int(5 * math.cos(i / 4))
        _checks(frame, 1020, 420, 1220, 720, dx, dy)
        cv2.ellipse(frame, (1120 + dx, 340 + dy), (48, 64), 0, 0, 360, (130, 165, 215), -1)
        return frame
    return scene


@pytest.mark.parametrize("person_scene", [check_person, dark_host], ids=["checked_shirt", "dark_host"])
def test_slide_beats_a_moving_person_who_scores_high(tmp_path, person_scene):
    assert scenes.frame_score(person_scene(0)) >= scenes.SURE_MIN  # 점수로는 안 갈린다
    picks = pick_wide(tmp_path, [(0, person_scene), (32, slide(0)), (40, person_scene)], 20)
    assert picks[0]["graph"] and looks_like(picks[0]["frame"], slide(0))


@pytest.mark.parametrize("person_scene", [check_person, dark_host], ids=["checked_shirt", "dark_host"])
def test_moving_person_only_is_no_slide(tmp_path, person_scene):
    assert not pick_wide(tmp_path, [(0, person_scene)], 20)[0]["graph"]


def slides_in(tmp_path, parts, seconds, start=0, end=None):
    video = make_video(tmp_path / "v.mp4", parts, seconds=seconds, size=(1280, 720))
    cap = cv2.VideoCapture(str(video))
    try:
        return scenes.find_slides(scenes.read_frames(cap, start, end))
    finally:
        cap.release()


def which(image):
    return [k for k in range(3) if looks_like(image, slide(k))]


def test_frozen_person_is_not_a_slide(tmp_path):
    frozen = lambda _i: check_person(0)  # noqa: E731 — 3초 동안 가만히
    slides, _ = slides_in(tmp_path, [(0, check_person), (20, frozen), (23, check_person), (30, slide(0))], 45)
    assert [which(x["frame"]) for x in slides] == [[0]]


def test_lines_appearing_one_by_one_are_one_slide(tmp_path):
    def upto(rows):
        def scene(_i):
            frame = np.full((720, 1280, 3), 245, np.uint8)
            for row in range(rows):
                _glyphs(frame, 90, 100 + row * 110, 20, (20, 20, 20))
            return frame
        return scene

    slides, _ = slides_in(tmp_path, [(0, upto(2)), (6, upto(3)), (12, upto(4))], 20)
    assert len(slides) == 1 and looks_like(slides[0]["frame"], upto(4))


# ── 건너뛰라는 줄 · 구간 · --all ──────────────────────────────

def test_words_about_skipping_are_not_skip_lines():
    assert parsed("- 12:42 이 단계를 건너뛰면 생기는 문제 표\n- 13:00 사진을 찍지 않는 이유 그래프") == [
        (762, "이 단계를 건너뛰면 생기는 문제 표"), (780, "사진을 찍지 않는 이유 그래프")]
    assert parsed("05:00 표. 00:00~01:39 구간은 넘어가셔도 됩니다.") == [(300, "표")]


def test_skip_lines_are_dropped_but_ad_charts_stay():
    text = """00:00~01:39는 예고편과 광고라 건너뛰셔도 됩니다.

| 시각 | 화면 |
|---|---|
| 00:00~01:00 | 광고 |
| 03:10~04:10 | 광고 매출 추이 |
- 05:00 금리 표. 06:00~07:00은 캡처할 필요는 없습니다."""
    items = scenes.parse_scene_text(text)
    assert [(x["seconds"], x["end"], x["desc"]) for x in items] == [
        (190, 250, "광고 매출 추이"), (300, None, "금리 표")]


@pytest.fixture
def talk(tmp_path, monkeypatch):
    """발표자와 슬라이드가 번갈아 나오는 150초. 앞 3초는 예고편, 62초부터 표, 끝에 첫 장 다시."""
    folder = tmp_path / f"강의 {VID}"
    parts = [(0, slide(0)), (3, check_person), (40, slide(0)), (52, slide(1)), (54, slide(2)),
             (62, check_person), (105, dark_host), (115, slide(0)), (122, check_person)]
    video = make_video(folder / "video" / f"{VID}.1080.mp4", parts, seconds=150, size=(1280, 720))
    small = cv2.VideoWriter(str(folder / "video" / f"{VID}.360.mp4"),
                            cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    cap = cv2.VideoCapture(str(video))
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        small.write(cv2.resize(frame, (W, H), interpolation=cv2.INTER_AREA))
    cap.release()
    small.release()
    (folder / "info.json").write_text(json.dumps({"title": "강의", "duration": 150}), encoding="utf-8")
    monkeypatch.setattr(yt, "saved_root", lambda: tmp_path)
    monkeypatch.setattr(yt, "maybe_reexec", lambda: None)
    monkeypatch.setattr(yt, "yt_dlp", lambda *a, **k: pytest.fail("영상을 받으면 안 됨"))
    monkeypatch.setattr(yt, "cmd_get", lambda *a: pytest.fail("유튜브를 부르면 안 됨"))
    return folder


def photo(path):
    return cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)


def test_range_keeps_every_slide_and_keep_takes_sub_numbers(talk, capsys):
    out = talk / "장면"
    assert yt.main(["scenes", VID, "0:35~1:05"]) == 0
    assert "사진 3장" in capsys.readouterr().out
    names = sorted((p.name for p in out.glob("*.jpg")), key=lambda n: n.split("_")[0])
    assert [n.split("_")[0] for n in names] == ["01", "01-2", "01-3"]
    assert [which(photo(out / n)) for n in names] == [[0], [1], [2]]
    assert photo(out / names[0]).shape[:2] == (720, 1280)
    assert 'data-no="1-2"' in (out / "고르기.html").read_text(encoding="utf-8")

    assert yt.main(["scenes", VID, "--keep", "1,1-3"]) == 0
    assert {p.name for p in out.glob("*.jpg")} == {names[0], names[2]}
    assert (out / "뺀것" / names[1]).exists()
    assert yt.main(["scenes", VID, "0:35~1:05"]) == 0
    assert not (out / names[1]).exists()
    assert "되살리지 않아요: 1-2" in capsys.readouterr().out


def test_range_without_slide_says_so(talk, capsys):
    assert yt.main(["scenes", VID, "1:10~1:40"]) == 0
    assert "슬라이드 없음: 1번" in capsys.readouterr().out
    assert "슬라이드 없음" in (talk / "장면" / "장면.md").read_text(encoding="utf-8")


def test_all_collects_each_slide_once(talk, capsys):
    out = talk / "장면"
    assert yt.main(["scenes", VID, "--all"]) == 0
    said = capsys.readouterr().out
    assert "사진 3장" in said and "슬라이드 없음: 0:" in said
    names = sorted((p.name for p in out.glob("*.jpg")), key=lambda n: n.split("_")[0])
    assert [which(photo(out / n)) for n in names] == [[0], [1], [2]]
    assert photo(out / names[0]).shape[:2] == (720, 1280)  # 훑기는 360p, 사진은 큰 영상에서
    state = json.loads((out / "장면.json").read_text(encoding="utf-8"))
    assert 40 <= state["items"][0]["seconds"] < 52  # 예고편 3초가 아니라 본편
    assert len(state["gaps"]) == 2
    assert yt.main(["scenes", VID, "--all"]) == 0  # 다시 돌려도 늘지 않는다
    assert len(list(out.glob("*.jpg"))) == 3


@pytest.mark.parametrize("asked, drop, kept", [
    (["0:45", "0:58"], "2", [1, 2]),  # 시각으로 찍고 첫 장을 뺌
    (["0:35~1:05"], "1-2,1-3", [1, 2]),  # 구간으로 찍고 첫 장을 뺌
], ids=["time", "range"])
def test_all_does_not_revive_a_slide_dropped_from_asked_places(talk, capsys, asked, drop, kept):
    out = talk / "장면"
    assert yt.main(["scenes", VID, *asked]) == 0
    assert yt.main(["scenes", VID, "--keep", drop]) == 0
    capsys.readouterr()
    assert yt.main(["scenes", VID, "--all"]) == 0  # 찍은 시각이 달라도 같은 슬라이드면 안 살린다
    assert "전에 뺀 슬라이드 1장은 다시 넣지 않아요" in capsys.readouterr().out
    shown = [which(photo(p)) for p in out.glob("*.jpg")]
    assert [0] not in shown and all([k] in shown for k in kept)


@pytest.mark.parametrize("asked", [["0:45", "0:58"], ["0:35~1:05"]], ids=["time", "range"])
def test_all_after_asked_places_does_not_add_the_same_slide_again(talk, capsys, asked):
    # 진짜 43분 영상: 시각으로 29장을 찍은 폴더에 --all 을 이어 돌리니 63장(같은 슬라이드가 두 번)
    out = talk / "장면"
    assert yt.main(["scenes", VID, *asked]) == 0
    taken = len(list(out.glob("*.jpg")))
    capsys.readouterr()
    assert yt.main(["scenes", VID, "--all"]) == 0
    assert f"이미 있는 슬라이드 {taken}장은 다시 넣지 않아요" in capsys.readouterr().out
    assert sorted(which(photo(p)) for p in out.glob("*.jpg")) == [[0], [1], [2]]


def test_all_keeps_a_slide_found_at_a_second_already_asked(talk, capsys):
    # 0:53 을 물으면 그 뒤까지 떠 있는 표가 찍힌다. --all 은 막대 차트를 0:53 에 찾는데,
    # 물은 시각이 같다고 건너뛰면 차트가 통째로 빠진다
    out = talk / "장면"
    assert yt.main(["scenes", VID, "0:53"]) == 0
    assert yt.main(["scenes", VID, "--all"]) == 0
    assert sorted(which(photo(p)) for p in out.glob("*.jpg")) == [[0], [1], [2]]


def test_all_does_not_revive_a_deleted_slide_without_its_candidates(talk, capsys):
    # 사진과 후보 폴더를 다 지워 견줄 것이 없어도 되살리지 않는다
    out = talk / "장면"
    assert yt.main(["scenes", VID, "--all"]) == 0
    sorted(out.glob("*.jpg"), key=lambda p: p.name.split("_")[0])[0].unlink()
    shutil.rmtree(out / "후보")
    capsys.readouterr()
    assert yt.main(["scenes", VID, "--all"]) == 0
    assert "되살리지 않아요: 1" in capsys.readouterr().out
    assert sorted(which(photo(p)) for p in out.glob("*.jpg")) == [[1], [2]]


def test_all_takes_no_times(talk, capsys):
    assert yt.main(["scenes", VID, "0:10", "--all"]) == 1
    assert "시각 없이" in capsys.readouterr().out


# ── 얌전히 앉아 말하는 발표자 (T309 두 번째) ──────────────────
# 총괄이 진짜 영상에서 잰 움직임(_live): 발표자 0.14~0.53, 가운데 0.38. 0.45 를 넘는 장은 29%뿐.

def calm_person(i: int):
    """책꽂이·창틀은 그대로이고 앉은 사람의 얼굴·손·윗몸만 조금씩 움직인다. 움직임 크기는 때마다 다르다."""
    frame = np.full((720, 1280, 3), (200, 206, 212), np.uint8)
    for y in (90, 200, 310, 420):
        cv2.line(frame, (40, y), (330, y), (40, 50, 60), 4)
        _glyphs(frame, 55, y - 40, 8, (30, 30, 30))
    for x in (960, 1090, 1220):
        cv2.line(frame, (x, 60), (x, 430), (60, 60, 60), 4)
    step = (i // 5) % 2  # 1초마다 조금 옮겨 앉는다
    size = (3, 0, 4, 2, 4, 3, 5, 1, 5)[(i // 25) % 9]  # 5초마다 손짓 크기가 바뀐다
    dx, dy = step * 12, step * 8
    body = (dx, dy) if size else (0, 0)  # 가장 얌전할 때는 얼굴만
    _checks(frame, 470, 360, 810, 720, *body)
    cv2.ellipse(frame, (640 + dx, 250 + dy), (75, 100), 0, 0, 360, (130, 165, 215), -1)
    for x in (610, 670):
        cv2.circle(frame, (x + dx, 230 + dy), 9, (40, 30, 30), -1)
    for k, (x, y) in enumerate(((345, 400), (860, 400), (345, 250), (860, 250))):  # 손
        move = step * 40 if k < size - 1 else 0
        _glyphs(frame, x + move, y, 3, (40, 40, 40))
        _glyphs(frame, x + move, y + 34, 3, (40, 40, 40))
    return frame


def live_of(tmp_path, scene, seconds=70):
    video = make_video(tmp_path / "live.mp4", [(0, scene)], seconds=seconds, size=(1280, 720))
    cap = cv2.VideoCapture(str(video))
    try:
        feats = [scenes._features(frame) for _, frame in scenes.read_frames(cap, 0)]
    finally:
        cap.release()
    return [scenes._live(feats, i)[0] for i in range(len(feats))]


def test_calm_person_moves_like_the_real_one(tmp_path):
    live = np.array(live_of(tmp_path, calm_person))
    assert 0.25 <= np.median(live) <= 0.45 and live.max() <= 0.6
    assert float(np.mean(live > scenes.LIVE_MAX)) < 0.35
    assert scenes.frame_score(calm_person(0)) >= scenes.GRAPH_MIN  # 점수로는 안 갈린다


def test_calm_person_who_keeps_coming_back_is_not_a_slide(tmp_path):
    parts = [(0, calm_person), (30, slide(0)), (36, calm_person), (66, slide(1)), (72, calm_person),
             (102, slide(2)), (108, calm_person)]
    slides, _ = slides_in(tmp_path, parts, 140)
    assert [which(x["frame"]) for x in slides] == [[0], [1], [2]]


def test_slide_held_for_a_fifth_of_the_video_stays(tmp_path):
    parts = [(0, calm_person), (20, slide(1)), (60, calm_person), (90, slide(2)), (96, calm_person),
             (130, slide(2)), (136, calm_person)]
    slides, _ = slides_in(tmp_path, parts, 170)
    assert [which(x["frame"]) for x in slides] == [[1], [2]]


def test_video_with_hardly_any_presenter_keeps_every_slide(tmp_path):
    # 같은 틀의 슬라이드로 몇 번씩 돌아온다 — 되풀이만으로는 빼지 않는다
    parts = [(0, slide(0)), (15, slide(1)), (30, slide(2)), (45, slide(0)), (60, slide(1)),
             (75, calm_person), (80, slide(2)), (95, slide(0))]
    slides, _ = slides_in(tmp_path, parts, 110)
    assert sorted(which(x["frame"]) for x in slides) == [[0], [1], [2]]


@pytest.fixture
def calm_talk(tmp_path, monkeypatch):
    """얌전한 발표자가 여러 번 돌아오는 160초. 30초에 첫 장, 100초에 둘째 장."""
    folder = tmp_path / f"차분한 강의 {VID}"
    parts = [(0, calm_person), (30, slide(0)), (40, calm_person), (100, slide(1)), (110, calm_person)]
    make_video(folder / "video" / f"{VID}.1080.mp4", parts, seconds=160, size=(1280, 720))
    (folder / "info.json").write_text(json.dumps({"title": "차분한 강의", "duration": 160}), encoding="utf-8")
    monkeypatch.setattr(yt, "saved_root", lambda: tmp_path)
    monkeypatch.setattr(yt, "maybe_reexec", lambda: None)
    monkeypatch.setattr(yt, "yt_dlp", lambda *a, **k: pytest.fail("영상을 받으면 안 됨"))
    monkeypatch.setattr(yt, "cmd_get", lambda *a: pytest.fail("유튜브를 부르면 안 됨"))
    return folder


@pytest.mark.parametrize("scan_small", [False, True], ids=["full", "360p"])
def test_asked_places_use_the_whole_video_to_know_the_presenter(calm_talk, capsys, scan_small):
    # 구간·시각 하나만 봐서는 발표자가 몇 번 나오는지 알 수 없다
    out = calm_talk / "장면"
    if scan_small:  # 360p 에서 잰 배경을 1080p 장면에 대도 같아야 한다
        cap = cv2.VideoCapture(str(calm_talk / "video" / f"{VID}.1080.mp4"))
        small = cv2.VideoWriter(str(calm_talk / "video" / f"{VID}.360.mp4"),
                                cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            small.write(cv2.resize(frame, (W, H), interpolation=cv2.INTER_AREA))
        cap.release()
        small.release()
    assert yt.main(["scenes", VID, "0:10", "0:35~0:55", "1:05~1:25", "2:20"]) == 0
    assert "슬라이드 없음: 3, 4번" in capsys.readouterr().out
    state = json.loads((out / "장면.json").read_text(encoding="utf-8"))
    mine = [x for x in state["items"] if x["no"] < 3]
    assert [(x["no"], x["sub"], which(photo(out / x["file"]))) for x in mine] == [(1, 1, [0]), (2, 1, [0])]


def test_all_drops_the_calm_presenter(calm_talk, monkeypatch, capsys):
    # 작은 화질을 못 받으면 큰 것을 그대로 훑는다
    monkeypatch.setattr(yt, "yt_dlp", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "403"))
    out = calm_talk / "장면"
    assert yt.main(["scenes", VID, "--all"]) == 0
    names = sorted((p.name for p in out.glob("*.jpg")), key=lambda n: n.split("_")[0])
    assert [which(photo(out / n)) for n in names] == [[0], [1]]


def test_range_without_slide_does_not_borrow_one_from_after_it(talk, capsys):
    # 1:40 에 끝나는 구간. 그 뒤 1:55 의 슬라이드는 5초 앞~25초 뒤 창에 들지만 구간 밖이다
    out = talk / "장면"
    assert yt.main(["scenes", VID, "1:35~1:50"]) == 0
    assert "슬라이드 없음: 1번" in capsys.readouterr().out
    item = json.loads((out / "장면.json").read_text(encoding="utf-8"))["items"][0]
    assert all(95 <= c["at"] <= 110 for c in item["cands"])
