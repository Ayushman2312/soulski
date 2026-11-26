"""Load or refresh all festival content from data/soulski.json.

    python manage.py load_soulski                 # update from the default file
    python manage.py load_soulski path/to/file.json

Rows are matched by slug (or day number / question / name), so running it again
updates existing content instead of duplicating it.
"""
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import ProtectedError

from catalog.models import FAQ, Activity, Festival, ItineraryDay, LegalPage, Package, PackingGroup, Partner, Pillar, Promise, RoomType, Stay, TeamMember


class Command(BaseCommand):
    help = "Load festival content (packages, activities, stays, days, FAQs...) from a JSON file."

    def add_arguments(self, parser):
        parser.add_argument("path", nargs="?", default=str(Path(settings.BASE_DIR) / "data" / "soulski.json"))

    @transaction.atomic
    def handle(self, *args, path, **opts):
        data = json.loads(Path(path).read_text(encoding="utf-8"))

        fest = data["festival"]
        obj = Festival.current()
        if obj:
            for k, v in fest.items():
                setattr(obj, k, v)
            obj.save()
        else:
            Festival.objects.create(**fest)

        def upsert(model, rows, key, prune=False):
            for row in rows:
                model.objects.update_or_create(**{key: row[key]}, defaults={k: v for k, v in row.items() if k != key})
            if prune and rows:
                for old in model.objects.exclude(**{f"{key}__in": [r[key] for r in rows]}):
                    try:
                        old.delete()
                    except ProtectedError:  # e.g. a package that existing bookings still point to
                        self.stdout.write(self.style.WARNING(f"Kept {model.__name__} '{old}': it is still used by bookings"))
            return len(rows)

        def load_days(rows):
            # a day is identified by (week, number); days no longer in the file are removed
            keep = []
            for row in rows:
                week, number = row.get("week", 1), row["number"]
                obj, _ = ItineraryDay.objects.update_or_create(
                    week=week, number=number, defaults={k: v for k, v in row.items() if k not in ("week", "number")})
                keep.append(obj.pk)
            if rows:
                ItineraryDay.objects.exclude(pk__in=keep).delete()
            return len(rows)

        counts = {
            "packages": upsert(Package, data.get("packages", []), "slug", prune=True),
            "room types": upsert(RoomType, data.get("rooms", []), "slug", prune=True),
            "activities": upsert(Activity, [{**r, "room": RoomType.objects.filter(slug=r["room"]).first() if r.get("room") else None}
                                            for r in data.get("activities", [])], "slug"),
            "stays": upsert(Stay, data.get("stays", []), "slug", prune=True),
            "days": load_days(data.get("days", [])),
            "faqs": upsert(FAQ, data.get("faqs", []), "question", prune=True),
            "team": upsert(TeamMember, data.get("team", []), "name"),
            "partners": upsert(Partner, data.get("partners", []), "name"),
            "promises": upsert(Promise, data.get("promises", []), "title"),
            "legal": upsert(LegalPage, data.get("legal", []), "slug"),
            "pillars": upsert(Pillar, data.get("pillars", []), "order"),
            "packing groups": upsert(PackingGroup, data.get("packing", []), "order"),
        }
        self.stdout.write(self.style.SUCCESS("Loaded " + ", ".join(f"{v} {k}" for k, v in counts.items())))
