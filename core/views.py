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
HIGHLIGHTS = [
    {"slug": "adventure", "title": "Adventure", "image": "img/photos/s-powder.jpg", "cta": "Add to my booking", "book": True,
     "line": "Beginner and intermediate skiers and snowboarders learn one-on-one with our professional instructors. "
             "Pros head out for guided Phase 2 or backcountry runs. Take the adrenaline further with our additional snow experiences.",
     "items": [{"label": "Skiing & Snowboarding", "icon": "mountain", "image": "img/photos/b02-hero.jpg",
                "levels": ["Beginner", "Intermediate", "Expert"]}, {"label": "Ice Skating", "icon": "skate", "image": "img/photos/a-skating.jpg"},
               {"label": "Snowmobile Rides", "icon": "snow", "image": "img/photos/a-snowmobile.jpg"}, {"label": "ATV Rides", "icon": "car", "image": "img/photos/a-atv.jpg"}]},
    {"slug": "wellness", "title": "Wellness", "image": "img/photos/s-yoga.jpg",
     "line": "Slow down, recharge and reconnect with yourself through mindful experiences surrounded by the Himalayan snow.",
     "items": [{"label": "Snow Yoga", "icon": "spa", "image": "img/photos/s-yoga.jpg"}, {"label": "Sound Meditation", "icon": "music", "image": "img/photos/a-sound.jpg"},
               {"label": "Spa & Massage", "icon": "sparkle", "image": "img/photos/a-spa.jpg"}]},
    {"slug": "culture", "title": "Culture", "image": "img/photos/a-wazwan.jpg",
     "line": "Experience the soul of Kashmir through its music, traditions and unforgettable flavours.",
     "items": [{"label": "Kashmiri Sufi Night", "icon": "music", "image": "img/photos/sufi-night.jpg"},
               {"label": "Traditional Kashmiri Wazwan Dinner", "icon": "food", "image": "img/photos/a-wazwan.jpg"}]},
    {"slug": "apres-ski", "title": "Après Ski", "image": "img/photos/s-apres.jpg",
     "line": "The mountain fun doesn’t end when the lifts stop. Come together for evenings filled with music, laughter, games "
             "and unforgettable moments with your SoulSki community.",
     "items": [{"label": "Bonfire Nights", "icon": "sparkle", "image": "img/photos/s-bonfire.jpg"}, {"label": "Community Games", "icon": "group", "image": "img/photos/s-friends.jpg"},
               {"label": "Post Dinner Après", "icon": "users", "image": "img/photos/b09-lodge.jpg"}, {"label": "The Grand Après Ski Party", "icon": "music", "image": "img/photos/b03-hero.jpg"}]},
]

# The client's four films (1 Dec 2026), shown as portrait cards after the highlights. Files in static/video/:
# <slug>-card.mp4 (540x960, muted loop in the card), <slug>.mp4 (1080x1920 with sound, opened on tap), <slug>.jpg (cover).
# Titles describe what each film shows; the small line is the client's own name for it.
VIDEOS = [
    {"slug": "soulski-film", "title": "The SoulSki film", "kicker": "Cinematic promo"},
    {"slug": "in-the-moment-1", "title": "Up on the ridge", "kicker": "In the moment · 01"},
    {"slug": "in-the-moment-2", "title": "Snow to sundown", "kicker": "In the moment · 02"},
    {"slug": "in-the-moment-3", "title": "Fire and snow", "kicker": "In the moment · 03"},
]

# The scrolling strip under the cover: the client's list, in their order (26 Nov 2026). Title and photo only.
MARQUEE = [
    ("Skiing / Snowboarding Lessons", "img/photos/s-powder.jpg"),
    ("Backcountry Skiing", "img/photos/b06-hero.jpg"),
    ("Snowmobile Ride", "img/photos/a-snowmobile.jpg"),
    ("ATV Ride", "img/photos/a-atv.jpg"),
    ("Ice Skating", "img/photos/a-skating.jpg"),
    ("Après Ski", "img/photos/s-apres.jpg"),
    ("Wellness", "img/photos/s-yoga.jpg"),
    ("Local Culture & Food", "img/photos/a-wazwan.jpg"),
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
    packages = list(Package.objects.all())
    return render(request, "core/home.html", {
        "packages": packages,
        "offer_pkg": next((p for p in packages if p.early_bird), None),
        "terms": LegalPage.objects.filter(slug="terms").first(),
        "full": Package.objects.filter(is_popular=True).first() or Package.objects.order_by("-price_per_person").first(),
        "categories": cats,
        "addons": home_addons(),
        "highlights": HIGHLIGHTS,
        "videos": [{**v, "card": f"video/{v['slug']}-card.mp4", "full": f"video/{v['slug']}.mp4", "poster": f"video/{v['slug']}.jpg"}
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
