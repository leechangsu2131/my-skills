"""휴대폰 사진 수신은 임시 코드·전용 경로·로컬 파일만 사용한다."""
import json
import pathlib
import sys
import urllib.error
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import phone_share  # noqa: E402

JPEG = b"\xff\xd8\xfffake-photo"


@pytest.fixture
def receiver(tmp_path):
    service = phone_share.PhotoShareService(
        tmp_path / "phone_photos", bind_host="127.0.0.1", advertise_host="127.0.0.1",
        port=0, code_factory=lambda: "12345678",
    )
    info = service.start()
    yield service, info, tmp_path / "phone_photos"
    service.stop()


def request(url, *, method="GET", headers=None, data=None):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=3) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read()
    except urllib.error.HTTPError as response:
        return response.code, response.headers.get("Content-Type", ""), response.read()
    except urllib.error.URLError:
        return 0, "", b""


def test_receiver_only_serves_phone_page_and_accepts_code_protected_image(receiver):
    service, info, root = receiver
    status, content_type, page = request(info["url"])
    assert status == 200
    assert "text/html" in content_type
    assert "사진 보내기".encode("utf-8") in page

    status, _, raw = request(info["url"].replace("/phone", "/upload"), method="POST",
                             headers={"X-Share-Code": "12345678", "Content-Type": "image/jpeg"}, data=JPEG)
    result = json.loads(raw.decode("utf-8"))
    assert status == 200
    assert result["count"] == 1
    day = __import__("datetime").date.today().isoformat()
    photos = phone_share.list_photos(root, day)
    assert len(photos) == 1
    assert photos[0]["size"] == len(JPEG)
    saved, mime = phone_share.read_photo(root, day, photos[0]["name"])
    assert saved == JPEG and mime == "image/jpeg"


def test_receiver_rejects_other_routes_hosts_origins_and_wrong_codes(receiver):
    _, info, _ = receiver
    status, _, _ = request(info["url"].replace("/phone", "/api/state"))
    assert status == 404
    status, _, _ = request(info["url"], headers={"Host": "example.com"})
    assert status == 403
    status, _, _ = request(info["url"], headers={"Origin": "http://example.com"})
    assert status == 403
    upload = info["url"].replace("/phone", "/upload")
    for _ in range(phone_share.MAX_BAD_CODES):
        status, _, _ = request(upload, method="POST", headers={"X-Share-Code": "00000000", "Content-Type": "image/jpeg"}, data=JPEG)
        assert status == 401
    status, _, _ = request(upload, method="POST", headers={"X-Share-Code": "00000000", "Content-Type": "image/jpeg"}, data=JPEG)
    assert status == 429


def test_receiver_rejects_non_images_and_stops_accepting(receiver):
    service, info, _ = receiver
    upload = info["url"].replace("/phone", "/upload")
    status, _, _ = request(upload, method="POST", headers={"X-Share-Code": "12345678", "Content-Type": "image/png"}, data=b"not a png")
    assert status == 415
    assert service.stop()["stopped"] is True
    status, _, _ = request(info["url"])
    assert status == 0


def test_session_expiry_closes_the_listener(tmp_path):
    now = [10.0]
    service = phone_share.PhotoShareService(
        tmp_path / "photos", bind_host="127.0.0.1", advertise_host="127.0.0.1", port=0,
        code_factory=lambda: "12345678", clock=lambda: now[0],
    )
    info = service.start()
    now[0] += phone_share.SESSION_SECONDS + 1
    assert service.status()["active"] is False
    status, _, _ = request(info["url"])
    assert status == 0


def test_photo_paths_reject_traversal(tmp_path):
    with pytest.raises(ValueError):
        phone_share.read_photo(tmp_path, "2026-11-30", "..\\outside.jpg")
    with pytest.raises(ValueError):
        phone_share.list_photos(tmp_path, "../../etc")
