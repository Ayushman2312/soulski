import logging

from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from catalog.models import FAQ, LegalPage, Package, Partner, Promise, Stay, TeamMember

from catalog.views import activity_groups, rooms_with_prices, week_plan

from .forms import ContactForm
from .tasks import queue, send_contact_email

log = logging.getLogger(__name__)

# The SOULSKI highlight, as an explore grid: six tiles (3 x 2), each showing what's inside and where to read more.
# The client's four parts (Adventure, Wellness, Après Ski, Culture) with skiing given its own tile and the stay added.
# Images are placeholders until the client's AI images arrive.
HIGHLIGHTS = [
    {"key": "ski", "title": "Ski & Snowboard", "image": "img/photos/s-powder.jpg", "url": "catalog:week", "cta": "See the week",
     "line": "Four days on the snow with a personal instructor and all the gear, from first lessons to guided runs up Apharwat.",
     "items": ["Skiing", "Snowboarding", "Personal instructor", "Gear included"]},
    {"key": "adventure", "title": "Adventure", "image": "img/photos/a-snowmobile.jpg", "url": "bookings:builder", "cta": "Add to my booking",
     "line": "Go further on ice, quad or snowmobile, between your ski days.",
     "items": ["Snowmobile", "ATV ride", "Ice skating"]},
    {"key": "wellness", "title": "Wellness", "image": "img/photos/s-yoga.jpg", "url": "catalog:week", "cta": "See the week",
     "line": "Slow mornings before the slopes, so your body is ready and your head is clear.",
     "items": ["Snow yoga", "Sound meditation"]},
    {"key": "apres", "title": "Après Ski", "image": "img/photos/s-apres.jpg", "url": "catalog:week", "cta": "See the week",
     "line": "When the lifts close, the evening starts: fire, music and the people you rode with.",
     "items": ["Bonfire nights", "Live music", "Community games", "The grand après ski party"]},
    {"key": "culture", "title": "Culture", "image": "img/photos/b10-hands.jpg", "url": "catalog:week", "cta": "See the week",
     "line": "A taste of Kashmir: its music, its dance and its most famous feast.",
     "items": ["Kashmiri folk music & dance", "Traditional Wazwan dinner"]},
    {"key": "stay", "title": "Stay", "image": "img/stay/grand-mumtaz-exterior-1.webp", "url": "catalog:stay", "cta": "See the stay",
     "line": "Not included in any pass. Festival Pass guests can book a room at Grand Mumtaz Resorts Gulmarg separately, at an extra cost, with breakfast and dinner.",
     "items": ["Premium Room", "Premium Executive Room", "Breakfast & dinner"]},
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
        "highlights": HIGHLIGHTS,
        "marquee": MARQUEE,
        "days": plan["days"],
        "weeks": plan["weeks"],
        "week": plan["week"],
        "stays": Stay.objects.all()[:3],
        "rooms": rooms_with_prices(),
    })


def about(request):
    return render(request, "core/about.html", {
        "packages": Package.objects.all(),
        "team": TeamMember.objects.all(), "partners": Partner.objects.all(),
        "promises": Promise.objects.filter(kind=Promise.PROMISE),
    })


def safety(request):
    return render(request, "core/safety.html", {
        "safety": Promise.objects.filter(kind=Promise.SAFETY), "promises": Promise.objects.filter(kind=Promise.PROMISE),
        "faqs": FAQ.objects.for_pages().filter(category__in=["safety", "travel"]),
    })


def faq(request):
    # Every question, whatever its placement: the home page no longer has FAQs, so this page is the one home for all of them.
    groups = []
    for key, label in FAQ.CATEGORIES:
        rows = list(FAQ.objects.filter(category=key))
        if rows:
            groups.append({"key": key, "label": label, "items": rows})
    return render(request, "core/faq.html", {"groups": groups})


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
