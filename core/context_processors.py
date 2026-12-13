from catalog.models import Festival, Package


def site(request):
    fest = Festival.current()
    cheapest = Package.objects.active().order_by("price_per_person").first()
    return {
        "festival": fest,
        "from_price": cheapest.price_per_person if cheapest else None,
        # main menu, in the client's order (27 Nov 2026); Sign in follows the list.
        # cta=True is shown as a highlighted button in the desktop bar (the phone menu has its own Book now button)
        "nav": [
            {"label": "Festival Highlight", "name": "catalog:week"},
            {"label": "Accommodation", "name": "catalog:stay"},
            {"label": "Book Now", "name": "bookings:builder", "cta": True},
            {"label": "FAQ", "name": "core:faq"},
            {"label": "Contact", "name": "core:contact"},
        ],
    }
