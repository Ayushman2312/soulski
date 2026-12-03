"""Barfi: a data-driven FAQ assistant.

It answers only from the site's own data (Festival, Package, Activity, Stay,
ItineraryDay, FAQ) so answers always match the website. Questions the rules can't
answer, follow-ups that lean on earlier messages ("and for 2 people?") and questions that mix
several things go to the AI (chatbot/ai.py: OpenAI, then Gemini as backup) with the same site data as its only
source and the chat so far. Every turn is kept in the session (ctx["history"]) so the AI remembers the chat.

Replies are a list of typed blocks the widget renders:
    text   {"text": "..."}                        (**bold** allowed)
    cards  {"items": [{title, subtitle, badge, price, meta[], image, url, cta}]}
    table  {"columns": [...], "rows": [[...], ...]}
    steps  {"items": [{"title", "text"}]}          (timelines, how-to)
    list   {"items": ["...", ...]}
    links  {"items": [{"label", "url"}]}
plus "suggestions": follow-up questions shown as chips.

The guest's preferred format is honoured: "compare"/"table" -> table,
"list" -> list, "short"/"quick" -> one line, "details"/"explain" -> full card.
"""
import difflib
import re
import unicodedata
from datetime import date

from django.templatetags.static import static
from django.urls import reverse

from catalog.models import FAQ, Activity, Festival, ItineraryDay, Package, PackingGroup, RoomType, Stay
from catalog.views import pass_with_rooms, rooms_with_prices
from core.dates import nice, span, spans

from . import ai

STOP = set("""a an the i im i'm me my we our you your is are am was be been do does did can could would should will
to of in on at for with and or but if so it its this that these those there here what whats which who whom how
about any some please pls tell know want need like get have has had just also too very really much many more
from by as up down out into than then them they their he she his her us let lets ok okay hey""".split())

WORD_NUM = {"one": 1, "first": 1, "two": 2, "second": 2, "three": 3, "third": 3, "four": 4, "fourth": 4,
            "five": 5, "fifth": 5, "six": 6, "sixth": 6, "seven": 7, "seventh": 7, "last": 7, "final": 7}

CATEGORY_WORDS = {
    "adventure": ["adventure", "adventures", "adventurous", "thrill", "action", "outdoor"],
    "wellness": ["wellness", "wellbeing", "relax", "relaxing", "relaxation", "healing", "calm", "rest"],
    "culture": ["culture", "cultural", "food", "local", "tradition", "traditional", "cuisine"],
    "music": ["music", "party", "parties", "nightlife", "dj", "concert", "lineup", "night"],
}
FMT_TABLE = {"table", "compare", "comparison", "vs", "versus", "difference", "differences", "side"}
FMT_LIST = {"list", "bullet", "bullets", "points", "all"}
FMT_SHORT = {"short", "brief", "quick", "quickly", "tldr", "summary", "summarise", "summarize", "oneline"}
FMT_LONG = {"detail", "details", "detailed", "explain", "elaborate", "everything", "full", "more"}
PRICE = {"price", "prices", "cost", "costs", "how much", "fee", "fees", "rate", "rates", "charge", "budget", "cheap", "cheapest", "expensive", "inr", "rupees", "rs",
         "kitna", "kitne", "kitni", "lagega", "lagenge", "paisa", "paise", "charges", "kharcha", "kharch"}

INTENT_WORDS = {
    "greet": ["hi", "hello", "hey", "hii", "salaam", "salam", "namaste", "good morning", "good evening", "yo", "hola"],
    "thanks": ["thanks", "thank you", "thx", "great", "awesome", "perfect", "cool", "nice"],
    "human": ["whatsapp", "call", "phone", "talk to", "speak to", "human", "person", "agent", "team", "contact", "email", "number", "reach you"],
    "book": ["book", "booking", "reserve", "reservation", "sign up", "register", "how to book", "pay", "payment", "deposit"],
    "packages": ["package", "packages", "plan", "plans", "tier", "tiers", "option", "options", "pass", "passes", "ticket", "tickets"],
    "activities": ["activity", "activities", "add on", "addon", "addons", "add ons", "extra", "extras", "things to do", "what can i do", "experiences"],
    "itinerary": ["itinerary", "schedule", "programme", "program", "agenda", "week", "plan for", "day by day", "timeline", "what happens"],
    "stay": ["stay", "hotel", "hotels", "room", "rooms", "accommodation", "chalet", "sleep", "where will i stay", "lodging"],
    "dates": ["when", "date", "dates", "february", "start", "starts", "how long", "duration of festival", "countdown"],
    "location": ["where", "location", "gulmarg", "kashmir", "altitude", "height", "how high", "airport", "reach", "get there"],
    "includes": ["include", "includes", "included", "including", "inclusion", "inclusions", "whats in", "what is in",
                 "whats inside", "comes with", "come with", "covered", "covers", "what do i get", "what will i get", "what you get"],
    "excludes": ["not included", "not include", "dont include", "doesnt include", "does not include", "do not include",
                 "exclude", "excludes", "excluded", "exclusion", "exclusions", "not covered", "isnt included",
                 "arent included", "is not included", "are not included", "pay extra", "extra cost", "extra costs"],
    "packing": ["pack", "packing", "carry", "things to carry", "what to bring", "what should i bring", "what do i bring",
                "what to wear", "what should i wear", "clothes", "clothing", "luggage", "checklist", "what to take"],
    "recommend": ["recommend", "suggest", "which one", "which should", "best for me", "suits me", "suit me", "right for me",
                  "should i choose", "should i pick", "should i book"],
    # "what can you do for me?": what Barfi can help with (not the "which pass suits you" question)
    "help": ["what can you do", "what you can do", "what can u do", "what u can do", "how can you help", "how you can help",
             "how can u help", "how can you assist", "what do you do", "what do you know", "what can i ask", "what all can you",
             "what can you tell", "what can you help", "who are you", "what are you", "your features", "what are your services",
             "kya kar sakte", "kya bata sakte"],
}
PROFILE_WORDS = {
    "nonskier": ["non skier", "dont ski", "don't ski", "not skiing", "no skiing", "cant ski and dont want", "partner", "just party", "only party"],
    "beginner": ["beginner", "never skied", "first time", "new to", "learn", "learning", "cant ski", "can't ski", "newbie"],
    "advanced": ["advanced", "expert", "pro", "experienced", "backcountry", "off piste", "offpiste", "steep"],
    "own_stay": ["own stay", "own accommodation", "own hotel", "already booked", "have a hotel", "have accommodation", "my own place"],
}


def inr(n):
    """₹1,25,000 style (Indian digit grouping)."""
    s = str(int(n))
    if len(s) <= 3:
        return "₹" + s
    head, tail = s[:-3], s[-3:]
    head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
    return f"₹{head},{tail}"


def norm(text):
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    text = text.replace("&", " and ").replace("+", " plus ").replace("'", "")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def has_phrase(text, phrase):
    return re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", text) is not None


EXTEND_NOTE = "Looking to extend your ski or snowboard day or your accommodation? Please contact us for customised arrangements."

# Signs that a message leans on the earlier chat, so the rules (which read one message at a time) would miss it.
FOLLOW_START = ("and ", "what about", "how about", "also ", "so ", "but ", "then ", "same ", "what if", "if i ", "if we ",
                "is that", "is this", "is it ", "does that", "does it", "does this", "are they", "are those", "for both",
                "for us", "for my", "for two", "for 2", "ok and", "okay and", "cool and")
REFER = {"it", "that", "this", "those", "these", "them", "they", "both", "same", "above", "previous", "earlier", "there", "one"}
# Signs of a price question about a particular group or room: the AI works out the total from the site's prices.
# Rule answers that are exact when the message is short: used directly even when the AI is on.
SURE_INTENTS = {"welcome", "thanks", "help", "day", "includes", "excludes", "itinerary", "packing", "book", "human", "dates",
                "location", "activity", "activities", "package", "packages", "stay", "price"}
QUOTE = {"total", "altogether", "overall", "couple", "we", "us", "our", "both", "twin", "single", "solo", "sharing",
         "people", "persons", "guests", "pax", "adults", "friends", "family", "group"}


def blocks_text(blocks):
    """A reply's blocks as plain text, kept in the chat history so the AI knows what Barfi already said."""
    out = []
    for b in blocks or []:
        t = b.get("type")
        if t == "text":
            out.append(b["text"])
        elif t == "list":
            out += [f"- {i}" for i in b["items"]]
        elif t == "steps":
            out += [f"- {i['title']}: {i['text']}".rstrip(": ") for i in b["items"]]
        elif t == "table":
            out.append(" | ".join(b["columns"]).strip(" |"))
            out += [" | ".join(str(c) for c in r) for r in b["rows"]]
        elif t == "cards":
            out += [" · ".join(x for x in (c.get("title"), c.get("price"), c.get("subtitle")) if x) for c in b["items"]]
        elif t == "links":
            out += [f"(link: {i['label']})" for i in b["items"]]
    return "\n".join(out)


def text_blocks(answer):
    """The AI's plain-text answer as widget blocks: paragraphs become text, "- " lines become a list."""
    blocks = []
    bullet = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")
    for para in re.split(r"\n\s*\n", answer.strip()):
        lines = [ln.rstrip() for ln in para.splitlines() if ln.strip()]
        text, items = [], []
        for ln in lines:
            ln = re.sub(r"^#+\s*", "", ln)  # no headings
            if bullet.match(ln):
                items.append(bullet.sub("", ln))
            elif items:
                items[-1] += " " + ln.strip()
            else:
                text.append(ln.strip())
        if text:
            blocks.append({"type": "text", "text": " ".join(text)})
        if items:
            blocks.append({"type": "list", "items": items})
    return blocks


class Barfi:
    def __init__(self, ctx=None):
        self.ctx = ctx or {}
        self.fest = Festival.current()
        self.packages = list(Package.objects.all())
        self.activities = list(Activity.objects.filter(is_active=True))
        self.addons = [a for a in self.activities if a.is_addon]
        self.stays = list(Stay.objects.all())
        self.weeks = {}
        for d in ItineraryDay.objects.all():
            self.weeks.setdefault(d.week, []).append(d)
        self.days = self.weeks[min(self.weeks)] if self.weeks else []
        self.faqs = list(FAQ.objects.all())
        self.packing = list(PackingGroup.objects.all())
        self.vocab = self._vocab()

    # ---------------- vocabulary + typo fixing ----------------
    def _aliases(self, obj):
        names = [norm(obj.name), norm(obj.slug.replace("-", " "))]
        names += [norm(a) for a in (getattr(obj, "aliases", "") or "").split(",") if a.strip()]
        return sorted({n for n in names if n}, key=len, reverse=True)

    def _vocab(self):
        words = set()
        for group in list(INTENT_WORDS.values()) + list(CATEGORY_WORDS.values()) + list(PROFILE_WORDS.values()):
            for w in group:
                words.update(norm(w).split())
        for o in self.packages + self.activities + self.stays:
            for a in self._aliases(o):
                words.update(a.split())
        for f in self.faqs:
            words.update(norm(f.question + " " + f.keywords).split())
        words.update(FMT_TABLE | FMT_LIST | FMT_SHORT | FMT_LONG | {"price", "cost", "day", "days", "cancel", "refund"})
        return {w for w in words if len(w) > 2 and w not in STOP}

    def _fix(self, text):
        out = []
        for w in text.split():
            if len(w) >= 4 and w not in self.vocab and not w.isdigit():
                m = difflib.get_close_matches(w, self.vocab, n=1, cutoff=0.82)
                out.append(m[0] if m else w)
            else:
                out.append(w)
        return " ".join(out)

    # ---------------- helpers ----------------
    def _any(self, text, words):
        return any(has_phrase(text, norm(w)) for w in words)

    def _format(self, text):
        toks = set(text.split())
        if toks & FMT_TABLE or "side by side" in text:
            return "table"
        if toks & FMT_SHORT or "one line" in text:
            return "short"
        if toks & FMT_LIST:
            return "list"
        if toks & FMT_LONG or has_phrase(text, "tell me about") or has_phrase(text, "more about"):
            return "long"
        return "auto"

    def _entities(self, text):
        """Find packages/activities named in the text. Longer phrases win over shorter ones inside them."""
        hits = []
        for kind, objs in (("package", self.packages), ("activity", self.activities)):
            for o in objs:
                for a in self._aliases(o):
                    m = re.search(rf"(?<![a-z0-9]){re.escape(a)}(?![a-z0-9])", text)
                    if m:
                        hits.append((m.start(), m.end(), kind, o))
                        break
        keep = []
        for h in sorted(hits, key=lambda h: h[1] - h[0], reverse=True):
            if not any(k[0] <= h[0] and h[1] <= k[1] and k[3] is not h[3] for k in keep):
                keep.append(h)
        pk = [h[3] for h in keep if h[2] == "package"]
        ac = [h[3] for h in keep if h[2] == "activity"]
        # "apres" alone means the party; "apres only/package/pass" means the package
        return list(dict.fromkeys(pk)), list(dict.fromkeys(ac))

    def _category(self, text):
        for cat, words in CATEGORY_WORDS.items():
            if self._any(text, words):
                return cat
        return None

    def _profile(self, text):
        for prof, words in PROFILE_WORDS.items():
            if self._any(text, words):
                return prof
        return None

    def _day(self, text):
        m = re.search(r"\bday\s*0?(\d)\b", text)
        if m:
            return int(m.group(1))
        for w, n in WORD_NUM.items():
            if has_phrase(text, f"{w} day") or has_phrase(text, f"day {w}"):
                return n
        return None

    def _week(self, text):
        m = re.search(r"\bweek\s*0?(\d)\b", text)
        if m:
            return int(m.group(1))
        for w, n in WORD_NUM.items():
            if n <= 2 and (has_phrase(text, f"{w} week") or has_phrase(text, f"week {w}")):
                return n
        return None

    def _when(self):
        """Every week's dates in one line, e.g. 1–7 & 5–11 February 2027 (the client's two weeks, not one long run)."""
        f = self.fest
        if not f:
            return ""
        b = f.batches()
        return spans([(x["start"], x["end"]) for x in b], year=True) if b else span(f.start_date, f.end_date, year=True)

    def _week_label(self, wk):
        dates = [d.date for d in self.weeks.get(wk, []) if d.date]
        if not dates:
            return f"Week {wk}"
        a, b = min(dates), max(dates)
        return f"Week {wk} ({span(a, b)})"

    def _day_name(self, d):
        return f"Day {d.number}" + (f", {nice(d.date)}" if d.date else "") + f" · {d.title}"

    def _faq(self, text):
        toks = {t for t in text.split() if t not in STOP and len(t) > 2}
        best, score = None, 0.0
        for f in self.faqs:
            s = 0.0
            for kw in f.keywords.split(","):
                kw = norm(kw)
                if kw and has_phrase(text, kw):
                    s += 3 + 0.5 * (len(kw.split()) - 1)
            q = {t for t in norm(f.question).split() if t not in STOP and len(t) > 2}
            s += len(toks & q) * 1.0
            s += len(toks & set(norm(f.answer).split())) * 0.15
            if s > score:
                best, score = f, s
        return best, score

    # ---------------- block builders ----------------
    @staticmethod
    def _pkg_price(p):
        """₹97,000 pre-sale price (₹63,500 + ₹42,000 accommodation cost = ₹1,05,500) while an offer runs, else the price."""
        full = (f"{inr(p.festival_price)} + {inr(p.accommodation_price)} accommodation cost = {inr(p.price_per_person)}"
                if p.accommodation_price else inr(p.price_per_person))
        if p.on_offer:
            return f"{inr(p.price_now)} {p.offer_label.lower()} ({full if p.accommodation_price else 'was ' + full})"
        return full if p.accommodation_price else inr(p.price_now)

    def _pkg_card(self, p, long=False):
        inc = p.includes_list()
        badge = p.offer_label if p.on_offer else ""  # no "Most chosen" tag anywhere (28 Nov 2026)
        return {"title": p.name, "subtitle": p.tagline, "badge": badge,
                "price": f"{self._pkg_price(p)} per person", "image": static(p.image),
                "meta": (inc if long else inc[:4]) + ([f"Deposit {inr(p.deposit_per_person)} per person" + (f" ({inr(p.stay_deposit_per_person)} with accommodation)" if p.has_stay_deposit else "")] if long else []),
                "url": reverse("bookings:builder") + f"?package={p.slug}", "cta": "Book this festival pass"}

    def _price(self, a):
        if a.is_addon:
            if a.room_id:
                return f"{inr(a.price_per_person)} {a.price_unit} (twin sharing {inr(a.shared_night)} per person)"
            return f"{inr(a.price_per_person)} {a.price_unit}"
        names = [p.name for p in self.packages if p.slug in a.included_slugs()]
        return "Included in " + (", ".join(names) if names else "the pass")

    def _act_card(self, a, long=False):
        meta = [f"⏱ {a.duration}", f"🎯 {a.level}", f"🗓 {a.when}"] + ([f"Age {a.min_age}+"] if a.min_age else [])
        meta += [f"✓ Included in {p.name}" for p in self.packages if p.slug in a.included_slugs()]
        if long:
            meta += a.highlights_list()
        return {"title": a.name, "subtitle": a.description if long else a.summary, "badge": a.get_category_display(),
                "price": self._price(a), "image": static(a.image), "meta": meta,
                "url": a.get_absolute_url(), "cta": "Add to my booking" if a.is_addon else "See the week"}

    def _pkg_table(self, pkgs=None):
        pkgs = pkgs or self.packages
        rows = [["Price per person"] + [inr(p.price_now) for p in pkgs],
                ["Deposit to reserve"] + [inr(p.deposit_per_person) + (f" ({inr(p.stay_deposit_per_person)} with a room)" if p.has_stay_deposit else "") for p in pkgs]]
        lines, seen = [], set()
        for p in pkgs:
            for ln in p.includes_list():
                if not ln.startswith("Everything in") and ln not in seen:
                    seen.add(ln)
                    lines.append(ln)
        full = {p.pk: p.all_includes() for p in pkgs}
        for ln in lines:
            rows.append([ln] + ["✓" if ln in full[p.pk] else "–" for p in pkgs])
        return {"type": "table", "columns": [""] + [p.name for p in pkgs], "rows": rows}

    def _act_table(self, acts):
        return {"type": "table", "columns": ["Activity", "Price", "Duration", "When"],
                "rows": [[a.name, self._price(a), a.duration, a.when] for a in acts]}

    def _reply(self, intent, blocks, suggestions=None, matched="", ctx=None):
        return {"intent": intent, "matched": matched, "blocks": blocks,
                "suggestions": (suggestions or self._default_suggestions())[:4], "ctx": ctx}

    def _default_suggestions(self):
        return ["What's in the Festival Pass?", "Show adventure activities", "What happens on day 1?", "How do I book?"]

    # ---------------- answers ----------------
    def welcome(self):
        f = self.fest
        when = self._when()
        return self._reply("welcome", [
            {"type": "text", "text": f"Hi! I'm **Barfi**, your snow buddy from {f.location if f else 'Gulmarg'} ❄"},
            {"type": "text", "text": f"Ask me about the Festival Pass, activities, the {f.days if f else 7}-day plan, accommodation or booking. "
                                     f"Say **compare**, **list** or **short** and I'll answer that way." + (f" The festival runs {when}." if when else "")},
        ], ["What's in the Festival Pass?", "Show all activities", "How much does it cost?", "How do I book?"])

    def _pass_aspect(self, text, words):
        """"excludes" or "includes" when the guest asks for that list, else None. A yes/no question about one thing
        ("is lunch included?") is left to the FAQs / AI, which can answer it directly."""
        if text.split()[:1] and text.split()[0] in {"is", "are", "does", "do", "can", "will", "would"}:
            return None
        if self._any(text, INTENT_WORDS["stay"] + INTENT_WORDS["itinerary"] + ["meal", "meals", "breakfast", "dinner", "lunch"]):
            return None  # "what's included with the room / in the itinerary": not the pass list
        if self._any(text, INTENT_WORDS["excludes"]):
            return "excludes"
        if self._any(text, INTENT_WORDS["includes"]):
            return "includes"
        return None

    def answer_pass_part(self, p, aspect, fmt):
        ctx = {"package": p.slug, "activity": None}
        if aspect == "excludes":
            items = p.excludes_list()
            if not items:
                return self._reply("excludes", [{"type": "text", "text": f"Everything listed in the **{p.name}** inclusions is covered."}],
                                   [f"What's in the {p.name}?", "How much is accommodation?"], p.slug, ctx)
            blocks = [{"type": "text", "text": f"**Not included** in the {p.name}:"}, {"type": "list", "items": items}]
            if p.note:
                blocks.append({"type": "text", "text": "**Please note:** " + p.note})
            return self._reply("excludes", blocks, [f"What's in the {p.name}?", "How much is accommodation?", "Show activities to add"], p.slug, ctx)
        items = p.includes_list()
        if fmt == "short":
            blocks = [{"type": "text", "text": f"**{p.name}** ({inr(p.price_now)} per person) includes: " + "; ".join(items) + "."}]
        else:
            blocks = [{"type": "text", "text": f"The **{p.name}** ({inr(p.price_now)} per person) includes:"}, {"type": "list", "items": items}]
        return self._reply("includes", blocks, ["What's not included?", "How much is accommodation?", "Show activities to add", "How do I book?"], p.slug, ctx)

    def answer_packages(self, pkgs, fmt, text):
        if fmt == "table" or (len(pkgs) != 1 and fmt in ("auto", "long")):
            pk = pkgs if len(pkgs) > 1 else self.packages
            return self._reply("packages", [
                {"type": "text", "text": "Here's the Festival Pass. Prices are per person; extra activities are paid add-ons."},
                self._pkg_table(pk),
            ], ["Show all activities", "How does payment work?", "Book now"], ", ".join(p.slug for p in pk))
        if fmt == "short":
            p = pkgs[0] if pkgs else None
            if p:
                return self._reply("package", [{"type": "text", "text": f"**{p.name}**: {self._pkg_price(p)} per person, {inr(p.deposit_per_person)} deposit{f" ({inr(p.stay_deposit_per_person)} with accommodation)" if p.has_stay_deposit else ""}. {p.tagline}."}],
                                   [f"What's in {p.name}?", "What's in the Festival Pass?", "Book now"], p.slug, {"package": p.slug, "activity": None})
            return self._reply("packages", [{"type": "list", "items": [f"**{p.name}**: {self._pkg_price(p)} pp" for p in self.packages]}])
        if fmt == "list" and not pkgs:
            return self._reply("packages", [{"type": "list", "items": [f"**{p.name}** · {self._pkg_price(p)} per person · {p.tagline}" for p in self.packages]}])
        p = pkgs[0]
        blocks = [{"type": "text", "text": p.description}, {"type": "cards", "items": [self._pkg_card(p, long=True)]}]
        if p.excludes_list():
            blocks.append({"type": "text", "text": "**Not included:** " + "; ".join(p.excludes_list())})
        if p.note:
            blocks.append({"type": "text", "text": "**Please note:** " + p.note})
        return self._reply("package", blocks, ["What's in the Festival Pass?", "Show activities to add", "How does payment work?", "Book now"], p.slug, {"package": p.slug, "activity": None})

    def answer_activities(self, acts, fmt, text, cat=None):
        price_q = self._any(text, PRICE)
        if len(acts) == 1 and fmt != "table":
            a = acts[0]
            if fmt == "short" or (price_q and fmt == "auto"):
                body = f"**{a.name}**: {self._price(a)} · {a.duration} · {a.when}."
                link = ({"label": f"Add {a.name} to my booking", "url": reverse('bookings:builder') + f'?add={a.slug}'} if a.is_addon
                        else {"label": "See what's in the pass", "url": reverse("bookings:builder")})
                return self._reply("activity", [{"type": "text", "text": body}, {"type": "links", "items": [link]}],
                                   [f"Tell me more about {a.name}", f"Show {a.get_category_display().lower()} activities", "What's in the Festival Pass?"], a.slug, {"activity": a.slug, "package": None})
            link = ({"label": f"Add {a.name} to my booking", "url": reverse('bookings:builder') + f'?add={a.slug}'} if a.is_addon
                    else {"label": "See what's in the pass", "url": reverse("bookings:builder")})
            blocks = [{"type": "cards", "items": [self._act_card(a, long=True)]}, {"type": "links", "items": [link]}]
            return self._reply("activity", blocks, [f"How much is {a.name}?", f"Show {a.get_category_display().lower()} activities", "What happens on day 1?"], a.slug, {"activity": a.slug, "package": None})
        if not acts:
            acts = [a for a in self.activities if a.category == cat] if cat else self.activities
        label = dict(Activity.CATEGORIES).get(cat, "All") if cat else "All"
        intro = f"{label} activities" if cat else "Here's everything on offer: paid add-ons you can book with the Festival Pass, plus experiences included in the Festival Pass"
        if fmt == "table" or price_q:
            return self._reply("activities", [{"type": "text", "text": intro + ":"}, self._act_table(acts)],
                               ["Show wellness activities", "Show adventure activities", "How do I book?"], cat or "all", None)
        if fmt == "list" or fmt == "short":
            return self._reply("activities", [{"type": "text", "text": intro + ":"},
                                              {"type": "list", "items": [f"**{a.name}** · {self._price(a)} · {a.duration}" for a in acts]}],
                               ["Compare activity prices", "Show music activities", "How do I book?"], cat or "all", None)
        if not cat:
            groups = []
            for key, lab in Activity.CATEGORIES:
                rows = [a for a in acts if a.category == key]
                if rows:
                    groups.append(f"**{lab}**: " + ", ".join(a.name for a in rows))
            return self._reply("activities", [{"type": "text", "text": intro + ". Here they are by type:"}, {"type": "list", "items": groups}],
                               ["Show adventure activities", "Show wellness activities", "Compare activity prices", "What's the Wazwan dinner?"], "all")
        return self._reply("activities", [{"type": "text", "text": intro + ":"}, {"type": "cards", "items": [self._act_card(a) for a in acts]}],
                           ["Compare activity prices", "Show all activities", "How do I book?"], cat, None)

    def _pick_week(self, wk):
        return wk if wk in self.weeks else (min(self.weeks) if self.weeks else 1)

    def answer_day(self, n, fmt, wk=None):
        wk = self._pick_week(wk)
        days = self.weeks.get(wk, [])
        two = len(self.weeks) > 1
        tag = f"week {wk} " if two else ""
        d = next((x for x in days if x.number == n), None)
        if not d:
            return self._reply("itinerary", [{"type": "text", "text": f"Each week runs for {len(days)} days. Ask me about any day from 1 to {len(days)}."}])
        sched = d.schedule_list()
        timed = any(s["time"] for s in sched)
        head = (f"{self._week_label(wk)}, " if two else "") + self._day_name(d)
        nxt = n % len(days) + 1
        whole = f"Show week {wk}" if two else "Show the whole week"
        if fmt == "short":
            return self._reply("day", [{"type": "text", "text": f"**{head}:** " + " · ".join(x["item"] for x in sched)}],
                               [f"What happens on {tag}day {nxt}?", whole], f"{tag}day {n}")
        if fmt == "table" and timed:
            blocks = [{"type": "text", "text": f"**{head}**"},
                      {"type": "table", "columns": ["Time", "What"], "rows": [[s["time"], s["item"]] for s in sched]}]
        elif fmt == "table":
            blocks = [{"type": "text", "text": f"**{head}**"}, {"type": "list", "items": [s["item"] for s in sched]}]
        else:
            blocks = [{"type": "text", "text": f"**{head}**"},
                      {"type": "steps", "items": [{"title": s["time"] or s["item"], "text": s["item"] if s["time"] else ""} for s in sched]}]
        if "add-on" in d.schedule.lower():
            blocks.append({"type": "text", "text": "Items marked *add-on* are paid activities you can add while booking."})
        return self._reply("day", blocks, [f"What happens on {tag}day {nxt}?", whole, "Show all activities"], f"{tag}day {n}")

    def answer_week(self, fmt, wk=None):
        wk = self._pick_week(wk)
        days = self.weeks.get(wk, [])
        others = [w for w in sorted(self.weeks) if w != wk]
        label = self._week_label(wk) if others else "the week"
        if fmt == "table":
            blocks = [{"type": "table", "columns": ["Day", "Date", "Theme", "Highlights"],
                       "rows": [[f"Day {d.number}", nice(d.date), d.title, ", ".join(x["item"] for x in d.schedule_list())] for d in days]}]
        elif fmt in ("list", "short"):
            blocks = [{"type": "list", "items": [f"**{self._day_name(d)}**" for d in days]}]
        else:
            blocks = [{"type": "steps", "items": [{"title": self._day_name(d), "text": " · ".join(x["item"] for x in d.schedule_list())} for d in days]}]
        if others:
            weeks = " and ".join(self._week_label(w) for w in sorted(self.weeks))
            blocks.insert(0, {"type": "text", "text": f"The festival runs in {len(self.weeks)} weeks: {weeks}. Here's {label}."})
        elif fmt not in ("table", "list", "short"):
            blocks.insert(0, {"type": "text", "text": f"Here's the {len(days)}-day plan. Ask about any day to see what's on."})
        url = reverse("catalog:week") + (f"?w={wk}" if others else "")
        blocks.append({"type": "links", "items": [{"label": f"See {label} in full" if others else "See the full week", "url": url}]})
        tag = f"week {wk} " if others else ""
        sugg = [f"What happens on {tag}day 1?"] + [f"Show week {w}" for w in others] + [f"What happens on {tag}day 4?", "What's in the Festival Pass?"]
        return self._reply("itinerary", blocks, sugg, f"week {wk}" if others else "week")

    def answer_packing(self, fmt):
        if not self.packing:
            return None
        if fmt in ("short", "list"):
            blocks = [{"type": "list", "items": [f"**{g.title}**: " + ", ".join(g.item_list()) for g in self.packing]}]
        else:
            blocks = [{"type": "text", "text": "Gulmarg gets freezing cold in February, so make sure you pack warm and layer up! Here's what to carry:"},
                      {"type": "steps", "items": [{"title": g.title, "text": "; ".join(g.item_list())} for g in self.packing]}]
        blocks.append({"type": "links", "items": [{"label": "Open the packing checklist", "url": reverse("core:faq") + "#pack"}]})
        return self._reply("packing", blocks, ["What happens on day 1?", "What's the weather like?", "What's in the Festival Pass?"], "packing")

    def _rooms(self):
        return [r for r in rooms_with_prices() if r["rate"]]

    def _combo(self):
        """Festival Pass + Accommodation prices per person (the Book Now box), and the pre-sale discount."""
        pkg = next((p for p in self.packages if p.stay_optional), None)
        return pass_with_rooms(pkg, self._rooms()) if pkg else {"pass": None, "off": 0, "rows": []}

    def _presale_line(self):
        combo = self._combo()
        if not (combo["off"] and self.fest and self.fest.early_bird_ends):
            return ""
        return (f"**Pre-sale:** {inr(combo['off'])} off each {combo['pass'].name} booked with accommodation. "
                f"Book by {nice(self.fest.early_bird_ends)}.")

    def answer_stay(self, fmt):
        rooms = self._rooms()
        n = rooms[0]["nights"] if rooms else (self.fest.nights if self.fest else 6)
        if fmt in ("list", "short"):
            blocks = [{"type": "list", "items": [f"**{r['name']}** · {inr(r['rate'])} per room, per night" for r in rooms]}]
        else:
            blocks = [{"type": "text", "text": "Accommodation is **not included** in the Festival Pass. You can book a room at "
                                               + (self.stays[0].name if self.stays else "our partner accommodation")
                                               + " separately, at extra cost, with breakfast and dinner."},
                      {"type": "table", "columns": ["Room", "Per room, per night", f"Twin sharing, per person, {n} nights", f"Single room, {n} nights"],
                       "rows": [[r["name"], inr(r["rate"]), inr(r["shared"]), inr(r["solo"])] for r in rooms]}]
            combo = self._combo()
            if combo["rows"]:
                now = "_now" if combo["off"] else ""
                blocks.append({"type": "text", "text": f"**{combo['pass'].name} + Accommodation**, per person for {n} nights"
                                                       + (" (with the Pre-sale discount):" if combo["off"] else ":")})
                blocks.append({"type": "table", "columns": ["Room", "Twin sharing", "Single room"],
                               "rows": [[r["name"], inr(r["twin" + now]), inr(r["single" + now])] for r in combo["rows"]]})
            if fmt != "table" and not combo["rows"]:
                blocks.append({"type": "cards", "items": [{"title": s.name, "subtitle": s.summary, "badge": s.kind, "price": s.nights, "image": static(s.image),
                                                           "meta": [s.distance] + s.amenity_list()[:3], "url": reverse("catalog:stay"), "cta": "See the accommodation"} for s in self.stays]})
            blocks.append({"type": "links", "items": [{"label": "See the accommodation", "url": reverse("catalog:stay")}]})
        if self._presale_line():
            blocks.append({"type": "text", "text": self._presale_line()})
        blocks.append({"type": "text", "text": EXTEND_NOTE})
        return self._reply("stay", blocks, ["Can I get a private room?", "What's in the Festival Pass?", "How do I get to Gulmarg?"], "stay")

    def answer_book(self):
        steps = [{"title": "1 · Build your booking", "text": "Pick a pass, number of guests and any activities."},
                 {"title": "2 · Sign in with your email", "text": "We send a 6-digit code. No password needed."},
                 {"title": "3 · Pay the deposit", "text": (f"Reserve with {inr(self.packages[0].deposit_per_person)} per person. " if self.packages else "")
                  + f"The balance is due {self.fest.balance_due_days if self.fest else 20} days before the festival begins."},
                 {"title": "4 · Upload your payment screenshot", "text": "Upload it on your private payment page and we email you once it's verified."}]
        return self._reply("book", [{"type": "steps", "items": steps},
                                    {"type": "links", "items": [{"label": "Start my booking", "url": reverse("bookings:builder")}]}],
                           ["How does payment work?", "What is the cancellation policy?", "What's in the Festival Pass?"], "book")

    def answer_dates(self):
        f = self.fest
        left = (f.start_date - date.today()).days
        n = len(f.batches())
        txt = (f"**{f.name} {f.edition}** runs in {n} weeks, **{self._when()}**, in {f.location}. Each week is {f.days} days, {f.nights} nights; pick the one that suits you."
               if n > 1 else f"**{f.name} {f.edition}** runs **{self._when()}** in {f.location}: {f.days} days, {f.nights} nights.")
        if left > 0:
            txt += f" That's **{left} days** from today."
        return self._reply("dates", [{"type": "text", "text": txt}], ["What happens on day 1?", "What's in the Festival Pass?", "How do I book?"], "dates")

    TRAVEL_WORDS = ["airport", "fly", "flight", "flights", "reach", "get there", "get to", "getting there", "getting to",
                    "travel", "transfer", "transfers", "how to go", "how do i go", "nearest", "srinagar", "pick up", "pickup"]

    def answer_location(self, text=""):
        """Where the festival is. Travel questions ("nearest airport", "how do I get to Gulmarg?") get the client's own
        travel answer (the travel FAQ). The village altitude is never shown (client, 3 Dec 2026)."""
        f = self.fest
        if self._any(text, self.TRAVEL_WORDS):
            travel = next((x for x in self.faqs if x.category == "travel" and "get to gulmarg" in norm(x.question)), None)
            if travel:
                return self.answer_faq(travel)
            return self._reply("location", [{"type": "text", "text": f"Fly into {f.airport}. {f.location.split(',')[0]} is {f.transfer_time} from the airport by road, "
                                                                      "and the Festival Pass includes 4x4 transfers from the airport."}],
                               ["Do prepaid SIM cards work in Kashmir?", "What is the weather like?"], "location")
        items = [f"**Where:** {f.location}", f"**Nearest airport:** {f.airport}, then {f.transfer_time} by road",
                 "**Airport transfers:** 4x4 transfers from the airport are included in the Festival Pass"]
        if self._any(text, ["altitude", "height", "how high", "elevation"]):
            items.append(f"**Top of the gondola:** {f.top_altitude_m:,} m")
        return self._reply("location", [{"type": "list", "items": items}], ["How do I get to Gulmarg?", "Do prepaid SIM cards work in Kashmir?", "What is the weather like?"], "location")

    def answer_human(self):
        f = self.fest
        items = []
        if f.whatsapp:
            items.append(f"**WhatsApp:** {f.whatsapp}")
        if f.phone:
            items.append(f"**Phone:** {f.phone}")
        if f.email:
            items.append(f"**Email:** {f.email}")
        return self._reply("human", [{"type": "text", "text": "Speak to our team:"}, {"type": "list", "items": items},
                                     {"type": "links", "items": [{"label": "Send us a message", "url": reverse("core:contact")}]}], matched="contact")

    def answer_help(self):
        """What Barfi can help with, built from the site's data so it never promises something the site doesn't have."""
        p = self.packages[0] if self.packages else None
        addons = ", ".join(a.name for a in self.addons[:3])
        stay = self.stays[0].name if self.stays else "our partner accommodation"
        items = []
        if p:
            items.append(f"**The {p.name}**: what's included, what's not, and the price ({inr(p.price_now)} per person)")
        items.append(f"**Accommodation** at {stay}: rooms, per-night prices and the Pass + Accommodation prices"
                     + (" with the Pre-sale offer" if self._presale_line() else ""))
        if addons:
            items.append(f"**Activities and add-ons** like {addons}, with prices")
        items.append(f"**The festival week**: dates ({self._when()}) and what happens each day" if self.fest else "**The festival week**: what happens each day")
        items.append("**Booking and payment**: how to book, the deposit and when the balance is due")
        items.append("**Travel and packing**: getting to Gulmarg, the weather and what to bring")
        items.append("**Your group's total**: prices for 2 or more guests")
        return self._reply("help", [
            {"type": "text", "text": f"I'm **Barfi**, the {self.fest.name if self.fest else 'SOULSKI'} snow buddy. I can help you with:"},
            {"type": "list", "items": items},
            {"type": "text", "text": "Ask me in your own words, or tap a question below. For anything else, I'll put you in touch with our team."},
        ], ["What's in the Festival Pass?", "How much is accommodation?", "What happens on day 1?", "How do I book?"], "help")

    def answer_recommend(self, profile):
        pk = {p.slug: p for p in self.packages}
        acts = {a.slug: a for a in self.activities}

        def pick(*slugs):
            return [pk[s] for s in slugs if s in pk]

        if profile == "nonskier":
            p, extra, why = pick("freeride"), ["snowmobile", "atv", "ice-skating"], "There's plenty beyond the slopes: the Festival Pass includes yoga and sound meditation, the Wazwan dinner, the bonfire and the grand Après Ski Party, and you can add a snowmobile or ATV ride."
        elif profile == "beginner":
            p, extra, why = pick("freeride"), ["ski-snowboard", "ice-skating", "snowmobile"], "Four days of skiing with a personal instructor and full gear take you from zero to linking turns. Accommodation isn't included: you can book a room at Grand Mumtaz Resorts separately."
        elif profile == "advanced":
            p, extra, why = pick("freeride"), ["ski-snowboard", "snowmobile", "atv"], "Four days with a personal instructor and a Phase 1 gondola ride. Want more time up high? Contact us directly for an extra ski or snowboard day."
        elif profile == "own_stay":
            p, extra, why = pick("freeride"), ["ski-snowboard", "snowmobile"], "You already have a bed, so book the Festival Pass without accommodation: the whole festival, no accommodation needed."
        else:
            return self._reply("recommend", [{"type": "text", "text": "Happy to help you choose. Which sounds most like you?"}],
                               ["I've never skied", "I already ski well", "I won't ski, just here for the vibe", "I have my own accommodation"], "ask-profile")
        blocks = [{"type": "text", "text": f"My pick for you: **{p[0].name}**. {why}"}, {"type": "cards", "items": [self._pkg_card(x) for x in p[:1]]}]
        add = [acts[s] for s in extra if s in acts and acts[s].is_addon]
        if add:
            blocks.append({"type": "text", "text": "Add-ons people like you usually pick:"})
            blocks.append({"type": "list", "items": [f"**{a.name}** · {self._price(a)}" for a in add]})
        return self._reply("recommend", blocks, ["What's in the Festival Pass?", "How do I book?", "What happens on day 1?"], profile, {"package": p[0].slug, "activity": None})

    def answer_price(self, fmt):
        day_addons = [a for a in self.addons if not a.per_night]
        lo = min((a.price_per_person for a in day_addons), default=0)
        hi = max((a.price_per_person for a in day_addons), default=0)
        if fmt == "short":
            return self._reply("price", [{"type": "text", "text": "Festival pass: " + ", ".join(f"{p.name} {self._pkg_price(p)}" for p in self.packages) + f" per person. Add-ons {inr(lo)}–{inr(hi)}."}])
        return self._reply("price", [
            {"type": "text", "text": "Prices are per person. Pick a pass, then add the extras you want."},
            {"type": "table", "columns": ["Festival pass", "Price", "Deposit"], "rows": [[p.name, inr(p.price_now), inr(p.deposit_per_person) + (f" ({inr(p.stay_deposit_per_person)} with a room)" if p.has_stay_deposit else "")] for p in self.packages]},
            {"type": "text", "text": "Accommodation is booked separately, at extra cost: "
                                     + "; ".join(f"**{r['name']}** {inr(r['rate'])} per room, per night" for r in self._rooms()) + "."},
            *([{"type": "text", "text": self._presale_line()}] if self._presale_line() else []),
            {"type": "text", "text": f"Add-ons range from **{inr(lo)}** to **{inr(hi)}**. Ask \"compare activity prices\" for the full list."},
        ], ["Compare activity prices", "How much is accommodation?", "How does payment work?"], "price")

    def answer_faq(self, f):
        blocks = [{"type": "text", "text": f.answer}]
        related = [x for x in self.faqs if x.category == f.category and x.pk != f.pk][:3]
        return self._reply("faq", blocks, [x.question for x in related] or None, f.question[:200])

    def knowledge(self):
        """The site's data as plain text, for the AI to answer from. Every price here is computed by the same code the
        website uses, so the AI's answers match the pages (and chatbot/ai.py rejects any amount that isn't in here)."""
        out = [f"TODAY: {nice(date.today(), weekday=True, year=True)}."]
        f = self.fest
        if f:
            out.append(f"FESTIVAL: {f.name} {f.edition} ({f.tagline}) by {f.organiser}, {f.location}. "
                       f"Dates: {self._when()} ({len(f.batches()) or 1} separate weeks to choose from), each {f.days} days / {f.nights} nights. "
                       f"Only {f.batch_size} guests per week. "
                       f"Nearest airport {f.airport}, then {f.transfer_time} by road (4x4 airport transfers are included in the Festival Pass). "
                       f"Never mention the altitude of Gulmarg village. Never say 'a real person'. Balance due {f.balance_due_days} days before the festival. "
                       f"Speak to our team: " + ", ".join(x for x in (f.whatsapp and f"WhatsApp {f.whatsapp}", f.phone and f"phone {f.phone}",
                                                                     f.email and f"email {f.email}") if x))
        for p in self.packages:
            out.append(f"PASS {p.name}: {inr(p.price_now)} per person (without accommodation); deposit {inr(p.deposit_per_person)} per person"
                       + (f" ({inr(p.stay_deposit_per_person)} with accommodation)" if p.has_stay_deposit else "")
                       + f". {p.tagline}. {p.description} Includes: {'; '.join(p.includes_list())}."
                       + (f" Not included: {'; '.join(p.excludes_list())}." if p.excludes_list() else "")
                       + (f" Please note: {p.note}" if p.note else ""))
        rooms = self._rooms()
        if rooms:
            n = rooms[0]["nights"]
            stay_name = self.stays[0].name if self.stays else "the partner accommodation"
            out.append(f"ACCOMMODATION PRICES at {stay_name} (booked separately from the pass, at extra cost; breakfast and dinner included). "
                       f"Rooms are priced per room, per night. Twin sharing = 2 guests share a room and each pays half; single room = one guest pays the whole room.")
            for r in rooms:
                out.append(f"ROOM {r['name']}" + (f" ({r['note']})" if r.get("note") else "")
                           + f": {inr(r['rate'])} per room, per night. Twin sharing: {inr(r['twin_night'])} per person, per night = {inr(r['shared'])} per person for {n} nights. "
                           f"Single room: {inr(r['rate'])} per night = {inr(r['solo'])} for {n} nights.")
            combo = self._combo()
            if combo["rows"]:
                name = combo["pass"].name
                out.append(f"PASS + ACCOMMODATION ({name} plus a room for {n} nights, per person):")
                for r in combo["rows"]:
                    if combo["off"]:
                        out.append(f"- {r['name']}, twin sharing: {inr(r['twin_now'])} per person with the Pre-sale discount (normally {inr(r['twin'])}). "
                                   f"Single room: {inr(r['single_now'])} with the Pre-sale discount (normally {inr(r['single'])}).")
                    else:
                        out.append(f"- {r['name']}: twin sharing {inr(r['twin'])} per person; single room {inr(r['single'])}.")
                if combo["off"] and f and f.early_bird_ends:
                    out.append(f"PRE-SALE: {inr(combo['off'])} off each {name} booked together with accommodation (single room or twin sharing), "
                               f"for bookings made on or before {nice(f.early_bird_ends, year=True)} (\"Book by {nice(f.early_bird_ends)}\"). "
                               f"There is no discount on the pass without accommodation.")
                else:
                    out.append("PRE-SALE: there is no pre-sale discount running now.")
        out.append(f"EXTRAS NOT SOLD ONLINE: {EXTEND_NOTE}")
        for a in self.activities:
            out.append(f"ACTIVITY {a.name} ({a.get_category_display()}): {self._price(a)}; {a.duration}; level {a.level}; "
                       f"when {a.when}" + (f"; age {a.min_age}+" if a.min_age else "") + f". {a.summary}")
        for s in self.stays:
            out.append(f"ACCOMMODATION {s.name} ({s.kind}), {s.distance}: {s.summary} Amenities: {', '.join(s.amenity_list())}.")
        for wk, days in sorted(self.weeks.items()):
            for d in days:
                items = "; ".join((x["time"] + " " if x["time"] else "") + x["item"] for x in d.schedule_list())
                out.append(f"WEEK {wk} {self._day_name(d)}: {items}")
        for g in self.packing:
            out.append(f"PACKING {g.title}: {', '.join(g.item_list())}")
        for q in self.faqs:
            out.append(f"FAQ Q: {q.question} A: {q.answer}")
        return "\n".join(out)

    def ask_ai(self, raw):
        answer, source = ai.ask(raw, self.knowledge(), self.ctx.get("history") or [])
        if not answer:
            return None
        answer, pages = ai.split_links(answer)
        blocks = text_blocks(answer)
        links = [{"label": label, "url": reverse(name)} for label, name in pages]
        if links:
            blocks.append({"type": "links", "items": links})
        return self._reply("ai", blocks,
                           ["What's in the Festival Pass?", "How much is accommodation?", "How do I book?", "Speak to our team"],
                           source or "ai")

    def _rules_sure(self, raw, text, words, reply):
        """True when Barfi's own rules certainly understood the message, so their (instant, exact) answer is used.
        Everything else is read by the AI, which understands what the guest means, follow-ups included."""
        if reply["intent"] == "fallback":
            return False
        n = norm(raw)
        if n in {norm(c) for c in self.ctx.get("chips") or []} or any(n == norm(f.question) for f in self.faqs):
            return True  # a suggestion chip or an FAQ question, word for word
        if self.ctx.get("history") and (text.startswith(FOLLOW_START) or words & REFER):
            return False  # leans on the earlier chat: the rules can't see that
        if self._any(text, PRICE) and (words & QUOTE or re.search(r"\b\d+\b", text)):
            return False  # a price for a group or a room type: the AI works out the exact total
        content = [w for w in words if w not in STOP]
        if words & {"total", "altogether", "overall"} or len([w for w in content if w not in self.vocab and not w.isdigit()]) >= 2:
            return False  # a total, or words the rules don't know (Hinglish, details): they only caught part of it
        if reply["intent"] in SURE_INTENTS and len(content) <= 6:
            return True  # e.g. "what happens on day 3", "list the inclusions", "what can you do for me"
        # e.g. "snowmobile price", "accommodation", "dates". A message of only common words ("is that ok for us?")
        # gave the rules nothing real to match on, so it goes to the AI.
        return 0 < len(content) <= 3

    def fallback(self, text):
        best, _ = self._faq(text)
        sugg = [best.question] if best else []
        return self._reply("fallback", [
            {"type": "text", "text": "I'm not sure I understood that. I can answer questions about the Festival Pass, activities, the 7-day plan, accommodation, travel, prices and booking."},
            {"type": "text", "text": "Or speak to our team directly."},
            {"type": "links", "items": [{"label": "Contact the team", "url": reverse("core:contact")}]},
        ], sugg + ["What's in the Festival Pass?", "Show all activities", "How do I book?"])

    # ---------------- router ----------------
    def respond(self, message):
        """Answer one message and add the exchange to the chat history (ctx["history"]). An empty message (the chat
        opened fresh or restarted) clears the history."""
        raw = (message or "").strip()[:500]
        if not raw:
            reply = self.welcome()
            reply["ctx"] = {"history": [], "package": None, "activity": None}
            return reply
        text = self._fix(norm(raw))
        words = set(text.split())
        reply = self._route(text)
        if ai.allowed() and not self._rules_sure(raw, text, words, reply):
            reply = self.ask_ai(raw) or reply  # AI down or over its daily limit: the rules' answer
        history = list(self.ctx.get("history") or [])
        history.append({"q": raw, "a": blocks_text(reply["blocks"])[:1500]})
        reply["ctx"] = {**(reply.get("ctx") or {}), "history": history[-ai.HISTORY_TURNS:], "chips": reply["suggestions"]}
        return reply

    def _route(self, text):
        """Barfi's own rules: the best structured answer they can find for one message (no AI)."""
        fmt = self._format(text)
        words = set(text.split())

        day, wk = self._day(text), self._week(text)
        if day:
            return self.answer_day(day, fmt, wk)

        if self._any(text, INTENT_WORDS["packing"]) and not self._any(text, ["package", "packages"]):
            ans = self.answer_packing(fmt)
            if ans:
                return ans

        pkgs, acts = self._entities(text)
        if pkgs and acts and not self._any(text, ["party", "parties", "night"]):
            # e.g. "ski pass" matched the package; drop activities that only matched words inside it
            acts = [a for a in acts if not any(set(norm(a.name).split()) & set(norm(p.name).split()) for p in pkgs)] or acts
        if "apres" in words and not self._any(text, ["only", "package", "pass", "plan"]) and not acts:
            acts = [a for a in self.activities if a.slug == "apres-ski-party"]
            pkgs = [p for p in pkgs if p.slug != "apres-only"]

        # "list the inclusions" / "what's in the pass?" / "what's not included?": only that part of the pass, as a list
        # (not the whole pass card with the description, the exclusions and the note)
        if not (pkgs or acts) and (text in {"help", "help me", "menu", "options"} or self._any(text, INTENT_WORDS["help"])):
            return self.answer_help()

        aspect = self._pass_aspect(text, words)
        if aspect and not acts and self.packages:
            return self.answer_pass_part(pkgs[0] if pkgs else self.packages[0], aspect, fmt)

        faq, fscore = self._faq(text)
        strong_faq = fscore >= 6

        profile = self._profile(text)
        if self._any(text, INTENT_WORDS["recommend"]) or (profile and not pkgs and (not acts or profile == "nonskier") and not strong_faq):
            return self.answer_recommend(profile)
        if self._any(text, ["how do i book", "how to book", "how can i book", "booking process", "steps to book"]):
            return self.answer_book()

        if strong_faq and not (pkgs or acts):
            return self.answer_faq(faq)

        # "how much is the pass with a twin room?": the room / Pass + Accommodation prices, not just the pass card
        if self._any(text, PRICE) and self._any(text, ["room", "rooms", "accommodation", "twin", "sharing", "single", "solo", "premium", "executive"]) and not acts:
            return self.answer_stay(fmt if fmt != "short" else "auto")

        cat = self._category(text)
        if acts and not pkgs:
            return self.answer_activities(acts, fmt, text)
        if pkgs and not acts:
            if self._any(text, ["book", "reserve"]) and not self._any(text, ["how"]):
                p = pkgs[0]
                return self._reply("book", [{"type": "links", "items": [{"label": f"Book {p.name}", "url": reverse('bookings:builder') + f'?package={p.slug}'}]}], matched=p.slug)
            return self.answer_packages(pkgs, fmt, text)
        if pkgs and acts:
            return self._reply("mixed", [
                *self.answer_packages(pkgs, "short" if fmt == "auto" else fmt, text)["blocks"],
                *self.answer_activities(acts, "short" if fmt == "auto" else fmt, text)["blocks"],
            ], matched="mixed")

        if self._any(text, INTENT_WORDS["greet"]) and len(words) <= 4:
            return self.welcome()
        if self._any(text, INTENT_WORDS["thanks"]) and len(words) <= 5:
            return self._reply("thanks", [{"type": "text", "text": "Anytime! ❄ Anything else about SOULSKI?"}])

        # follow-ups like "how much is it?" or "book it" use the last thing we talked about
        last_a = next((a for a in self.activities if a.slug == self.ctx.get("activity")), None)
        last_p = next((p for p in self.packages if p.slug == self.ctx.get("package")), None)
        pronoun = bool(words & {"it", "that", "this", "its"}) or len(words) <= 3
        if pronoun and (last_a or last_p) and (self._any(text, PRICE) or self._any(text, ["book", "add", "more", "details"])):
            if self._any(text, ["book", "add"]):
                if last_a:
                    return self._reply("book", [{"type": "links", "items": [{"label": f"Add {last_a.name} to my booking", "url": reverse('bookings:builder') + f'?add={last_a.slug}'}]}])
                return self._reply("book", [{"type": "links", "items": [{"label": f"Book {last_p.name}", "url": reverse('bookings:builder') + f'?package={last_p.slug}'}]}])
            return self.answer_activities([last_a], fmt, text) if last_a else self.answer_packages([last_p], fmt, text)

        if cat or self._any(text, INTENT_WORDS["activities"]):
            return self.answer_activities([], fmt, text, cat)
        if self._any(text, INTENT_WORDS["itinerary"]) or ("days" in words and "how" not in words):
            return self.answer_week(fmt, wk)
        if self._any(text, INTENT_WORDS["packages"]) or fmt == "table":
            return self.answer_packages([], fmt, text)
        if faq and fscore >= 3.5:
            return self.answer_faq(faq)
        if self._any(text, PRICE):
            return self.answer_price(fmt)
        if self._any(text, INTENT_WORDS["stay"]):
            return self.answer_stay(fmt)
        if self._any(text, INTENT_WORDS["book"]):
            return self.answer_book()
        if self._any(text, INTENT_WORDS["human"]):
            return self.answer_human()
        if self._any(text, INTENT_WORDS["dates"]):
            return self.answer_dates()
        if self._any(text, INTENT_WORDS["location"]):
            return self.answer_location(text)
        if faq and fscore >= 2:
            return self.answer_faq(faq)
        return self.fallback(text)
