"""Send an explicitly approved teacher-only reflection memo and one lesson guide to Gemini."""
from __future__ import annotations

import base64
import json
import re
import struct
import urllib.error
import urllib.request

from skill_env import env_values

DEFAULT_MODEL = "gemini-3.8-flash"
MAX_AUDIO_SECONDS = 180
MAX_AUDIO_BYTES = 6 * 1024 * 1024
MAX_GUIDE_BYTES = 6 * 1024 * 1024
MAX_INBOUND_BYTES = 9_000_000
MAX_GEMINI_BODY_BYTES = 18_000_000  # Audio endpoint documents a 20 MB total request limit.
KEY_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]{1,160}$")
MODEL_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,100}$")


class LessonAnalysisError(RuntimeError):
    """A safe, user-facing error with no request body or secret attached."""


PROMPT = """교사가 혼자 남긴 수업 복기 음성과 첨부된 해당 차시 지도서 쪽을 바탕으로 수업을 분석해 주세요.
학생 개인을 추정하거나 식별하지 말고, 학생에 관한 구체적인 말·이름·개인정보는 답변에 인용하지 마세요.
다음 순서로 짧고 실용적으로 작성해 주세요.
1. 지도서 목표와 복기 내용의 연결
2. 유지할 점 2~3개
3. 다음 수업에서 바꿔 볼 점 2~3개
4. 다음 차시 준비 메모
지도서에 없는 제안은 '제안'으로 표시하고, 확인되지 않은 사실은 만들지 마세요."""


def _env() -> dict[str, str]:
    """Use the shared NotebookLM Gemini key setting without exposing its value."""
    # This order matches the existing util-notebooklm Gemini setup while accepting a
    # teacherlesson-assistant-scoped key as well.
    values = env_values("util-notebooklm")
    values.update({key: value for key, value in env_values("teacherlesson-assistant").items()
                   if key not in values or not values[key]})
    return values


def _api_key(values: dict[str, str]) -> str:
    for name in ("GEMINI_API_KEY", "GEMINI_API_KEY_FROM_VAULT_NOTE"):
        value = str(values.get(name) or "").strip()
        if value:
            return value
    raise LessonAnalysisError("중앙 환경 설정에서 Gemini API 키를 찾지 못했어요.")


def _validate_audio(data: bytes) -> None:
    if len(data) > MAX_AUDIO_BYTES:
        raise LessonAnalysisError("복기 음성이 너무 커요. 3분 이내로 다시 녹음해 주세요.")
    if len(data) < 46 or data[:4] != b"RIFF" or data[8:12] != b"WAVE" or data[12:16] != b"fmt ":
        raise LessonAnalysisError("교사 복기 음성을 WAV로 읽지 못했어요. 다시 녹음해 주세요.")
    try:
        audio_format, channels = struct.unpack_from("<HH", data, 20)
        sample_rate, byte_rate = struct.unpack_from("<II", data, 24)
        block_align, bits = struct.unpack_from("<HH", data, 32)
        if data[36:40] != b"data":
            raise ValueError
        sample_bytes = struct.unpack_from("<I", data, 40)[0]
    except (struct.error, ValueError):
        raise LessonAnalysisError("복기 음성 형식이 올바르지 않아요. 다시 녹음해 주세요.") from None
    if (audio_format, channels, sample_rate, byte_rate, block_align, bits) != (1, 1, 16000, 32000, 2, 16):
        raise LessonAnalysisError("복기 음성을 WAV로 읽지 못했어요. 다시 녹음해 주세요.")
    if sample_bytes != len(data) - 44 or sample_bytes <= 0:
        raise LessonAnalysisError("복기 음성 데이터가 완전하지 않아요. 다시 녹음해 주세요.")
    if sample_bytes / byte_rate > MAX_AUDIO_SECONDS:
        raise LessonAnalysisError("복기 음성은 3분 이내로 녹음해 주세요.")


def _lesson_pdf(record_key: str) -> bytes:
    import supabase_schedule
    return supabase_schedule.pdf_for_lesson(record_key)


def _safe_gemini_error(status: int) -> str:
    if status in (401, 403):
        return "Gemini 인증이 되지 않았어요. 중앙 환경의 Gemini 키를 확인해 주세요."
    if status == 429:
        return "Gemini 사용량이 잠시 많아요. 잠시 뒤 다시 시도해 주세요."
    if status in (400, 413):
        return "지도서 쪽이나 복기 음성 형식을 처리하지 못했어요. 차시 자료와 녹음을 확인해 주세요."
    if status >= 500:
        return "Gemini 서비스가 잠시 응답하지 않아요. 잠시 뒤 다시 시도해 주세요."
    return f"Gemini 요청을 처리하지 못했어요 (HTTP {status})."


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Do not forward the API key if the configured endpoint redirects."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def analyze(body: dict, *, env: dict[str, str] | None = None, pdf_loader=None,
            requester=None, timeout: int = 150) -> dict:
    """Analyze a teacher-only WAV memo and the selected lesson pages in memory only."""
    if not isinstance(body, dict):
        raise LessonAnalysisError("요청 형식이 올바르지 않아요.")
    if body.get("teacher_only_confirmed") is not True:
        raise LessonAnalysisError("학생 음성·이름·개인정보가 없는 교사 전용 복기 음성만 보낼 수 있어요.")
    record_key = str(body.get("record_key") or "").strip()
    if not KEY_PATTERN.fullmatch(record_key):
        raise LessonAnalysisError("분석할 차시를 다시 선택해 주세요.")

    encoded = body.get("audio_base64")
    max_encoded = ((MAX_AUDIO_BYTES + 2) // 3) * 4
    if not isinstance(encoded, str) or not encoded or len(encoded) > max_encoded:
        raise LessonAnalysisError("복기 음성이 없거나 너무 커요.")
    if body.get("audio_mime") != "audio/wav":
        raise LessonAnalysisError("복기 음성은 WAV 형식이어야 해요.")
    try:
        audio = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError):
        raise LessonAnalysisError("복기 음성을 읽지 못했어요. 다시 녹음해 주세요.") from None
    _validate_audio(audio)

    values = env if env is not None else _env()
    key = _api_key(values)
    model = str(values.get("GEMINI_MODEL") or DEFAULT_MODEL).strip()
    if not MODEL_PATTERN.fullmatch(model):
        raise LessonAnalysisError("Gemini 모델 설정을 확인해 주세요.")
    try:
        pdf = (pdf_loader or _lesson_pdf)(record_key)
    except (FileNotFoundError, OSError, ValueError, RuntimeError):
        raise LessonAnalysisError("이 차시의 지도서 PDF를 찾지 못했어요.") from None
    if not isinstance(pdf, bytes) or not pdf.startswith(b"%PDF-"):
        raise LessonAnalysisError("이 차시의 지도서 PDF를 읽지 못했어요.")
    if len(pdf) > MAX_GUIDE_BYTES:
        raise LessonAnalysisError("차시 지도서 범위가 커요. 진도표의 해당 차시 쪽수를 확인해 주세요.")

    payload = {
        "contents": [{"role": "user", "parts": [
            {"text": PROMPT},
            {"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(audio).decode("ascii")}},
            {"inlineData": {"mimeType": "application/pdf", "data": base64.b64encode(pdf).decode("ascii")}},
        ]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1800},
    }
    request_body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(request_body) > MAX_GEMINI_BODY_BYTES:
        raise LessonAnalysisError("자료가 커서 한 번에 보낼 수 없어요. 지도서의 해당 차시 쪽수를 확인해 주세요.")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    request = urllib.request.Request(url, data=request_body, method="POST", headers={
        "Accept": "application/json", "Content-Type": "application/json", "x-goog-api-key": key,
    })
    try:
        if requester is None:
            response = urllib.request.build_opener(_NoRedirect()).open(request, timeout=timeout)
        else:
            response = requester(request, timeout=timeout)
        try:
            result = json.loads(response.read(2_000_000).decode("utf-8"))
        finally:
            close = getattr(response, "close", None)
            if close:
                close()
    except urllib.error.HTTPError as exc:
        raise LessonAnalysisError(_safe_gemini_error(exc.code)) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise LessonAnalysisError("Gemini에 연결하지 못했어요. 인터넷 연결을 확인해 주세요.") from None
    except (UnicodeError, json.JSONDecodeError):
        raise LessonAnalysisError("Gemini 응답을 읽지 못했어요. 잠시 뒤 다시 시도해 주세요.") from None

    candidates = result.get("candidates") if isinstance(result, dict) else None
    first = candidates[0] if isinstance(candidates, list) and candidates else None
    content = first.get("content") if isinstance(first, dict) else None
    parts = content.get("parts", []) if isinstance(content, dict) else []
    answer = "\n".join(str(part.get("text") or "") for part in parts if isinstance(part, dict)).strip()
    if not answer:
        raise LessonAnalysisError("Gemini가 분석 결과를 돌려주지 않았어요. 잠시 뒤 다시 시도해 주세요.")
    return {"status": "success", "analysis": answer[:40_000], "model": model}
