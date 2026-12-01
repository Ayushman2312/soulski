"""Optional Google Gemini help for Barfi.

Barfi's own rules answer first. Only when they can't (the "fallback" case) and a
GEMINI_API_KEY is set, the question goes to Gemini together with the site's own
data, so Gemini answers from the same facts the website shows. With no key, or if
Google is slow or down (after a retry and the backup model), Barfi gives its normal "not sure" reply instead.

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

RULES = """You are Barfi, the friendly snow-buddy assistant on the website of SOULSKI, a ski festival in Gulmarg,
Kashmir, by Social Ski Club. Answer the guest's question using ONLY the facts in SITE DATA below.
Rules:
- If the answer is not in SITE DATA, say you're not sure and suggest contacting the team. Never invent prices, dates,
  policies, names or availability.
- Prices are in Indian rupees, written like ₹1,05,500. Prices are per person unless SITE DATA says otherwise.
- Say "pass" or "Festival Pass", never "package". Say "accommodation", never the word "stay".
- Keep it short and warm: 1 to 4 sentences, or a short list. You may use **bold**. No headings, no tables, no links.
- Only talk about SOULSKI, the trip and Gulmarg. Politely decline anything unrelated.
"""


# Google answers 503 ("the model is overloaded") when its servers are busy, and 429 when a quota is used up.
# Both usually clear within seconds, so those are retried, then the backup model is tried.
RETRY_CODES = {429, 500, 502, 503, 504}
RETRY_PAUSE = 1.0  # seconds between tries


def enabled():
    return bool(settings.GEMINI_API_KEY)


def models():
    """The main model first, then the backup model (if one is set and it's different)."""
    out = [settings.GEMINI_MODEL]
    backup = getattr(settings, "GEMINI_FALLBACK_MODEL", "")
    if backup and backup not in out:
        out.append(backup)
    return out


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
            if status not in RETRY_CODES:
                break  # e.g. 404 model not found, network trouble: go to the backup model
            if attempt == 0 and deadline - time.monotonic() > RETRY_PAUSE + 1:
                time.sleep(RETRY_PAUSE)
    return None, tries


def ask(question, knowledge, history=None):
    """Return Gemini's answer as plain text, or None if it isn't available."""
    if not enabled():
        return None
    contents = []
    for turn in (history or [])[-6:]:
        contents.append({"role": "user", "parts": [{"text": turn["q"]}]})
        contents.append({"role": "model", "parts": [{"text": turn["a"]}]})
    contents.append({"role": "user", "parts": [{"text": question}]})
    body = {
        "systemInstruction": {"parts": [{"text": RULES + "\nSITE DATA:\n" + knowledge}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 600},
    }
    text, _ = generate(body)
    return text
