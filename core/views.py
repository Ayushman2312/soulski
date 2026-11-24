import logging

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from catalog.models import FAQ, LegalPage, Package, PackingGroup, Partner, Pillar, Promise, Stay, TeamMember

from catalog.views import activity_groups, week_plan

from .forms import ContactForm
from .tasks import queue, send_contact_email

log = logging.getLogger(__name__)


def home(request):
    cats = activity_groups(addons_only=True)
    plan = week_plan(request)
    days = plan["days"]
    packages = list(Package.objects.all())
    pillars = list(Pillar.objects.all())
    return render(request, "core/home.html", {
        "packages": packages,
        # the snowflake only switches between passes that cover at least one arm
        "offer_pkg": next((p for p in packages if p.early_bird), None),
        "snow_packages": [p for p in packages if any(p.slug in pl.package_list() for pl in pillars)],
        "terms": LegalPage.objects.filter(slug="terms").first(),
        "packing": PackingGroup.objects.all(),
        "full": Package.objects.filter(is_popular=True).first() or Package.objects.order_by("-price_per_person").first(),
        "categories": cats,
        "pillars": Pillar.objects.all(),
        "day1": days[0] if days else None,
        "days": days[1:],
        "weeks": plan["weeks"],
        "week": plan["week"],
        "stays": Stay.objects.all()[:3],
        "faqs": FAQ.objects.for_home(),
        "faq_groups": FAQ.CATEGORIES,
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
    groups = []
    for key, label in FAQ.CATEGORIES:
        rows = list(FAQ.objects.for_pages().filter(category=key))
        if rows:
            groups.append({"key": key, "label": label, "items": rows})
    return render(request, "core/faq.html", {"groups": groups})


def contact(request):
    form = ContactForm(request.POST or None, initial={"email": getattr(request.user, "email", "")} if request.user.is_authenticated else None)
    if request.method == "POST" and form.is_valid():
        msg = form.save()  # saved in the admin either way; the team email goes out in the background
        queue(send_contact_email, msg.pk)
        messages.success(request, "Thank you. Your message is with the team and we'll reply within a day.")
        return redirect("core:contact")
    return render(request, "core/contact.html", {"form": form})


def legal(request, slug):
    return render(request, "core/legal.html", {"page": get_object_or_404(LegalPage, slug=slug), "pages": LegalPage.objects.all()})


def not_found(request, exception=None):
    return render(request, "core/404.html", status=404)
