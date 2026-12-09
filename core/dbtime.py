"""MySQL time zone tables (9 Dec 2026).

With USE_TZ on, Django asks MySQL to turn stored UTC times into Asia/Kolkata with CONVERT_TZ(..., 'UTC',
'Asia/Kolkata'). MySQL can only do that once its time zone tables are loaded; until then it returns NULL, and:
  * the admin's date bar (date_hierarchy on Payments and Payment links) crashed the page with "Database returned an
    invalid datetime value. Are time zone definitions for your database installed?";
  * __date / __year / Trunc lookups quietly match nothing.

The real fix is on the server, once (deploy/deploy.sh now does it by itself, DEPLOY.md step B4):
    mysql_tzinfo_to_sql /usr/share/zoneinfo | mysql -u root mysql
This module is the safety net: the admin hides the date bar instead of crashing, and `manage.py migrate` / `check
--database default` warn (core.W001) until the tables are there.
"""
from django.conf import settings
from django.core import checks
from django.db import connections

_ok = {}


def time_zones_ok(alias="default"):
    """True unless this is MySQL without its time zone tables. Remembered per process once it is known."""
    if alias in _ok:
        return _ok[alias]
    conn = connections[alias]
    if conn.vendor != "mysql" or not settings.USE_TZ:
        _ok[alias] = True
        return True
    with conn.cursor() as cur:
        cur.execute("SELECT CONVERT_TZ('2000-01-01 00:00:00', 'UTC', %s)", [settings.TIME_ZONE])
        _ok[alias] = cur.fetchone()[0] is not None
    return _ok[alias]


class SafeDateHierarchy:
    """ModelAdmin mixin: keep date_hierarchy, but hide the date bar while MySQL can't convert time zones."""

    def get_changelist_instance(self, request):
        cl = super().get_changelist_instance(request)
        if cl.date_hierarchy and not time_zones_ok():
            cl.date_hierarchy = None
        return cl


@checks.register(checks.Tags.database)
def mysql_time_zone_tables(app_configs, databases=None, **kwargs):
    out = []
    for alias in databases or []:
        try:
            ok = time_zones_ok(alias)
        except Exception:  # database not reachable: other checks say so
            continue
        if not ok:
            out.append(checks.Warning(
                f"MySQL can't convert times to {settings.TIME_ZONE}: its time zone tables aren't loaded.",
                hint="On the server, as root: mysql_tzinfo_to_sql /usr/share/zoneinfo | mysql -u root mysql "
                     "then restart: systemctl restart soulski-gunicorn soulski-celery",
                id="core.W001",
            ))
    return out
