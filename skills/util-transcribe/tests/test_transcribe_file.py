from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import wave
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "transcribe_file.py"
spec = importlib.util.spec_from_file_location("transcribe_file", SCRIPT)
tf = importlib.util.module_from_spec(spec)
assert spec.loader
spec.loader.exec_module(tf)


def wav(path: Path, seconds=10):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\0\0" * 8000 * seconds)
    return path


def webm(path: Path, seconds=6):
    import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i",
                    "sine=frequency=440:sample_rate=24000", "-t", str(seconds),
                    "-c:a", "libopus", "-f", "webm", str(path)], check=True,
                   capture_output=True, timeout=30)
    return path


class FakeClova:
    def __init__(self, blocks=None, left=500, statuses=None):
        self.blocks = blocks if blocks is not None else [{"start": 9000, "end": 9900, "text": "안녕하세요", "speakerId": "1"}]
        self.left = left
        self.statuses = list(statuses or ["DONE"])
        self.uploads = []
        self.closed = False
        self.note_id = "note-123"

    def remaining(self):
        return self.left, "2027-01-01"

    def upload(self, audio):
        self.uploads.append(Path(audio).name)
        return self.note_id

    def transcript(self, note_id):
        state = self.statuses.pop(0) if self.statuses else "DONE"
        return state, ""

    def note(self, note_id):
        return {"script": {"blockList": self.blocks}}

    def close(self):
        self.closed = True


def run(path, tmp_path, client, **kwargs):
    return tf.transcribe(path, state_path=tmp_path / "notes.json", client=client, poll_seconds=0, **kwargs)


def test_clova_upload_error_keeps_visible_message():
    clova_path = SCRIPT.parent / "clova.py"
    clova_spec = importlib.util.spec_from_file_location("shared_clova_for_test", clova_path)
    clova = importlib.util.module_from_spec(clova_spec)
    clova_spec.loader.exec_module(clova)

    class Tab:
        def js(self, script, await_promise=False):
            return "이 파일 형식은 지원하지 않습니다."

    client = clova.Clova.__new__(clova.Clova)
    client.t = Tab()
    assert client._upload_error_text([]) == "이 파일 형식은 지원하지 않습니다."


def test_clova_upload_returns_rejection_without_waiting_for_timeout():
    clova_path = SCRIPT.parent / "clova.py"
    clova_spec = importlib.util.spec_from_file_location("shared_clova_upload_test", clova_path)
    clova = importlib.util.module_from_spec(clova_spec)
    clova_spec.loader.exec_module(clova)

    class Tab:
        def __init__(self):
            self.line_calls = 0
            self.queue = [
                {"method": "Page.fileChooserOpened", "params": {"backendNodeId": 9}},
                None,
            ]
            self.events = self

        def goto(self, *args, **kwargs): pass
        def pump(self, *_args): pass
        def call(self, *_args, **_kwargs): pass
        def clear(self): pass
        def next_event(self): return self.queue.pop(0)
        def js(self, script, await_promise=False):
            if "querySelectorAll('button')" in script: return True
            if "createTreeWalker" in script:
                self.line_calls += 1
                return ["지원 파일 형식 안내"] if self.line_calls == 1 else ["지원 파일 형식 안내", "이 파일 형식은 지원하지 않습니다."]
            if "role=alert" in script:
                return ""
            return ""

    client = clova.Clova.__new__(clova.Clova)
    client.t = Tab()
    client._click = lambda _label: True
    with pytest.raises(clova.ClovaError, match="이 파일 형식은 지원하지 않습니다"):
        client.upload(Path("unsupported.wav"), wait=30)


def test_existing_upload_guide_and_note_list_failure_are_not_rejections():
    clova_path = SCRIPT.parent / "clova.py"
    clova_spec = importlib.util.spec_from_file_location("shared_clova_existing_text_test", clova_path)
    clova = importlib.util.module_from_spec(clova_spec)
    clova_spec.loader.exec_module(clova)

    class Tab:
        def js(self, script, await_promise=False):
            return ["지원 파일 형식: m4a", "변환 실패"] if "createTreeWalker" in script else ""

    client = clova.Clova.__new__(clova.Clova)
    client.t = Tab()
    assert client._upload_error_text(["지원 파일 형식: m4a", "변환 실패"]) == ""


def test_upload_succeeds_with_guide_and_failed_note_already_visible():
    clova_path = SCRIPT.parent / "clova.py"
    clova_spec = importlib.util.spec_from_file_location("shared_clova_existing_upload_test", clova_path)
    clova = importlib.util.module_from_spec(clova_spec)
    clova_spec.loader.exec_module(clova)

    class Tab:
        def __init__(self):
            self.queue = [
                {"method": "Page.fileChooserOpened", "params": {"backendNodeId": 9}},
                {"method": "Network.requestWillBeSent", "params": {"request": {"method": "POST", "url": "https://x/recognition"}}},
                None,
            ]
            self.events = self

        def goto(self, *_a, **_k): pass
        def pump(self, *_a): pass
        def call(self, *_a, **_k): pass
        def clear(self): pass
        def next_event(self): return self.queue.pop(0)
        def js(self, script, await_promise=False):
            if "querySelectorAll('button')" in script: return True
            if "location.href" in script:
                return "https://clovanote.naver.com/note-detail/n123"
            if "createTreeWalker" in script:
                return ["지원 파일 형식 안내", "변환 실패"]
            return ""

    client = clova.Clova.__new__(clova.Clova)
    client.t = Tab()
    client._click = lambda _label: True
    assert client.upload(Path("voice.wav"), wait=30) == "n123"


def test_new_rejection_is_reported_but_started_request_alert_is_ignored():
    clova_path = SCRIPT.parent / "clova.py"
    clova_spec = importlib.util.spec_from_file_location("shared_clova_started_test", clova_path)
    clova = importlib.util.module_from_spec(clova_spec)
    clova_spec.loader.exec_module(clova)

    class Tab:
        def __init__(self, started):
            self.started = started
            self.line_calls = 0
            self.queue = [{"method": "Page.fileChooserOpened", "params": {"backendNodeId": 9}}]
            if started:
                self.queue.append({"method": "Network.requestWillBeSent", "params": {"request": {"method": "POST", "url": "https://x/recognition"}}})
            self.queue.append(None)
            self.events = self

        def goto(self, *_a, **_k): pass
        def pump(self, *_a): pass
        def call(self, *_a, **_k): pass
        def clear(self): pass
        def next_event(self): return self.queue.pop(0)
        def js(self, script, await_promise=False):
            if "querySelectorAll('button')" in script: return True
            if "location.href" in script:
                return "https://clovanote.naver.com/note-detail/n123" if self.started else "https://clovanote.naver.com/"
            if "createTreeWalker" in script:
                self.line_calls += 1
                return ["안내"] if self.line_calls == 1 else ["안내", "이 파일 형식은 지원하지 않습니다."]
            if "role=alert" in script:
                return "이 파일 형식은 지원하지 않습니다."
            return ""

    client = clova.Clova.__new__(clova.Clova)
    client._click = lambda _label: True
    client.t = Tab(False)
    with pytest.raises(clova.ClovaError, match="지원하지 않습니다"):
        client.upload(Path("bad.wav"), wait=30)
    client.t = Tab(True)
    assert client.upload(Path("ok.wav"), wait=30) == "n123"


def test_first_upload_and_same_content_does_not_upload_again(tmp_path):
    audio = wav(tmp_path / "한글 빈칸 녹음.wav")
    client = FakeClova()
    first = run(audio, tmp_path, client)
    second = run(audio, tmp_path, client)
    assert first["status"] == second["status"] == "통과"
    assert len(client.uploads) == 1
    assert "[00:00:09] 말한 사람 1: 안녕하세요" in Path(first["path"]).read_text(encoding="utf-8")
    assert Path(first["path"]).parent != audio.parent or Path(first["path"]) != audio


def test_interrupted_after_upload_resumes_saved_note_id(tmp_path):
    audio = wav(tmp_path / "voice.wav")
    client = FakeClova(statuses=["PROCESSING"])
    with pytest.raises(RuntimeError, match="아직 끝나지"):
        run(audio, tmp_path, client, timeout=0)
    saved = json.loads((tmp_path / "notes.json").read_text(encoding="utf-8"))
    assert saved
    client.statuses = ["DONE"]
    result = run(audio, tmp_path, client)
    assert result["status"] == "통과" and len(client.uploads) == 1


def test_login_lost_is_reported_without_upload(tmp_path, monkeypatch):
    audio = wav(tmp_path / "voice.wav")
    class LoginLost:
        def remaining(self): raise RuntimeError("로그인이 풀렸어요")
    c = LoginLost()
    with pytest.raises(RuntimeError, match="로그인이 풀렸어요"):
        run(audio, tmp_path, c)


def test_quota_shortage_stops_before_upload(tmp_path):
    audio = wav(tmp_path / "voice.wav", seconds=20)
    client = FakeClova(left=0.1)
    with pytest.raises(RuntimeError, match="올리지 않았어요"):
        run(audio, tmp_path, client)
    assert not client.uploads


def test_empty_transcript_is_failure(tmp_path):
    audio = wav(tmp_path / "voice.wav")
    client = FakeClova(blocks=[])
    with pytest.raises(RuntimeError, match="비어 있어요"):
        run(audio, tmp_path, client)


def test_short_last_time_is_confirmation_needed_not_failure(tmp_path):
    audio = wav(tmp_path / "voice.wav", seconds=90)
    client = FakeClova(blocks=[{"start": 10000, "text": "말", "speakerId": "2"}])
    result = run(audio, tmp_path, client)
    assert result["status"] == "확인 필요"
    assert result["reason"]
    assert Path(result["path"]).is_file()


def test_unknown_duration_stops_before_upload(tmp_path):
    audio = tmp_path / "이름 있는 파일.m4a"
    audio.write_bytes(b"not audio")
    client = FakeClova()
    with pytest.raises(ValueError, match="길이를 확인하지 못했어요"):
        run(audio, tmp_path, client)
    assert not client.uploads


def test_clova_180_minute_limit_stops_before_upload(tmp_path, monkeypatch):
    audio = wav(tmp_path / "long.wav")
    monkeypatch.setattr(tf, "audio_duration", lambda _path: 180 * 60 + 1)
    client = FakeClova()
    with pytest.raises(ValueError, match="180분"):
        run(audio, tmp_path, client)
    assert not client.uploads


def test_unconfirmed_format_stops_before_upload(tmp_path, monkeypatch):
    audio = tmp_path / "voice.flac"
    audio.write_bytes(b"data")
    monkeypatch.setattr(tf, "audio_duration", lambda _path: 5)
    client = FakeClova()
    with pytest.raises(ValueError, match="python collect.py whisper"):
        run(audio, tmp_path, client)
    assert not client.uploads


def test_upload_only_applies_duration_limit_to_every_format(tmp_path, monkeypatch):
    audio = wav(tmp_path / "long.wav")
    monkeypatch.setattr(tf, "audio_duration", lambda _path: 180 * 60 + 1)
    monkeypatch.setattr(tf.skill_env, "data_dir", lambda _name=None: tmp_path / "data")
    client = FakeClova()
    with pytest.raises(ValueError, match="180분"):
        tf.upload_only(audio, client=client, account=1)
    assert not client.uploads


def test_upload_only_replaces_a_failed_recorded_note_once(tmp_path, monkeypatch):
    audio = wav(tmp_path / "retry.wav")
    monkeypatch.setattr(tf.skill_env, "data_dir", lambda _name=None: tmp_path / "data")
    ledger = tf._state_path()
    tf._save_state(ledger, {tf._hash(audio): {"note_id": "failed-note", "account": 1}})
    client = FakeClova(statuses=["FAIL"])
    assert tf.upload_only(audio, client=client, account=1) == client.note_id
    assert client.uploads == [audio.name]


def test_name_matched_note_is_recorded_only_when_duration_matches(tmp_path):
    audio = wav(tmp_path / "녹음 1.wav", seconds=10)
    client = FakeClova()
    client.note = lambda _note: {"noteInfo": {"audioDuration": 10_000}}
    tf.transcript_with_client(audio, "same-name-note", client=client, account=2)
    assert tf.lookup(audio)[0] == "same-name-note"

    other = wav(tmp_path / "녹음 1-other.wav", seconds=20)
    tf.transcript_with_client(other, "same-name-note", client=client, account=2)
    assert tf.lookup(other) == (None, None)


def test_cli_failure_has_nonzero_and_one_line_reason(tmp_path, capsys):
    code = tf.main([str(tmp_path / "없음.wav")])
    output = capsys.readouterr()
    assert code != 0 and "전사 실패:" in output.err and len(output.err.strip().splitlines()) == 1


def test_output_cannot_overwrite_original(tmp_path):
    audio = wav(tmp_path / "원본.wav")
    client = FakeClova()
    with pytest.raises(ValueError, match="원본을 보존"):
        tf.transcribe(audio, audio, state_path=tmp_path / "notes.json", client=client)
    assert not client.uploads and audio.is_file()


def test_real_webm_converts_to_m4a_with_matching_duration_and_deletes_after_pass(tmp_path, monkeypatch):
    audio = webm(tmp_path / "short.webm")
    monkeypatch.setattr(tf.skill_env, "data_dir", lambda _name: tmp_path / "data")
    client = FakeClova()
    result = run(audio, tmp_path, client)
    converted = tmp_path / "data" / "upload" / f"{tf._hash(audio)[:16]}.m4a"
    assert abs(tf.audio_duration(audio) - 6) < 0.5
    assert result["status"] == "통과" and result["method"] == "clova (webm→m4a)"
    assert len(client.uploads) == 1 and client.uploads[0].endswith(".m4a")
    assert audio.is_file() and not converted.exists()


def test_accepted_format_is_uploaded_without_conversion(tmp_path):
    audio = wav(tmp_path / "already.wav")
    path, method = tf._upload_audio(audio, "unused", tf.audio_duration(audio))
    assert path == audio and method == "clova"


def test_duration_mismatch_stops_before_upload(tmp_path, monkeypatch):
    audio = webm(tmp_path / "wrong-length.webm")
    monkeypatch.setattr(tf.skill_env, "data_dir", lambda _name: tmp_path / "data")
    durations = iter([6, 10])
    monkeypatch.setattr(tf, "audio_duration", lambda _path: next(durations))
    client = FakeClova()
    with pytest.raises(ValueError, match="2초 넘게 달라요.*올리지 않았어요"):
        run(audio, tmp_path, client)
    assert not client.uploads


def test_upload_rejection_message_is_propagated_without_polling(tmp_path):
    audio = wav(tmp_path / "rejected.wav")
    class Rejected(FakeClova):
        def upload(self, path):
            self.uploads.append(Path(path).name)
            raise RuntimeError("지원하지 않는 파일 형식입니다. 지원 형식: .m4a, .mp3, .aac, .amr, .wav")
    client = Rejected()
    with pytest.raises(RuntimeError, match="지원하지 않는 파일 형식입니다"):
        run(audio, tmp_path, client)
    assert len(client.uploads) == 1


def test_account_selection_skips_short_quota_for_next_account(tmp_path, monkeypatch):
    audio = wav(tmp_path / "meeting.wav", seconds=20)
    clients = {1: FakeClova(left=0.1), 2: FakeClova(left=40)}
    monkeypatch.setattr(tf, "_accounts", lambda: [1, 2])
    monkeypatch.setattr(tf, "_client", lambda account=1: clients[account])
    result = tf.transcribe(audio, state_path=tmp_path / "notes.json", poll_seconds=0)
    saved = json.loads((tmp_path / "notes.json").read_text(encoding="utf-8"))[tf._hash(audio)]
    assert result["status"] == "통과" and saved["account"] == 2
    assert not clients[1].uploads and len(clients[2].uploads) == 1


def test_saved_account_is_reopened_for_resume(tmp_path, monkeypatch):
    audio = wav(tmp_path / "meeting.wav")
    digest = tf._hash(audio)
    ledger = tmp_path / "notes.json"
    ledger.write_text(json.dumps({digest: {"note_id": "note-123", "account": 2}}), encoding="utf-8")
    used = []
    client = FakeClova()
    monkeypatch.setattr(tf, "_client", lambda account=1: used.append(account) or client)
    result = tf.transcribe(audio, state_path=ledger, poll_seconds=0)
    assert result["status"] == "통과" and used == [2] and not client.uploads


def test_legacy_note_id_is_searched_and_upgraded_without_upload(tmp_path, monkeypatch):
    audio = wav(tmp_path / "meeting.wav")
    digest = tf._hash(audio)
    ledger = tmp_path / "notes.json"
    ledger.write_text(json.dumps({digest: "note-123"}), encoding="utf-8")
    clients = {1: FakeClova(), 2: FakeClova()}
    monkeypatch.setattr(tf, "_accounts", lambda: [1, 2])
    monkeypatch.setattr(tf, "_client", lambda account=1: clients[account])
    tf.transcribe(audio, state_path=ledger, poll_seconds=0)
    saved = json.loads(ledger.read_text(encoding="utf-8"))[digest]
    assert saved == {"note_id": "note-123", "account": 1}
    assert not clients[1].uploads and not clients[2].uploads


def test_existing_note_does_not_convert_webm_and_deletes_leftover_even_when_unconfirmed(tmp_path, monkeypatch):
    audio = webm(tmp_path / "meeting.webm", seconds=90)
    digest = tf._hash(audio)
    data = tmp_path / "data"
    monkeypatch.setattr(tf.skill_env, "data_dir", lambda _name: data)
    leftover = data / "upload" / f"{digest[:16]}.m4a"
    leftover.parent.mkdir(parents=True)
    leftover.write_bytes(b"converted copy")
    ledger = tmp_path / "notes.json"
    ledger.write_text(json.dumps({digest: "note-123"}), encoding="utf-8")
    client = FakeClova(blocks=[{"start": 10000, "text": "?"}])
    result = tf.transcribe(audio, state_path=ledger, client=client, poll_seconds=0)
    assert result["status"] == "확인 필요" and not leftover.exists()
    assert not client.uploads and audio.is_file()


def test_collect_module_reads_account_settings_when_called_alone(monkeypatch):
    """따로 불릴 때도 계정 목록·자동 로그인 값을 읽어야 한다(안 읽으면 1번 계정만 씀)."""
    import skill_env
    asked = []
    monkeypatch.setattr(skill_env, "load_env", lambda *a, skill=None, **k: asked.append(skill))
    tf._collect_module()
    assert "personal-knowledge-inbox" in asked
