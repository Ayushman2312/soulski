#!/usr/bin/env bash
# Update the live site with the latest code from GitHub. Run on the VPS as root:
#
#   bash /srv/soulski/deploy/deploy.sh             # code changes only
#   bash /srv/soulski/deploy/deploy.sh --content   # also reload text, prices, FAQs etc. from data/soulski.json
#
# --content overwrites anything edited in /admin/ for packages, activities, stays, days, FAQs and
# policies with what is in data/soulski.json. Bookings, guests and messages are never touched.
set -euo pipefail

APP=/srv/soulski
cd "$APP"

echo "==> Pulling the latest code"
git pull --ff-only

echo "==> Installing Python packages"
.venv/bin/pip install --quiet -r requirements.txt

echo "==> MySQL time zone tables (the admin's date filters need them; loaded once)"
if [[ "$(mysql -N -B -e "SELECT CONVERT_TZ('2000-01-01 00:00:00','UTC','Asia/Kolkata')" 2>/dev/null || true)" == "NULL" ]]; then
  { mysql_tzinfo_to_sql /usr/share/zoneinfo 2>/dev/null | mysql -u root mysql && echo "    loaded"; } || echo "    could not load them: see DEPLOY.md, step B4"
fi

echo "==> Database migrations"
.venv/bin/python manage.py migrate --noinput

if [[ "${1:-}" == "--content" ]]; then
  echo "==> Loading content from data/soulski.json"
  .venv/bin/python manage.py load_soulski
fi

echo "==> Private folder for payment screenshots and pass images (written by the website, never served by Nginx)"
mkdir -p "$APP/private_media"
chown -R www-data:www-data "$APP/private_media"
chmod 750 "$APP/private_media"

echo "==> Collecting static files"
.venv/bin/python manage.py collectstatic --noinput

echo "==> Django checks"
.venv/bin/python manage.py check --deploy --fail-level ERROR

echo "==> Restarting the website and the email worker"
systemctl restart soulski-gunicorn soulski-celery
sleep 2
systemctl is-active --quiet soulski-gunicorn && echo "    website: running" || { echo "    website: NOT running, see: journalctl -u soulski-gunicorn -n 50"; exit 1; }
systemctl is-active --quiet soulski-celery && echo "    emails:  running" || { echo "    emails: NOT running, see: journalctl -u soulski-celery -n 50"; exit 1; }

echo "Done. The site is live with the latest code."
