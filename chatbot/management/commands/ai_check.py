"""Test Barfi's AI end to end: python manage.py ai_check   (--list: the OpenAI models your key can use)

1. Sends a tiny test question to each AI that has a key and prints Google's / OpenAI's own answer or error.
2. Runs a short real chat through Barfi (a question, then a follow-up that only makes sense with the first one) and
   prints each answer, which AI gave it, and whether it passed the price and wording checks.
"""
import time

from django.conf import settings
from django.core.management.base import BaseCommand

from chatbot import ai, gemini, openai_api
from chatbot.engine import Barfi, blocks_text

HINTS = {
    400: "Bad request or invalid key.",
    401: "Key not accepted. Check the key in .env (no spaces or quotes).",
    403: "Key refused: the API may be off for this project, or the key is restricted.",
    404: "Model name not found. Run with --list and pick a model from the list.",
    429: "Quota/billing: for OpenAI add credit under Settings → Billing; 'insufficient_quota' means no credit left.",
    503: "The provider's model is overloaded right now (not your key). Barfi moves on to the backup.",
}

CHAT = ["How much is the Festival Pass with a Premium Room on twin sharing?", "And for 2 people?"]


class Command(BaseCommand):
    help = "Test the AI keys and run a short Barfi chat with a follow-up question."

    def add_arguments(self, parser):
        parser.add_argument("--list", action="store_true", help="List the OpenAI models this key can use.")

    def handle(self, *args, **opts):
        if opts["list"]:
            if not openai_api.enabled():
                self.stderr.write("OPENAI_API_KEY is not set in .env.")
                return
            names, err = openai_api.list_models()
            if err:
                self.stdout.write(self.style.ERROR(err))
            for n in names:
                self.stdout.write(f"  {n}")
            return

        self.stdout.write(f"AI_PROVIDERS={settings.AI_PROVIDERS}  AI_TIMEOUT={settings.AI_TIMEOUT}s")
        if not ai.providers():
            self.stderr.write("No AI key is set (OPENAI_API_KEY / GEMINI_API_KEY), so Barfi uses its rules only.")
            return

        # 1. each provider on its own
        ping = "Reply with the single word: ready"
        if openai_api.enabled():
            key = settings.OPENAI_API_KEY
            self.stdout.write(f"\nOpenAI  key {key[:7]}...{key[-4:]}  models: {', '.join(openai_api.models())}")
            start = time.monotonic()
            text, model, tries = openai_api.generate([{"role": "user", "content": ping}], time.monotonic() + 30)
            self._tries(tries)
            self._result(text, model, start)
        if gemini.enabled():
            key = settings.GEMINI_API_KEY
            self.stdout.write(f"\nGemini  key {key[:6]}...{key[-4:]}  models: {', '.join(gemini.models())}")
            start = time.monotonic()
            body = {"contents": [{"role": "user", "parts": [{"text": ping}]}], "generationConfig": {"maxOutputTokens": 200}}
            text, tries = gemini.generate(body, deadline=time.monotonic() + 30)
            self._tries(tries)
            self._result(text, tries[-1][0] if text and tries else None, start)

        # 2. a real chat with a follow-up (tests memory, site data and the answer checks)
        self.stdout.write("\nBarfi chat test:")
        ctx = {}
        for q in CHAT:
            start = time.monotonic()
            reply = Barfi(ctx=ctx).respond(q)
            ctx.update(reply.get("ctx") or {})
            answer = blocks_text(reply["blocks"])
            self.stdout.write(f"\n  Guest: {q}\n  Barfi ({reply['intent']}, {reply.get('matched') or '-'}, {time.monotonic() - start:.1f}s):")
            for line in answer.splitlines():
                self.stdout.write(f"    {line}")
            if reply["intent"] == "ai":
                problems = ai.check(answer, Barfi().knowledge())
                self.stdout.write(self.style.SUCCESS("    checks: OK") if not problems else self.style.ERROR(f"    checks: {problems}"))

    def _tries(self, tries):
        for model, status, err in tries:
            line = f"  {model}: {status or 'no connection'}"
            if err:
                line += f"  {err.strip()[:300]}"
            self.stdout.write(line)
            if status in HINTS:
                self.stdout.write(f"    -> {HINTS[status]}")

    def _result(self, text, model, start):
        if text:
            self.stdout.write(self.style.SUCCESS(f"  OK ({model}) in {time.monotonic() - start:.1f}s: {text!r}"))
        else:
            self.stdout.write(self.style.ERROR("  No answer."))
