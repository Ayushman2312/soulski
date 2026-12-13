import logging

from django.contrib.staticfiles import finders
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from catalog.models import FAQ, Activity, LegalPage, Package, PackingGroup, Stay

from catalog.views import activity_groups, rooms_with_prices, week_plan

from .forms import ContactForm
from .tasks import queue, send_contact_email

log = logging.getLogger(__name__)

# SOULSKI highlights: the client's four parts, wording and order (28 Nov 2026), word for word.
# The home page shows one card per highlight; each card opens its own page (/highlights/<slug>/) with a hero
# and a detail section. Each item is {label, icon, image} (+ optional selectable levels); icons come from the {% icon %} set
# in core/templatetags/soulski.py.
# Photos are the client's set of 1 Dec 2026 (c-*.webp); 3 Dec 2026 replaced the après (bonfire cover, grand après party,
# post-dinner lounge), snowmobile, ATV, sound meditation and spa photos with the client's own shots: card covers are 3:4 crops (phones get a wide version, see
# PHONE_PHOTOS in core/templatetags/soulski.py); item photos are wide crops for the 16:10 item cards.
HIGHLIGHTS = [
    {"slug": "adventure", "title": "Adventure", "image": "img/photos/c-atv-tall.webp", "cta": "Add to my booking", "book": True,
     "line": "Beginner and intermediate skiers and snowboarders learn one-on-one with our professional instructors. "
             "Pros head out for guided Phase 2 or backcountry runs. Take the adrenaline further with our additional snow experiences.",
     "items": [{"label": "Skiing & Snowboarding", "icon": "mountain", "image": "img/photos/c-skiing-wide.webp",
                "levels": ["Beginner", "Intermediate", "Expert"]}, {"label": "Ice Skating", "icon": "skate", "image": "img/photos/c-skating-wide.webp"},
               {"label": "Snowmobile Rides", "icon": "snow", "image": "img/photos/c-snowmobile-wide.webp"},
               {"label": "ATV Ride", "icon": "car", "image": "img/photos/c-atv-wide.webp"}]},  # client, 6 Dec 2026
    {"slug": "wellness", "title": "Wellness", "image": "img/photos/c-snowyoga-tall.webp",
     "line": "Slow down, recharge and reconnect with yourself through mindful experiences surrounded by the Himalayan snow.",
     "items": [{"label": "Snow Yoga", "icon": "spa", "image": "img/photos/c-snowyoga-wide.webp"}, {"label": "Sound Meditation", "icon": "music", "image": "img/photos/c-yoga-wide.webp"},
               {"label": "Spa & Massage", "icon": "sparkle", "image": "img/photos/a-spa.jpg"}]},
    {"slug": "culture", "title": "Culture", "image": "img/photos/c-sufi-tall.webp",
     "line": "Experience the soul of Kashmir through its music, traditions and unforgettable flavours.",
     "items": [{"label": "Kashmiri Sufi Night", "icon": "music", "image": "img/photos/c-sufi-wide.webp"},
               {"label": "Traditional Kashmiri Wazwan Dinner", "icon": "food", "image": "img/photos/c-wazwan-wide.webp"}]},
    # client, 6 Dec 2026: the card cover is the Grand Après Ski Party photo; items in the order party, bonfire, post dinner
    {"slug": "apres-ski", "title": "Après Ski", "image": "img/photos/c-apres-party-tall.webp",
     "line": "The mountain fun doesn’t end when the lifts stop. Come together for evenings filled with music, laughter, games "
             "and unforgettable moments with your SoulSki community.",
     "items": [{"label": "The Grand Après Ski Party", "icon": "music", "image": "img/photos/c-apres-wide.webp"},
               {"label": "Bonfire", "icon": "fire", "image": "img/photos/c-bonfire-wide.webp"},
               {"label": "Post Dinner Après", "icon": "users", "image": "img/photos/c-postdinner-wide.webp"}]},
]

# The client's four films (1 Dec 2026), shown as portrait cards after the highlights. Files in static/video/:
# <slug>-card.mp4 (540x960, muted loop in the card), <slug>.mp4 (1080x1920 with sound, opened on tap), <slug>.jpg (cover).
# Titles describe what each film shows (no small label under them: client, 1 Dec 2026).
# client, 6 Dec 2026: a tap opens the film's Instagram reel (reels 1-4 in card order) instead of the full-screen player.
VIDEOS = [
    {"slug": "soulski-film", "title": "The SoulSki film", "reel": "https://www.instagram.com/reel/DgaRkSvi-4T/"},
    {"slug": "in-the-moment-1", "title": "Up on the ridge", "reel": "https://www.instagram.com/reel/DgR2TZYIdHa/"},
    {"slug": "in-the-moment-2", "title": "Snow to sundown", "reel": "https://www.instagram.com/reel/DgUVhuNIv2m/"},
    {"slug": "in-the-moment-3", "title": "Fire and snow", "reel": "https://www.instagram.com/reel/DgXA77GIw0_/"},
]

# The scrolling strip under the cover: the client's list, in their order (26 Nov 2026). Title and photo only.
# Photos: the client's set of 1 Dec 2026, square crops (the strip shows them as small circles).
MARQUEE = [
    ("Skiing / Snowboarding Lessons", "img/photos/c-skiing-sq.webp"),
    ("Backcountry Skiing", "img/photos/c-backcountry-sq.webp"),
    ("Snowmobile Ride", "img/photos/c-snowmobile-sq.webp"),
    ("ATV Ride", "img/photos/c-atv-sq.webp"),
    ("Ice Skating", "img/photos/c-skating-sq.webp"),
    ("Après Ski", "img/photos/c-apres-sq.webp"),
    ("Wellness", "img/photos/c-snowyoga-sq.webp"),
    ("Local Culture & Food", "img/photos/c-wazwan-sq.webp"),
]


def home_addons():
    """Every paid add-on for the home "Add what moves you." list, each as its own row (client, 28 Nov 2026).
    Extra ski / snowboard days and extra nights are no longer sold (client, 1 Dec 2026): the template shows a line
    pointing to Contact instead, and those activities are inactive in data/soulski.json."""
    acts = list(Activity.objects.filter(is_active=True, is_addon=True))
    return [{"label": "Snow experiences", "items": acts}] if acts else []


def home(request):
    cats = activity_groups(addons_only=True)
    plan = week_plan(request)
    packages = list(Package.objects.active())
    return render(request, "core/home.html", {
        "packages": packages,
        "offer_pkg": next((p for p in packages if p.early_bird), None),
        "terms": LegalPage.objects.filter(slug="terms").first(),
        "full": Package.objects.active().filter(is_popular=True).first() or Package.objects.active().order_by("-price_per_person").first(),
        "categories": cats,
        "addons": home_addons(),
        "highlights": HIGHLIGHTS,
        "videos": [{**v, "card": f"video/{v['slug']}-card.mp4", "poster": f"video/{v['slug']}.jpg"}
                   for v in VIDEOS],
        "marquee": MARQUEE,
        "days": plan["days"],
        "weeks": plan["weeks"],
        "week": plan["week"],
        "stays": Stay.objects.all()[:3],
        "rooms": rooms_with_prices(),
    })



def highlight(request, slug):
    """One SOULSKI highlight: a hero and a detail section (client, 28 Nov 2026)."""
    i = next((n for n, h in enumerate(HIGHLIGHTS) if h["slug"] == slug), None)
    if i is None:
        raise Http404("No such highlight")
    return render(request, "core/highlight.html", {
        "h": HIGHLIGHTS[i], "index": i + 1, "count": len(HIGHLIGHTS),
        "others": [h for h in HIGHLIGHTS if h["slug"] != slug],
    })

def about(request):
    # client, 30 Nov 2026: the founder's photo goes beside the story; drop the file in and it shows up
    photo = "img/people/mihir-golani.jpg"
    return render(request, "core/about.html", {"founder_photo": photo if finders.find(photo) else ""})


def faq(request):
    # Every question, whatever its placement: the home page no longer has FAQs, so this page is the one home for all of them.
    groups = []
    for key, label in FAQ.CATEGORIES:
        rows = list(FAQ.objects.filter(category=key))
        if rows:
            groups.append({"key": key, "label": label, "items": rows})
    return render(request, "core/faq.html", {"groups": groups, "packing": PackingGroup.objects.all()})


def contact(request):
    form = ContactForm(request.POST or None, initial={"email": getattr(request.user, "email", "")} if request.user.is_authenticated else None)
    if request.method == "POST" and form.is_valid():
        msg = form.save()  # saved in the admin either way; the team email goes out in the background
        queue(send_contact_email, msg.pk)
        # the page shows its own "message sent" panel in place of the form
        return redirect(reverse("core:contact") + "?sent=1")
    return render(request, "core/contact.html", {"form": form, "sent": request.method == "GET" and request.GET.get("sent") == "1"})


def legal(request, slug):
    return render(request, "core/legal.html", {"page": get_object_or_404(LegalPage, slug=slug), "pages": LegalPage.objects.all()})


def not_found(request, exception=None):
    return render(request, "core/404.html", {"response_status": 404}, status=404)
