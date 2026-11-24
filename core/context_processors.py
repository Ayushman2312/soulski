from catalog.models import Festival, Package


def site(request):
    fest = Festival.current()
    cheapest = Package.objects.order_by("price_per_person").first()
    return {
        "festival": fest,
        "from_price": cheapest.price_per_person if cheapest else None,
        "nav": [
            ("The Week", "catalog:week"),
            ("Activities", "catalog:activities"),
            ("Stay", "catalog:stay"),
            ("Packages", "catalog:packages"),
            ("About", "core:about"),
            ("FAQ", "core:faq"),
        ],
    }
