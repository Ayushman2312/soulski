"""Test the Gemini key and models: python manage.py gemini_check

Prints every try with Google's own error message, so you can see whether a problem is
"model overloaded" (503, Google is busy), quota/billing (429), or a bad key (400/403)."""
import time

from django.conf import settings
from django.core.management.base import BaseCommand

from chatbot import gemini

HINTS = {
    400: "Bad request or invalid API key. Check GEMINI_API_KEY.",
    403: "Key refused. The Generative Language API may be off for this project, or the key is restricted.",
    404: "Model name not found. Check GEMINI_MODEL / GEMINI_FALLBACK_MODEL.",
    429: "Quota used up or billing not active (free-tier limits). Check billing in Google AI Studio.",
    503: "Google's model is overloaded. Not your key; it clears by itself. Barfi now retries and uses the backup model.",
}


class Command(BaseCommand):
    help = "Send a tiny test question to Gemini and show what Google answers."

    def handle(self, *args, **opts):
        if not gemini.enabled():
            self.stderr.write("GEMINI_API_KEY is not set in .env, so Barfi isn't using Gemini.")
            return
        key = settings.GEMINI_API_KEY
        self.stdout.write(f"Key: {key[:6]}...{key[-4:]}  Models: {', '.join(gemini.models())}")
        body = {"contents": [{"role": "user", "parts": [{"text": "Reply with the single word: ready"}]}],
                "generationConfig": {"maxOutputTokens": 50}}
        start = time.monotonic()
        text, tries = gemini.generate(body, deadline=time.monotonic() + 30)
        for model, status, err in tries:
            line = f"  {model}: {status or 'no connection'}"
            if err:
                line += f"  {err.strip()[:300]}"
            self.stdout.write(line)
            if status in HINTS:
                self.stdout.write(f"    -> {HINTS[status]}")
        if text:
            self.stdout.write(self.style.SUCCESS(f"OK in {time.monotonic() - start:.1f}s: {text!r}"))
        else:
            self.stdout.write(self.style.ERROR("No answer from Gemini."))
