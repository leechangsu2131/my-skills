"""src/aligner.py 시험 — 가짜(합성) 이미지만 쓴다. 학생 시험지는 쓰지 않는다.

- 무늬가 있는 가짜 '시험지'를 비틀어 ORB 로 다시 맞춰지는지
- 무늬가 없으면 쪽 테두리 방식 → 그것도 안 되면 크기만 맞추는지(False)
- 한글 경로 읽기·쓰기, 파일이 없을 때
"""
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import aligner  # noqa: E402


def make_template(w=800, h=1100, seed=7):
    """글자 비슷한 무늬(작은 사각형·선)를 흩뿌린 흰 종이."""
    rng = np.random.default_rng(seed)
    img = np.full((h, w, 3), 255, np.uint8)
    for _ in range(600):
        x, y = int(rng.integers(10, w - 40)), int(rng.integers(10, h - 40))
        bw, bh = int(rng.integers(4, 30)), int(rng.integers(3, 14))
        c = int(rng.integers(0, 120))
        cv2.rectangle(img, (x, y), (x + bw, y + bh), (c, c, c), -1)
    for _ in range(40):
        x, y = int(rng.integers(10, w - 200)), int(rng.integers(10, h - 10))
        cv2.line(img, (x, y), (x + int(rng.integers(40, 180)), y), (0, 0, 0), 2)
    return img


def small_image():
    img = np.full((60, 80, 3), 255, np.uint8)
    cv2.rectangle(img, (10, 10), (40, 30), (20, 30, 40), -1)
    return img


def warp(img, dx=18, dy=-12, angle=3.0):
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    m[:, 2] += (dx, dy)
    return cv2.warpAffine(img, m, (w, h), borderValue=(255, 255, 255))


def save(path, img):
    aligner._imwrite_safe(str(path), img)


def test_order_points_any_input_order():
    pts = np.array([[90, 80], [10, 10], [10, 80], [90, 10]], np.float32)
    out = aligner._order_points(pts)
    assert out.tolist() == [[10, 10], [90, 10], [90, 80], [10, 80]]


def test_imwrite_imread_roundtrip_korean_path(tmp_path):
    p = tmp_path / "한글 폴더" / "학생A 답안.png"
    p.parent.mkdir()
    img = small_image()
    save(p, img)
    back = aligner._imread_safe(str(p))
    assert back.shape == img.shape
    assert np.array_equal(back, img)  # png 는 손실 없음


def test_orb_aligns_shifted_rotated_copy(tmp_path):
    tmpl = make_template()
    stud = warp(tmpl)
    res = aligner._align_with_orb(tmpl, stud)
    assert res is not None
    aligned, conf = res
    assert aligned.shape == tmpl.shape
    assert conf >= aligner.ORB_MIN_CONFIDENCE
    # 맞춘 뒤에는 비틀기 전과 훨씬 가까워야 한다
    before = np.abs(tmpl.astype(int) - stud.astype(int)).mean()
    after = np.abs(tmpl.astype(int) - aligned.astype(int)).mean()
    assert after < before / 3


def test_orb_returns_none_for_blank_image():
    tmpl = make_template()
    blank = np.full_like(tmpl, 255)
    assert aligner._align_with_orb(tmpl, blank) is None


def test_orb_returns_none_for_unrelated_image():
    tmpl = make_template(seed=1)
    other = make_template(seed=99)
    assert aligner._align_with_orb(tmpl, other) is None


def test_find_doc_corners_page_on_dark_background():
    bg = np.full((600, 800), 30, np.uint8)
    cv2.rectangle(bg, (100, 60), (700, 540), 240, -1)
    corners = aligner._find_doc_corners(bg)
    assert corners is not None
    ordered = aligner._order_points(corners)
    assert abs(ordered[0][0] - 100) < 15 and abs(ordered[0][1] - 60) < 15
    assert abs(ordered[2][0] - 700) < 15 and abs(ordered[2][1] - 540) < 15


def test_find_doc_corners_none_when_nothing_found():
    assert aligner._find_doc_corners(np.full((300, 300), 128, np.uint8)) is None


def test_find_doc_corners_ignores_tiny_shapes():
    img = np.full((600, 800), 30, np.uint8)
    cv2.rectangle(img, (10, 10), (60, 50), 240, -1)  # 쪽의 5% 미만
    assert aligner._find_doc_corners(img) is None


def test_contour_fallback_output_has_template_size():
    tmpl = make_template(400, 560)
    bg = np.full((600, 800, 3), 30, np.uint8)
    cv2.rectangle(bg, (100, 60), (700, 540), (240, 240, 240), -1)
    out = aligner._align_with_contours(tmpl, bg)
    assert out is not None and out.shape == tmpl.shape


def test_contour_fallback_none_on_flat_image():
    tmpl = make_template(400, 560)
    flat = np.full((300, 300, 3), 128, np.uint8)
    assert aligner._align_with_contours(tmpl, flat) is None


def test_align_image_orb_success_writes_output(tmp_path):
    tmpl = make_template()
    save(tmp_path / "t.png", tmpl)
    save(tmp_path / "s.png", warp(tmpl))
    out = tmp_path / "새 폴더" / "a.png"  # 폴더가 없어도 만든다
    assert aligner.align_image(str(tmp_path / "s.png"), str(tmp_path / "t.png"), str(out)) is True
    res = aligner._imread_safe(str(out))
    assert res.shape == tmpl.shape


def test_align_image_contour_fallback_returns_true(tmp_path):
    tmpl = make_template(400, 560)
    bg = np.full((600, 800, 3), 30, np.uint8)
    cv2.rectangle(bg, (100, 60), (700, 540), (240, 240, 240), -1)
    save(tmp_path / "t.png", tmpl)
    save(tmp_path / "s.png", bg)
    out = tmp_path / "o.png"
    assert aligner.align_image(str(tmp_path / "s.png"), str(tmp_path / "t.png"), str(out)) is True
    assert aligner._imread_safe(str(out)).shape == tmpl.shape


def test_align_image_resize_only_returns_false_but_writes(tmp_path):
    tmpl = make_template(400, 560)
    flat = np.full((300, 300, 3), 128, np.uint8)
    save(tmp_path / "t.png", tmpl)
    save(tmp_path / "s.png", flat)
    out = tmp_path / "o.png"
    assert aligner.align_image(str(tmp_path / "s.png"), str(tmp_path / "t.png"), str(out)) is False
    assert aligner._imread_safe(str(out)).shape == tmpl.shape


def test_align_image_missing_student_or_template(tmp_path):
    tmpl = small_image()
    save(tmp_path / "t.png", tmpl)
    save(tmp_path / "s.png", tmpl)
    out = tmp_path / "o.png"
    # 안 읽히는 파일(그림이 아닌 글)
    (tmp_path / "bad.png").write_bytes(b"not an image")
    assert aligner.align_image(str(tmp_path / "bad.png"), str(tmp_path / "t.png"), str(out)) is False
    assert aligner.align_image(str(tmp_path / "s.png"), str(tmp_path / "bad.png"), str(out)) is False
    assert not out.exists()
