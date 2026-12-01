"""Google Gemini answers for Barfi (the backup to OpenAI, see chatbot/ai.py for the order and the rules).

Uses the Gemini REST API directly (no extra package to install).
"""
import json
import logging
import time
import urllib.error
import urllib.request

from django.conf import settings

log = logging.getLogger(__name__)

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

# 429 (quota) and 5xx hiccups usually clear within seconds, so those get one retry on the same model.
# 503 ("this model is experiencing high demand") is different: Google takes several seconds to send it and the model
# stays busy for minutes, so a 503 goes straight to the backup model and the busy model is skipped for BUSY_SECONDS.
RETRY_CODES = {429, 500, 502, 504}
BUSY = 503
RETRY_PAUSE = 1.0  # seconds between tries
BUSY_SECONDS = 120
_busy_until = {}  # model name -> time.monotonic() when it may be tried first again (per gunicorn worker)


def enabled():
    return bool(settings.GEMINI_API_KEY)


def models():
    """The main model first, then the backup model (if one is set and it's different).
    A model that recently answered 503 moves to the back of the line."""
    out = [settings.GEMINI_MODEL]
    backup = getattr(settings, "GEMINI_FALLBACK_MODEL", "")
    if backup and backup not in out:
        out.append(backup)
    now = time.monotonic()
    return sorted(out, key=lambda m: _busy_until.get(m, 0) > now)  # stable: keeps order otherwise


def _post(model, body, timeout):
    """One call to Gemini. Returns (data, status, error_text)."""
    req = urllib.request.Request(
        URL.format(model=model),
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": settings.GEMINI_API_KEY},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read()), r.status, ""
    except urllib.error.HTTPError as e:
        return None, e.code, e.read()[:500].decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        return None, None, str(e)


def _text(data):
    try:
        parts = data["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError, TypeError):
        return None
    return "".join(p.get("text", "") for p in parts if not p.get("thought")).strip() or None


def generate(body, deadline=None):
    """Send body to Gemini, retrying busy errors and falling back to the backup model.

    Returns (text, log) where log lists every try as (model, status, error_text)."""
    deadline = deadline or time.monotonic() + settings.GEMINI_TIMEOUT
    tries = []
    for model in models():
        for attempt in range(2):  # each model gets one retry
            left = deadline - time.monotonic()
            if left < 1:
                return None, tries
            data, status, err = _post(model, body, left)
            tries.append((model, status, err))
            if data is not None:
                text = _text(data)
                if text:
                    return text, tries
                log.warning("Gemini %s gave no answer: %s", model, str(data)[:300])
                break  # empty or blocked answer: try the backup model
            log.warning("Gemini %s error %s: %s", model, status, err[:300])
            if status in (400, 401, 403):
                return None, tries  # bad key, billing or request: another try won't help
            if status == BUSY:
                _busy_until[model] = time.monotonic() + BUSY_SECONDS
                break  # overloaded model: go straight to the backup model
            if status not in RETRY_CODES:
                break  # e.g. 404 model not found, network trouble: go to the backup model
            if attempt == 0 and deadline - time.monotonic() > RETRY_PAUSE + 1:
                time.sleep(RETRY_PAUSE)
    return None, tries


def chat(system, turns, question, deadline):
    """system: the rules + site data. turns: earlier [{"q", "a"}] of this chat. Returns (text, model)."""
    contents = []
    for t in turns:
        contents.append({"role": "user", "parts": [{"text": t["q"]}]})
        contents.append({"role": "model", "parts": [{"text": t["a"]}]})
    contents.append({"role": "user", "parts": [{"text": question}]})
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1500},
    }
    text, tries = generate(body, deadline)
    return text, (tries[-1][0] if text and tries else None)
