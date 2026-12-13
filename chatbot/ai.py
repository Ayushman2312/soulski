"""Barfi's AI answers: OpenAI first, Google Gemini as the backup (order set by AI_PROVIDERS in .env).

The AI gets the website's own data (Barfi.knowledge()) plus the chat so far, so it can answer follow-ups
("and for 2 people?", "what about the single room?"). Every answer is checked before the guest sees it:
  * every rupee amount must be one the website shows (or that amount times the number of guests),
  * no words the client has banned ("stay", "package", "hotel" for the accommodation, time promises, places left).
An answer that fails is sent back once to be rewritten; if it still fails, the next provider is asked, and if
nothing passes Barfi gives its normal reply instead. So a wrong price never reaches the guest.
"""
import logging
import re
import time

from django.conf import settings

from . import gemini, openai_api

log = logging.getLogger(__name__)

PROVIDERS = {"openai": openai_api, "gemini": gemini}
HISTORY_TURNS = 8  # earlier question/answer pairs sent with each question

RULES = """You are Barfi, the snow-buddy assistant on the website of SOULSKI, a ski festival in Gulmarg, Kashmir, by
Social Ski Club. You help guests in the website's chat like a professional, friendly festival concierge.

HOW TO ANSWER:
1. First work out what the guest actually wants to know or do, even when the message is short, misspelt, in Hinglish,
   or follows on from earlier messages. The conversation so far comes before the new message: follow-ups like
   "and for 2 people?", "what about the single room?", "is that per person?" or "week 2?" refer to what was just said.
2. Answer exactly that, directly, in your first sentence. Then add only the details that help them decide or act.
   Don't list everything you know, and don't repeat what you already told them unless they ask.
3. If they ask for a list (inclusions, activities, what to pack, prices), give just that list, one item per line.
4. If the question could mean two different things, answer the more likely one, or ask one short question to clarify.
5. If they want to do something (book, pay, change or cancel a booking, ask for a group deal), say the next step.
6. Be warm but professional and to the point: no filler like "Great question!", no over-selling.
7. Reply in English, or in simple Hindi/Hinglish if the guest writes that way.

ACCURACY (most important):
- Answer ONLY from SITE DATA below. Every price, date, time, inclusion, policy, name and number must come from SITE DATA,
  written exactly as it is there. Never guess, round, estimate or invent.
- If SITE DATA doesn't answer the question, say you're not sure and suggest they speak to our team, giving the
  WhatsApp number or email from SITE DATA.
- Prices are in Indian rupees with Indian digit grouping, like ₹1,05,500. Prices are per person unless SITE DATA says
  "per room". Always say whether a price is per person or per room, per night or for the 6 nights.
- The only sum you may work out is a group total: a per-person price from SITE DATA times the number of guests. Show the
  per-person price too. Never apply a discount that SITE DATA doesn't state.
- There are three festival passes: Platinum, Gold and Silver. Each has its own inclusions; accommodation with breakfast
  and dinner is included in every pass. Never quote a room price.
- Never promise a reply or confirmation time. Never say how many places are left.

WORDING (use the website's own words):
- Say "Platinum Pass", "Gold Pass", "Silver Pass", "festival pass" or "pass". Never "package", "plan", "ticket" or "tier".
- Say "accommodation". Never use the word "stay" in any form ("stay", "stays", "staying", "stayed").
- Never call Grand Mumtaz Resorts Gulmarg a "hotel": say "partner accommodation" or its name.
- Say "twin sharing" and "single room", "per room, per night", "Pre-sale", "Booking ID", "speak to our team".
- Use names exactly as SITE DATA writes them (e.g. "Kashmiri Sufi Night", "Après Ski Party", "Premium Executive Room").

STYLE: short: 1 to 4 sentences, or a short intro line plus a list with each item on its own line starting with "- ".
You may use **bold** for key facts like prices. No headings, no tables, no web addresses, no emojis except ❄.
Only talk about SOULSKI, the trip and Gulmarg; politely decline anything else.

BUTTONS: if a page would help the guest take the next step, end with one last line "LINKS:" and up to 2 of these
words, comma-separated: book, accommodation, week, activities, faq, contact. Example: "LINKS: book, accommodation".
"""

# The words the AI may put on its LINKS line, and the page button each one becomes.
LINK_PAGES = {
    "book": ("Start my booking", "bookings:builder"),
    "accommodation": ("See the accommodation", "catalog:stay"),
    "week": ("See the week", "catalog:week"),
    "activities": ("See the activities", "catalog:activities"),
    "faq": ("Read the FAQs", "core:faq"),
    "contact": ("Speak to our team", "core:contact"),
}
LINKS_LINE = re.compile(r"\n?\s*\**links?\**\s*:\s*([a-z ,]+)\s*$", re.I)


def split_links(answer):
    """Take the LINKS line off the answer. Returns (answer, [(label, url name), ...])."""
    m = LINKS_LINE.search(answer or "")
    if not m:
        return answer, []
    pages = []
    for w in m.group(1).lower().replace(" and ", ",").split(","):
        page = LINK_PAGES.get(w.strip())
        if page and page not in pages:
            pages.append(page)
    return answer[:m.start()].rstrip(), pages[:2]

# (pattern, what to tell the model when it's broken). Checked on the answer in lower case.
BANNED = [
    (r"\bstay(s|ed|ing)?\b", 'Never use the word "stay" in any form; say "accommodation" or reword.'),
    (r"\bpackages?\b", 'Never say "package"; say "festival pass" or "pass".'),
    (r"\bhotels?\b", 'Never call the accommodation a "hotel"; say "partner accommodation" or "Grand Mumtaz Resorts Gulmarg".'),
    (r"\b24\s*(hours?|hrs?|h)\b|\bwithin (a|one) day\b|\bwithin \d+ (hours?|days?)\b",
     "Never promise a reply or confirmation time."),
    (r"\b(places?|spots?|seats?|slots?)\s+(are\s+)?(left|remaining)\b|\bonly \d+ (places?|spots?|seats?)\b",
     "Never say how many places are left."),
    (r"comfort pass|97,000", "Use only the passes and prices in SITE DATA."),
]
# Website wording that legitimately contains a banned word (the pass inclusions and the packing list say "Hotel").
ALLOWED_PHRASES = ["from hotel to ski slope", "from the hotel to the ski slope", "slippers for the hotel", "guests staying outside", "between their hotel and"]

MONEY = re.compile(r"(?:₹|\brs\.?\s?|\binr\s?)\s*(\d[\d,]*)(?:\s*(?:–|-|to)\s*(?:₹\s*)?(\d[\d,]*))?", re.I)
MAX_GUESTS = 10


def amounts(text):
    """Every rupee amount written in text (both ends of a range like ₹600–700)."""
    out = set()
    for m in MONEY.finditer(text or ""):
        for g in m.groups():
            if g:
                try:
                    out.add(int(g.replace(",", "")))
                except ValueError:
                    pass
    return out


def check(answer, knowledge):
    """What's wrong with an answer, as a list of instructions for the rewrite (empty list: it's fine)."""
    low = split_links(answer or "")[0].lower()
    for phrase in ALLOWED_PHRASES:
        low = low.replace(phrase, "")
    problems = [why for pattern, why in BANNED if re.search(pattern, low)]
    known = amounts(knowledge)
    allowed = {a * n for a in known for n in range(1, MAX_GUESTS + 1)}
    wrong = sorted(a for a in amounts(answer) if a not in allowed)
    if wrong:
        problems.append("These amounts are not in SITE DATA: " + ", ".join(f"₹{a:,}" for a in wrong)
                        + ". Use only prices exactly as SITE DATA writes them (or a per-person price times the number of guests).")
    return problems


def providers():
    out = []
    for name in [p.strip().lower() for p in settings.AI_PROVIDERS.split(",") if p.strip()]:
        mod = PROVIDERS.get(name)
        if mod and mod.enabled() and mod not in out:
            out.append(mod)
    return out


def enabled():
    return bool(providers())


def used_today():
    from django.utils import timezone

    from .models import ChatLog

    # a range from local midnight, not created_at__date: on MySQL that needs the time zone tables, and without them
    # it matched nothing, so the daily limit never kicked in
    midnight = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    return ChatLog.objects.filter(intent="ai", created_at__gte=midnight).count()


def allowed():
    """An AI has a key and today's limit (AI_DAILY_LIMIT answers, 0 = no limit) isn't reached. Over the limit, Barfi
    answers with its own rules until midnight, so a flood of messages (or a bot) can't run up the bill."""
    if not enabled():
        return False
    limit = settings.AI_DAILY_LIMIT
    if limit and used_today() >= limit:
        log.warning("Barfi AI daily limit (%s) reached: rules only until midnight", limit)
        return False
    return True


def ask(question, knowledge, history=None):
    """Return (answer, source) or (None, None). source is e.g. "openai:gpt-5.4-mini" for the chat log."""
    found = providers()
    if not found:
        return None, None
    system = RULES + "\nSITE DATA:\n" + knowledge
    turns = [{"q": t["q"], "a": t["a"]} for t in (history or [])[-HISTORY_TURNS:] if t.get("q") and t.get("a")]
    deadline = time.monotonic() + settings.AI_TIMEOUT
    for mod in found:
        name = mod.__name__.rsplit(".", 1)[-1].replace("_api", "")
        text, model = mod.chat(system, turns, question, deadline)
        if not text:
            continue
        problems = check(text, knowledge)
        if not problems:
            return text, f"{name}:{model}"
        log.warning("Barfi AI (%s) answer failed the checks: %s | %s", model, problems, text[:300])
        fix = ("Rewrite your last answer so it follows the rules. Problems: " + " ".join(problems)
               + " Reply with the corrected answer only.")
        text2, model2 = mod.chat(system, turns + [{"q": question, "a": text}], fix, deadline)
        if text2 and not check(text2, knowledge):
            return text2, f"{name}:{model2}"
        log.warning("Barfi AI (%s) rewrite still failed: %s", model, text2 and check(text2, knowledge))
    return None, None
