"""OpenAI (ChatGPT) answers for Barfi, through the Chat Completions REST API (no extra package to install).

Settings (from .env): OPENAI_API_KEY, OPENAI_MODEL (a small model, e.g. gpt-5.4-mini), optional OPENAI_FALLBACK_MODEL,
OPENAI_REASONING_EFFORT (low by default: fast and cheap) and OPENAI_MAX_TOKENS.
"""
import json
import logging
import time
import urllib.error
import urllib.request

from django.conf import settings

log = logging.getLogger(__name__)

URL = "https://api.openai.com/v1/chat/completions"
RETRY_CODES = {429, 500, 502, 503, 504}
RETRY_PAUSE = 1.0
# Request options that only some models accept. If a model says no (400), the option is dropped and the call repeated.
OPTIONAL = ("reasoning_effort",)


def enabled():
    return bool(getattr(settings, "OPENAI_API_KEY", ""))


def models():
    out = [settings.OPENAI_MODEL]
    backup = getattr(settings, "OPENAI_FALLBACK_MODEL", "")
    if backup and backup not in out:
        out.append(backup)
    return [m for m in out if m]


def _post(url, body, timeout, method="POST"):
    """One call to OpenAI. Returns (data, status, error_text)."""
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read()), r.status, ""
    except urllib.error.HTTPError as e:
        return None, e.code, e.read()[:600].decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        return None, None, str(e)


def _text(data):
    try:
        msg = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        return None
    content = msg.get("content")
    if isinstance(content, list):  # some models send parts
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    return (content or "").strip() or None


def generate(messages, deadline):
    """Send the chat to OpenAI, retrying busy errors and falling back to the backup model.
    Returns (text, model, tries) where tries lists every call as (model, status, error_text)."""
    tries = []
    for model in models():
        body = {"model": model, "messages": messages, "max_completion_tokens": settings.OPENAI_MAX_TOKENS}
        if settings.OPENAI_REASONING_EFFORT:
            body["reasoning_effort"] = settings.OPENAI_REASONING_EFFORT
        attempt = 0
        while attempt < 2:
            left = deadline - time.monotonic()
            if left < 1:
                return None, None, tries
            data, status, err = _post(URL, body, left)
            tries.append((model, status, err))
            if data is not None:
                text = _text(data)
                if text:
                    return text, model, tries
                reason = (data.get("choices") or [{}])[0].get("finish_reason")
                log.warning("OpenAI %s gave no answer (finish_reason=%s)", model, reason)
                break  # empty answer: try the backup model
            log.warning("OpenAI %s error %s: %s", model, status, err[:300])
            dropped = [k for k in OPTIONAL if status == 400 and k in body and k in err]
            if dropped:  # this model doesn't take that option: ask again without it (doesn't count as a retry)
                for k in dropped:
                    body.pop(k)
                continue
            if status in (401, 403) or (status == 429 and "insufficient_quota" in err):
                return None, None, tries  # bad key, or no credit left on the account: another try won't help
            if status not in RETRY_CODES:
                break  # e.g. 404 unknown model: go to the backup model
            attempt += 1
            if attempt < 2 and deadline - time.monotonic() > RETRY_PAUSE + 1:
                time.sleep(RETRY_PAUSE)
    return None, None, tries


def chat(system, turns, question, deadline):
    """system: the rules + site data. turns: earlier [{"q", "a"}] of this chat. Returns (text, model)."""
    messages = [{"role": "system", "content": system}]
    for t in turns:
        messages.append({"role": "user", "content": t["q"]})
        messages.append({"role": "assistant", "content": t["a"]})
    messages.append({"role": "user", "content": question})
    text, model, _ = generate(messages, deadline)
    return text, model


def list_models(timeout=20):
    """Model ids this key can use. Returns (names, error_text)."""
    data, status, err = _post("https://api.openai.com/v1/models", None, timeout, method="GET")
    if data is None:
        return [], f"{status or 'no connection'}: {err}"
    return sorted(m.get("id", "") for m in data.get("data", [])), ""
