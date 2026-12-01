"""대화를 읽고 짧은 제목을 제안한다 — Google AI Studio 무료 키(Gemini flash) (ISSUE-037).

- 키: 중앙 .env 의 UTIL_CHROME_PROFILES__GEMINI_API_KEY → GEMINI_API_KEY → GEMINI_API_KEY_FROM_VAULT_NOTE
  (util-notebooklm 과 같은 키를 함께 쓴다).
- 무료 등급은 보낸 글을 구글이 서비스 개선에 쓸 수 있다. 그래서
  ① 매니저에서 '요약 허용'을 켠 그룹만 보내고(기본 꺼짐) ② 보내기 전 이메일·전화번호·주민번호 꼴을 가리고
  ③ 최근 메시지 몇 개만 MAX_CHARS 까지 줄여 보낸다. 받은 제목은 제안일 뿐, 사람이 확인하고 바꾼다.
- 추가 설치 없이 표준 라이브러리(urllib)로 REST 를 부른다.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

KEY_NAMES = ("UTIL_CHROME_PROFILES__GEMINI_API_KEY", "GEMINI_API_KEY", "GEMINI_API_KEY_FROM_VAULT_NOTE")
MODELS = ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-flash-latest", "gemini-3.5-flash-lite"]   # util-notebooklm 과 같은 순서
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MAX_CHARS = 2000
MAX_MESSAGES = 6
MAX_TITLE = 40

_MASKS = [
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[이메일]"),
    (re.compile(r"\b\d{6}\s*-\s*[1-4]\d{6}\b"), "[주민번호]"),
    (re.compile(r"(?<!\d)(?:\+?82[-\s]?)?0\d{1,2}[-\s.]?\d{3,4}[-\s.]?\d{4}(?!\d)"), "[전화번호]"),
]


def api_key(env: dict | None = None) -> str | None:
    env = os.environ if env is None else env
    return next((env[name] for name in KEY_NAMES if env.get(name)), None)


def mask(text: str) -> str:
    for pattern, repl in _MASKS:
        text = pattern.sub(repl, text)
    return text


def conversation_excerpt(messages: list[dict]) -> str:
    """최근 메시지 몇 개를 '나:'/'Claude:' 줄로, 가린 뒤 MAX_CHARS 까지(뒤쪽 = 최근 것을 남김)."""
    lines = []
    for m in messages[-MAX_MESSAGES:]:
        text = " ".join(str(m.get("text") or "").split())
        if text:
            lines.append(f"{'나' if m.get('who') == '나' else 'Claude'}: {text}")
    return mask("\n".join(lines))[-MAX_CHARS:]


def build_prompt(excerpt: str) -> str:
    return ("아래는 Claude 와 나눈 대화의 마지막 부분이다. 이 대화의 주제를 나타내는 한국어 제목을 하나 지어라.\n"
            "규칙: 20자 안쪽, 따옴표·마침표·설명 없이 제목만 한 줄로. 작업 번호(T19 등)가 있으면 맨 앞에 둔다.\n\n"
            f"---\n{excerpt}\n---")


def clean_title(text: str) -> str:
    line = next((ln.strip() for ln in (text or "").splitlines() if ln.strip()), "")
    line = re.sub(r"^(제목\s*[:：]\s*)", "", line)
    line = line.strip(" \"'“”‘’`*#.")
    return line[:MAX_TITLE].strip()


def _call(model: str, key: str, prompt: str, timeout: float) -> str:
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                       "generationConfig": {"temperature": 0.3}}).encode("utf-8")
    req = urllib.request.Request(ENDPOINT.format(model=model), data=body, method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
    return "".join(str(p.get("text") or "") for p in parts if not p.get("thought"))


def suggest_title(messages: list[dict], key: str | None = None, timeout: float = 12.0,
                  call=_call) -> tuple[str | None, str]:
    """(제안 제목 또는 None, 안 된 까닭). 붐비거나(429·503) 모델이 없으면(404) 다음 모델로."""
    key = key or api_key()
    if not key:
        return None, "Gemini API 키가 중앙 .env 에 없음(GEMINI_API_KEY)"
    excerpt = conversation_excerpt(messages)
    if not excerpt:
        return None, "읽은 대화 내용이 없음"
    prompt = build_prompt(excerpt)
    reason = ""
    for model in MODELS:
        try:
            title = clean_title(call(model, key, prompt, timeout))
        except urllib.error.HTTPError as exc:
            reason = f"Gemini 오류 {exc.code}"
            if exc.code in (404, 429, 500, 503):
                continue
            return None, reason
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            return None, f"Gemini 연결 실패({type(exc).__name__})"
        if title:
            return title, ""
        reason = "빈 답"
    return None, reason or "Gemini 가 제목을 주지 않음"
