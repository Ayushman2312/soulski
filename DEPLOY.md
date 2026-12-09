# Deploying SOULSKI to a Hostinger VPS

How the live site runs:

```
Visitor ──HTTPS──▶ Nginx ──unix socket──▶ Gunicorn (Django)  ──▶ MySQL
                     │                         │
                     └─ /static/ files          └─ queues emails ──▶ Redis ──▶ Celery worker ──SMTP──▶ inbox
```

- **Nginx** handles HTTPS and serves CSS, JS and images directly.
- **Gunicorn** runs the Django site.
- **MySQL** stores everything.
- **Redis + Celery** send every email in the background: sign-in codes, booking confirmations, team alerts and contact messages. Failed sends are retried up to 5 times.

**Who does what on the server:**
- **You:** log in and run every command as **root**.
- **The code** lives in **`/srv/soulski`**. Not `/root`: Nginx isn't allowed to read inside `/root`.
- **The website and the email worker** run as **`www-data`**, a system account Ubuntu already has, so you don't create any user. If the website ever had a bug, it couldn't act as root.

Placeholders used below. Replace them everywhere:

| Placeholder | Example |
|---|---|
| `your-domain.com` | `soulski.in` |
| `YOUR.SERVER.IP` | the IP shown in Hostinger hPanel → VPS |

**Before you start, have these ready:**
- **The VPS:** Hostinger **KVM 1** (or larger) with **Ubuntu 24.04**. In hPanel: VPS → OS & Panel → Operating System → *Ubuntu 24.04 (plain)*.
- **The domain:** access to the domain's DNS.
- **SMTP login** for the sending mailbox (`soulski@socialskiclub.com`). For Google Workspace, create an *App Password* at myaccount.google.com → Security → App passwords.

---

## Part A · GitHub (done)

The code is in the private repository **github.com/Ayushman2312/soulski**, branch `main`. To send changes from your PC:

```powershell
git add .
git commit -m "Describe the change"
git push
```

The server reads this private repo with a **deploy key**: a key that can only read this one repository (step B6). You don't need to give the server your GitHub password or a token.

---

## Part B · First-time server setup (once, as root)

Log in with `ssh root@YOUR.SERVER.IP` (hPanel → VPS → **SSH access** shows the details). Every command below runs as root.

### B1. Update the server, set the time zone, add swap

```bash
apt update && apt -y upgrade
timedatectl set-timezone Asia/Kolkata
# 2 GB swap so installs and MySQL never run out of memory on a small plan
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab
```

### B2. Install everything the site needs

```bash
apt -y install python3-venv python3-dev build-essential git nginx mysql-server redis-server certbot python3-certbot-nginx ufw
```

### B3. Firewall: allow only SSH, HTTP and HTTPS

```bash
ufw allow OpenSSH
ufw allow 'Nginx Full'
ufw --force enable
```

Redis and MySQL only listen on 127.0.0.1 by default, so they are not reachable from the internet.

### B4. MySQL database

```bash
mysql_secure_installation      # answer Y to the questions
mysql
```

Inside the MySQL prompt (pick a strong password and keep it for step B9):

```sql
CREATE DATABASE soulski CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'soulski'@'localhost' IDENTIFIED BY 'CHOOSE-A-STRONG-DB-PASSWORD';
GRANT ALL PRIVILEGES ON soulski.* TO 'soulski'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

(`soulski` here is only a MySQL login, not a Linux user.)

Load MySQL's time zone tables, so it can show times in India time (the admin's date filters need this; without it the
Payments page fails with "Are time zone definitions for your database installed?"). `deploy.sh` also does this if missing:

```bash
mysql_tzinfo_to_sql /usr/share/zoneinfo | mysql -u root mysql
```

### B5. Redis (the email queue)

```bash
systemctl enable --now redis-server
redis-cli ping                 # should answer PONG
```

### B6. Deploy key: let the server read the private GitHub repo

```bash
ssh-keygen -t ed25519 -C "soulski-vps-deploy" -f /root/.ssh/soulski_deploy -N ""
cat /root/.ssh/soulski_deploy.pub
```

Copy the line it prints. Then, on GitHub, open **github.com/Ayushman2312/soulski → Settings → Deploy keys → Add deploy key**:
- **Title:** `Hostinger VPS`
- **Key:** paste the line
- **Allow write access:** leave **unticked**, so the server can only read

Back on the server:

```bash
cat >> /root/.ssh/config <<'EOF'
Host github-soulski
    HostName github.com
    User git
    IdentityFile /root/.ssh/soulski_deploy
    IdentitiesOnly yes
EOF
chmod 600 /root/.ssh/config
ssh -T github-soulski          # type "yes" once; expect: "Hi Ayushman2312/soulski! You've successfully authenticated"
```

### B7. Get the code

```bash
git clone git@github-soulski:Ayushman2312/soulski.git /srv/soulski
cd /srv/soulski
```

From now on, the project is always in **`/srv/soulski`** (`cd /srv/soulski`).

### B8. Python environment

```bash
cd /srv/soulski
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
```

### B9. The `.env` file (secrets stay on the server only)

```bash
cd /srv/soulski
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(64))"     # copy this for DJANGO_SECRET_KEY
nano .env
```

Fill in these values, then save with Ctrl+O and Enter, and exit with Ctrl+X:
- `DJANGO_SECRET_KEY`
- `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` (your domain and server IP)
- `DB_PASSWORD` (from B4)
- `CELERY_BROKER_URL=redis://127.0.0.1:6379/0`
- the `EMAIL_*` lines
- `SITE_URL` (e.g. `https://your-domain.com`, no trailing slash): canonical links, social cards, sitemap and structured data use it
- optional: `GOOGLE_SITE_VERIFICATION`, `BING_SITE_VERIFICATION` and `INDEXNOW_KEY` (see `.env.example`). After a content change, `python manage.py indexnow` tells Bing to re-crawl

Then let only root and the website read it:

```bash
chown root:www-data .env
chmod 640 .env
```

### B10. Set up the database and content

```bash
cd /srv/soulski
.venv/bin/python manage.py migrate
.venv/bin/python manage.py load_soulski          # loads text, prices, FAQs etc. from data/soulski.json
.venv/bin/python manage.py collectstatic --noinput
.venv/bin/python manage.py createsuperuser       # your login for /admin/
.venv/bin/python manage.py check --deploy
```

`check --deploy` warns about HSTS until step B14. That's expected.

### B11. Start the website and the email worker

```bash
cp /srv/soulski/deploy/systemd/soulski-gunicorn.service /etc/systemd/system/
cp /srv/soulski/deploy/systemd/soulski-celery.service   /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now soulski-gunicorn soulski-celery
systemctl status soulski-gunicorn soulski-celery --no-pager   # both "active (running)"; press q to leave
```

### B12. Nginx

```bash
cp /srv/soulski/deploy/nginx/soulski.conf /etc/nginx/sites-available/soulski
sed -i 's/your-domain.com/YOUR-REAL-DOMAIN/g' /etc/nginx/sites-available/soulski
ln -s /etc/nginx/sites-available/soulski /etc/nginx/sites-enabled/soulski
rm -f /etc/nginx/sites-enabled/default
nginx -t && systemctl reload nginx
```

### B13. Domain and HTTPS

1. **Point the domain at the server.** In your domain's DNS (hPanel → Domains → DNS / Nameservers, or your registrar), set:
   - an **A record** for `@` → `YOUR.SERVER.IP`
   - an **A record** for `www` → `YOUR.SERVER.IP`
   - an **A record** for `soulski` on socialskiclub.com → `YOUR.SERVER.IP` (the landing page, soulski.socialskiclub.com)

   Then wait until `ping your-domain.com` shows the server IP.
2. **Get the free certificate:**

   ```bash
   certbot --nginx -d your-domain.com -d www.your-domain.com -d soulski.socialskiclub.com --redirect -m soulski@socialskiclub.com --agree-tos -n
   certbot renew --dry-run        # checks automatic renewal
   ```

   The landing page needs nothing else: the same app answers on soulski.socialskiclub.com and shows only the
   landing page there (`LANDING_HOSTS` in `.env`; any other path on it redirects to the main site). Its explainer
   video is set in `VIDEO` at the top of `core/landing.py`.

### B14. Final hardening (once HTTPS works on both addresses)

```bash
sed -i 's/^SECURE_HSTS_SECONDS=.*/SECURE_HSTS_SECONDS=31536000/' /srv/soulski/.env
systemctl restart soulski-gunicorn
```

### B15. Test it end to end

- Open `https://your-domain.com`. The intro, pages and images should load.
- **Sign in** with your email. The 6-digit code should arrive within seconds. That proves Redis, Celery and SMTP all work.
- **Make a test booking.** You get the confirmation email, and `TEAM_EMAIL` gets the alert. Delete the test booking in `/admin/` afterwards so it doesn't hold a place in the 25-guest batch.
- **Before launch:** set `"is_sample": false` in `data/soulski.json` (the "sample content" notice), deploy with `--content`, and add the real Grand Mumtaz photos (`static/img/stay/grand-mumtaz-1.jpg` … `-6.jpg`).

---

## Part C · Updating the site later

**On your PC**, after making changes: run `git add .`, `git commit -m "…"` and `git push`.

**On the server**, then run one of these as root:

```bash
bash /srv/soulski/deploy/deploy.sh                 # code changes
bash /srv/soulski/deploy/deploy.sh --content       # also reload data/soulski.json (prices, FAQs, itinerary…)
```

`deploy.sh` does all of the following:
1. Pulls from GitHub
2. Installs packages
3. Runs migrations
4. Collects static files
5. Restarts the site and the email worker

It then reports whether both are running. Because CSS and JS file names change with each build, visitors always get the new version.

> `--content` overwrites admin edits to packages, activities, stays, days, FAQs and policies with what's in `data/soulski.json`. Bookings, guests and messages are never touched.

---

## Part D · Everyday commands (as root)

| Task | Command |
|---|---|
| Website logs | `journalctl -u soulski-gunicorn -f` |
| Email worker logs | `journalctl -u soulski-celery -f` |
| Nginx errors | `tail -f /var/log/nginx/soulski.error.log` |
| Restart the website | `systemctl restart soulski-gunicorn` |
| Restart emails | `systemctl restart soulski-celery` |
| Is the worker alive? | `cd /srv/soulski && .venv/bin/celery -A soulski inspect ping` |
| Django shell | `cd /srv/soulski && .venv/bin/python manage.py shell` |

### Daily database backup (once)

```bash
mkdir -p /root/backups
cat > /root/.my.cnf <<'EOF'
[mysqldump]
user=soulski
password=YOUR-DB-PASSWORD
EOF
chmod 600 /root/.my.cnf
( crontab -l 2>/dev/null; echo '30 2 * * * mysqldump --single-transaction soulski | gzip > /root/backups/soulski-$(date +\%F).sql.gz && find /root/backups -name "*.sql.gz" -mtime +14 -delete' ) | crontab -
```

This keeps the last 14 days. Download a copy now and then (e.g. with WinSCP), or turn on Hostinger's weekly VPS backups too.

---

## Part E · Optional: deploy automatically on every push

GitHub → repository → **Settings → Secrets and variables → Actions → New repository secret**:
- `VPS_HOST` = `YOUR.SERVER.IP`
- `VPS_USER` = `root`
- `VPS_SSH_KEY` = a **private** key whose public half is in `/root/.ssh/authorized_keys` on the server. Make a separate key pair just for this.

Then add `.github/workflows/deploy.yml`:

```yaml
name: Deploy
on:
  push:
    branches: [main]
jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: appleboy/ssh-action@v1
        with:
          host: ${{ secrets.VPS_HOST }}
          username: ${{ secrets.VPS_USER }}
          key: ${{ secrets.VPS_SSH_KEY }}
          script: bash /srv/soulski/deploy/deploy.sh
```

---

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| **`cd: /srv/soulski: No such file or directory`** | Step B7 (clone) hasn't been done yet. |
| **502 Bad Gateway** | Gunicorn isn't running: `journalctl -u soulski-gunicorn -n 50`. Usually a typo in `.env`, or `.env` not readable by www-data (redo the `chown`/`chmod` in B9). |
| **"CSRF verification failed" / a "Let's try that again" page** | Run `journalctl -u soulski-gunicorn \| grep "CSRF failed"`: each line gives the reason. *Origin checking failed*: add the address shown to `DJANGO_CSRF_TRUSTED_ORIGINS` (`SITE_URL` and its www. form are trusted automatically) and check Nginx sends `X-Forwarded-Proto`. *CSRF cookie not set*: the guest's browser blocks cookies (often an in-app browser). *Token incorrect*: an old page; the guest is sent back to it to try again. |
| **Admin page: "Are time zone definitions for your database installed?"** | MySQL's time zone tables are missing: `mysql_tzinfo_to_sql /usr/share/zoneinfo \| mysql -u root mysql`, then `systemctl restart soulski-gunicorn soulski-celery`. |
| **400 Bad Request** | The domain is missing from `DJANGO_ALLOWED_HOSTS` in `.env`. Restart Gunicorn after fixing. |
| **Pages load but no styling** | Run `.venv/bin/python manage.py collectstatic --noinput` in `/srv/soulski` again. |
| **Sign-in code never arrives** | `journalctl -u soulski-celery -n 50`. Wrong SMTP password, or Gmail needs an App Password. |
| **MySQL "Access denied" / "caching_sha2"** | Check `DB_*` in `.env`. The `cryptography` package must be installed (it's in `requirements.txt`). |
| **`git pull` asks for a password** | The clone isn't using the deploy key. Run `git remote -v` in `/srv/soulski` and it must show `git@github-soulski:…`. |
