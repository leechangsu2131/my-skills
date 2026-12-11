"""Opt-in, local-network photo receiver isolated from the lesson assistant API."""
from __future__ import annotations

import hmac
import ipaddress
import base64
from io import BytesIO
import json
import mimetypes
import secrets
import socket
import threading
import time
import uuid
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit


MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_SESSION_BYTES = 100 * 1024 * 1024
MAX_SESSION_FILES = 20
SESSION_SECONDS = 15 * 60
MAX_BAD_CODES = 5
BAD_CODE_WINDOW = 5 * 60
MIME_EXTENSIONS = {
    "image/jpeg": (".jpg", "image/jpeg"),
    "image/png": (".png", "image/png"),
    "image/webp": (".webp", "image/webp"),
    "image/heic": (".heic", "image/heic"),
    "image/heif": (".heic", "image/heif"),
}


def _local_ip() -> str | None:
    addresses = set()
    try:
        for item in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            addresses.add(item[4][0])
    except OSError:
        pass
    for candidate in sorted(addresses):
        try:
            ip = ipaddress.ip_address(candidate)
            if ip.is_private and not ip.is_loopback and not ip.is_link_local:
                return str(ip)
        except ValueError:
            continue
    # UDP connect selects the local route but sends no packet.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 9))
            candidate = sock.getsockname()[0]
        ip = ipaddress.ip_address(candidate)
        if ip.is_private and not ip.is_loopback and not ip.is_link_local:
            return str(ip)
    except OSError:
        pass
    return None


def _is_image(data: bytes, content_type: str) -> bool:
    if content_type == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    if content_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if content_type in ("image/heic", "image/heif"):
        return len(data) >= 16 and data[4:8] == b"ftyp" and any(
            brand in data[8:32] for brand in (b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1")
        )
    return False


class PhotoShareService:
    """A short-lived LAN listener with no access to lesson or student APIs."""

    def __init__(self, photo_root, *, bind_host: str = "0.0.0.0", port: int = 0,
                 advertise_host: str | None = None, code_factory=None, clock=None):
        self.photo_root = Path(photo_root)
        self.bind_host = bind_host
        self.port = int(port)
        self.advertise_host = advertise_host
        self.code_factory = code_factory or (lambda: f"{secrets.randbelow(100_000_000):08d}")
        self.clock = clock or time.monotonic
        self.deadline = 0.0
        self.code = ""
        self.files = 0
        self.bytes = 0
        self._bad_codes: dict[str, list[float]] = {}
        self._lock = threading.RLock()
        self._server = None
        self._thread = None
        self._expiry_timer = None
        self._allowed_hosts: set[str] = set()

    def start(self) -> dict:
        with self._lock:
            if self._server is not None and self.clock() < self.deadline:
                return self._info()
            if self._server is not None:
                self._stop_locked()
            host = self.advertise_host or _local_ip()
            if not host:
                raise RuntimeError("같은 Wi-Fi에서 쓸 PC 주소를 찾지 못했어요.")
            self.code = str(self.code_factory())
            if len(self.code) != 8 or not self.code.isdigit():
                raise ValueError("임시 코드는 8자리 숫자여야 해요.")
            self.deadline = self.clock() + SESSION_SECONDS
            self.files = 0
            self.bytes = 0
            self._bad_codes.clear()
            server = ThreadingHTTPServer((self.bind_host, self.port), _PhotoHandler)
            server.daemon_threads = True
            server.service = self
            self.port = int(server.server_address[1])
            self.advertise_host = host
            try:
                self.qr_data_url = self._make_qr_data_url(
                    f"http://{host}:{self.port}/phone?code={quote(self.code)}"
                )
            except Exception as exc:
                server.server_close()
                raise RuntimeError("QR 코드를 만들지 못했어요. 수업 비서 requirements.txt를 설치해 주세요.") from exc
            self._allowed_hosts = {
                f"{host}:{self.port}".lower(), f"127.0.0.1:{self.port}", f"localhost:{self.port}"
            }
            self._server = server
            self._thread = threading.Thread(target=server.serve_forever, name="PhonePhotoReceiver", daemon=True)
            self._thread.start()
            self._expiry_timer = threading.Timer(SESSION_SECONDS, self.stop)
            self._expiry_timer.daemon = True
            self._expiry_timer.start()
            return self._info()

    def _info(self) -> dict:
        return {
            "status": "success", "active": True,
            "url": f"http://{self.advertise_host}:{self.port}/phone",
            "code": self.code, "expires_in": max(0, int(self.deadline - self.clock())),
            "files": self.files, "bytes": self.bytes, "qr_data_url": self.qr_data_url,
        }

    @staticmethod
    def _make_qr_data_url(url: str) -> str:
        import qrcode
        from qrcode.image.svg import SvgPathImage

        qr = qrcode.QRCode(box_size=6, border=3, error_correction=qrcode.constants.ERROR_CORRECT_M)
        qr.add_data(url)
        qr.make(fit=True)
        image = qr.make_image(image_factory=SvgPathImage, fill_color="#173d2b", back_color="white")
        output = BytesIO()
        image.save(output)
        encoded = base64.b64encode(output.getvalue()).decode("ascii")
        return f"data:image/svg+xml;base64,{encoded}"

    def status(self) -> dict:
        with self._lock:
            if self._server is not None and self.clock() < self.deadline:
                return self._info()
            active = self._server is not None
        if active:
            self.stop()
        return {"status": "success", "active": False}

    def stop(self) -> dict:
        with self._lock:
            had_server = self._server is not None
            self._stop_locked()
        return {"status": "success", "active": False, "stopped": had_server}

    def _stop_locked(self) -> None:
        server, thread = self._server, self._thread
        timer, self._expiry_timer = self._expiry_timer, None
        self._server = self._thread = None
        self.code = ""
        self.qr_data_url = ""
        self.deadline = 0.0
        self._allowed_hosts.clear()
        if timer is not None and timer is not threading.current_thread():
            timer.cancel()
        if server is not None:
            server.shutdown()
            server.server_close()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=3)

    def request_allowed(self, handler) -> bool:
        host = str(handler.headers.get("Host", "")).lower()
        if host not in self._allowed_hosts:
            return False
        origin = handler.headers.get("Origin")
        return origin is None or origin.lower() == f"http://{host}"

    def check_code(self, code: str, client_ip: str) -> tuple[bool, int]:
        now = self.clock()
        with self._lock:
            if self._server is None or now >= self.deadline:
                return False, 410
            recent = [stamp for stamp in self._bad_codes.get(client_ip, []) if now - stamp < BAD_CODE_WINDOW]
            self._bad_codes[client_ip] = recent
            if len(recent) >= MAX_BAD_CODES:
                return False, 429
            if hmac.compare_digest(str(code), self.code):
                return True, 200
            recent.append(now)
            return False, 401

    def save_image(self, content_type: str, data: bytes) -> dict:
        info = MIME_EXTENSIONS.get(content_type)
        if not info or not _is_image(data, content_type):
            raise ValueError("지원하는 사진 파일인지 확인해 주세요.")
        if not data or len(data) > MAX_UPLOAD_BYTES:
            raise OverflowError(f"사진은 한 장에 {MAX_UPLOAD_BYTES // (1024 * 1024)}MB까지 보낼 수 있어요.")
        with self._lock:
            if self._server is None or self.clock() >= self.deadline:
                raise RuntimeError("사진 받기 시간이 끝났어요. PC에서 다시 켜 주세요.")
            if self.files >= MAX_SESSION_FILES or self.bytes + len(data) > MAX_SESSION_BYTES:
                raise OverflowError("이번 연결에서 받을 수 있는 사진 수 또는 크기를 넘었어요.")
            extension, mime = info
            day = date.today().isoformat()
            folder = self.photo_root / day
            folder.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().astimezone().strftime("%H%M%S")
            name = f"{stamp}_{uuid.uuid4().hex[:10]}{extension}"
            target = folder / name
            temporary = target.with_suffix(target.suffix + ".tmp")
            try:
                temporary.write_bytes(data)
                temporary.replace(target)
            finally:
                if temporary.exists():
                    temporary.unlink()
            self.files += 1
            self.bytes += len(data)
        return {"status": "success", "name": name, "size": len(data), "mime": mime, "count": self.files}


class _PhotoHandler(BaseHTTPRequestHandler):
    server: ThreadingHTTPServer

    def log_message(self, _format, *args):
        # Do not log access codes, photo names, or other request data.
        return

    def _json(self, value: dict, status: int = 200):
        raw = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self.server.service.request_allowed(self):
            return self._json({"status": "error", "message": "이 전송 주소에서만 열 수 있어요."}, 403)
        if urlsplit(self.path).path != "/phone":
            return self._json({"status": "error", "message": "없는 주소"}, 404)
        page = (Path(__file__).resolve().parent / "web" / "phone_photo_upload.html").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def do_POST(self):
        service = self.server.service
        if not service.request_allowed(self):
            return self._json({"status": "error", "message": "이 전송 주소에서만 보낼 수 있어요."}, 403)
        if self.path != "/upload":
            return self._json({"status": "error", "message": "없는 주소"}, 404)
        allowed, code = service.check_code(self.headers.get("X-Share-Code", ""), self.client_address[0])
        if not allowed:
            message = "코드가 맞지 않아요." if code == 401 else "틀린 코드 입력이 많아요. 잠시 뒤 다시 해 주세요." if code == 429 else "사진 받기 시간이 끝났어요. PC에서 다시 켜 주세요."
            return self._json({"status": "error", "message": message}, code)
        content_type = str(self.headers.get("Content-Type", "")).split(";", 1)[0].strip().lower()
        if content_type not in MIME_EXTENSIONS:
            return self._json({"status": "error", "message": "사진 파일만 보낼 수 있어요."}, 415)
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._json({"status": "error", "message": "사진 크기를 확인할 수 없어요."}, 400)
        if not 0 < length <= MAX_UPLOAD_BYTES:
            return self._json({"status": "error", "message": f"사진은 한 장에 {MAX_UPLOAD_BYTES // (1024 * 1024)}MB까지 보낼 수 있어요."}, 413)
        data = self.rfile.read(length)
        if len(data) != length:
            return self._json({"status": "error", "message": "사진 전송이 끝나지 않았어요."}, 400)
        try:
            return self._json(service.save_image(content_type, data))
        except OverflowError as exc:
            return self._json({"status": "error", "message": str(exc)}, 413)
        except ValueError as exc:
            return self._json({"status": "error", "message": str(exc)}, 415)
        except RuntimeError as exc:
            return self._json({"status": "error", "message": str(exc)}, 410)


def cloud_request_info(url: str) -> dict:
    """OneDrive 파일 요청 링크를 QR로 보여 준다. 링크 자체가 업로드 권한이다."""
    parsed = urlsplit(str(url or "").strip())
    host = (parsed.hostname or "").lower()
    allowed_host = host == "1drv.ms" or host == "onedrive.live.com" or host.endswith(".sharepoint.com")
    if parsed.scheme != "https" or not allowed_host or parsed.username or parsed.password:
        raise ValueError("OneDrive 파일 요청 링크(https)를 확인해 주세요.")
    try:
        qr_data_url = PhotoShareService._make_qr_data_url(parsed.geturl())
    except Exception as exc:
        raise RuntimeError("QR 코드를 만들지 못했어요. 수업 비서 requirements.txt를 설치해 주세요.") from exc
    return {
        "status": "success", "active": True, "mode": "onedrive",
        "url": parsed.geturl(), "code": "", "expires_in": None,
        "qr_data_url": qr_data_url,
    }


def list_photos(photo_root, day: str) -> list[dict]:
    try:
        day = date.fromisoformat(str(day)).isoformat()
    except (TypeError, ValueError) as exc:
        raise ValueError("날짜 형식이 잘못됐어요.") from exc
    folder = Path(photo_root) / day
    if not folder.is_dir():
        return []
    items = []
    for path in folder.iterdir():
        if not path.is_file() or path.suffix.lower() not in {".jpg", ".png", ".webp", ".heic"}:
            continue
        mime = mimetypes.guess_type(path.name)[0] or ("image/heic" if path.suffix.lower() == ".heic" else "application/octet-stream")
        items.append({"name": path.name, "size": path.stat().st_size, "mime": mime,
                      "modified": datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="minutes"),
                      "url": f"/api/phone-photo?date={day}&name={quote(path.name)}"})
    return sorted(items, key=lambda item: item["name"], reverse=True)


def read_photo(photo_root, day: str, name: str) -> tuple[bytes, str]:
    try:
        day = date.fromisoformat(str(day)).isoformat()
    except (TypeError, ValueError) as exc:
        raise ValueError("날짜 형식이 잘못됐어요.") from exc
    if (not isinstance(name, str) or "\\" in name or "/" in name or Path(name).name != name
            or Path(name).suffix.lower() not in {".jpg", ".png", ".webp", ".heic"}):  # 역슬래시는 리눅스에서 경로 구분이 아니라서 따로 막음
        raise ValueError("사진 주소가 올바르지 않아요.")
    root = Path(photo_root).resolve()
    path = (root / day / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise FileNotFoundError("사진이 없어요.")
    mime = mimetypes.guess_type(path.name)[0] or ("image/heic" if path.suffix.lower() == ".heic" else "application/octet-stream")
    return path.read_bytes(), mime


def list_inbox_photos(inbox, day: str) -> list[dict]:
    """OneDrive 동기화 폴더의 사진을 수정 날짜별로 보여 준다."""
    try:
        day = date.fromisoformat(str(day)).isoformat()
    except (TypeError, ValueError) as exc:
        raise ValueError("날짜 형식이 잘못됐어요.") from exc
    root = Path(inbox).resolve()
    if not root.is_dir():
        return []
    items = []
    for path in root.iterdir():
        if not path.is_file() or path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".heic"}:
            continue
        stat = path.stat()
        modified = datetime.fromtimestamp(stat.st_mtime).astimezone()
        if modified.date().isoformat() != day or stat.st_size > MAX_UPLOAD_BYTES:
            continue
        mime = mimetypes.guess_type(path.name)[0] or ("image/heic" if path.suffix.lower() == ".heic" else "application/octet-stream")
        items.append({"name": path.name, "size": stat.st_size, "mime": mime,
                      "modified": modified.isoformat(timespec="minutes"),
                      "url": f"/api/phone-photo?date={day}&name={quote(path.name)}&source=onedrive"})
    return sorted(items, key=lambda item: item["modified"], reverse=True)


def read_inbox_photo(inbox, day: str, name: str) -> tuple[bytes, str]:
    try:
        day = date.fromisoformat(str(day)).isoformat()
    except (TypeError, ValueError) as exc:
        raise ValueError("날짜 형식이 잘못됐어요.") from exc
    if (not isinstance(name, str) or "\\" in name or "/" in name or Path(name).name != name
            or Path(name).suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".heic"}):
        raise ValueError("사진 주소가 올바르지 않아요.")
    root = Path(inbox).resolve()
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise FileNotFoundError("사진이 없어요.")
    stat = path.stat()
    if stat.st_size > MAX_UPLOAD_BYTES:
        raise ValueError(f"사진은 한 장에 {MAX_UPLOAD_BYTES // (1024 * 1024)}MB까지 볼 수 있어요.")
    if datetime.fromtimestamp(stat.st_mtime).astimezone().date().isoformat() != day:
        raise FileNotFoundError("사진이 없어요.")
    mime = mimetypes.guess_type(path.name)[0] or ("image/heic" if path.suffix.lower() == ".heic" else "application/octet-stream")
    return path.read_bytes(), mime
