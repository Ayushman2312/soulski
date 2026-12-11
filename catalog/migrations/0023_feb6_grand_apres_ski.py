"""6th February, both weeks (client, 11 Dec 2026): Week 1 Day 6 and Week 2 Day 2 share one plan.
Content normally comes from data/soulski.json (deploy.sh --content); this updates just these two days on every server."""
from django.db import migrations

NEW = "Snow Yoga\nVisit Phase-1 Gondola\nExtra Ski Day / Snowmobile / ATV Ride / Ice Skating\nGrand Après Ski Party"
OLD = {(1, 6): "Community Games\nThe most awaited Après Ski Party",
       (2, 2): "Snow Yoga\nCommunity Games\nBegin your festival with an Après Ski Party"}


def forward(apps, schema_editor):
    Day = apps.get_model("catalog", "ItineraryDay")
    for week, number in OLD:
        Day.objects.filter(week=week, number=number).update(schedule=NEW)


def backward(apps, schema_editor):
    Day = apps.get_model("catalog", "ItineraryDay")
    for (week, number), schedule in OLD.items():
        Day.objects.filter(week=week, number=number).update(schedule=schedule)


class Migration(migrations.Migration):
    dependencies = [("catalog", "0022_early_bird_ends_inclusive")]
    operations = [migrations.RunPython(forward, backward)]
