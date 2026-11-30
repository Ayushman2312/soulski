"""Optional Google Gemini help for Barfi.

Barfi's own rules answer first. Only when they can't (the "fallback" case) and a
GEMINI_API_KEY is set, the question goes to Gemini together with the site's own
data, so Gemini answers from the same facts the website shows. With no key, or if
Google is slow or down, Barfi gives its normal "not sure" reply instead.

Uses the Gemini REST API directly (no extra package to install).
"""
import json
import logging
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


def enabled():
    return bool(settings.GEMINI_API_KEY)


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
    req = urllib.request.Request(
        URL.format(model=settings.GEMINI_MODEL),
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": settings.GEMINI_API_KEY},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=settings.GEMINI_TIMEOUT) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        log.warning("Gemini error %s: %s", e.code, e.read()[:300])
        return None
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        log.warning("Gemini unavailable: %s", e)
        return None
    try:
        parts = data["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError, TypeError):
        log.warning("Gemini gave no answer: %s", str(data)[:300])
        return None
    text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
    return text or None
