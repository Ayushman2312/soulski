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

Placeholders used below. Replace them everywhere:

| Placeholder | Example |
|---|---|
| `your-domain.com` | `soulski.in` |
| `YOUR.SERVER.IP` | the IP shown in Hostinger hPanel → VPS |
| `YOUR-GITHUB-USER/soulski` | your GitHub username / repository name |

**Before you start, have these ready:**
- **The VPS:** Hostinger **KVM 1** (or larger) with **Ubuntu 24.04**. In hPanel: VPS → OS & Panel → Operating System → *Ubuntu 24.04 (plain)*.
- **The domain:** access to the domain's DNS.
- **SMTP login** for the sending mailbox (`soulski@socialskiclub.com`). For Google Workspace, create an *App Password* at myaccount.google.com → Security → App passwords.

---

## Part A · GitHub: a private repository (on your PC, once)

**A1.** On github.com: **New repository** → name `soulski` → **Private** → do **not** add a README, .gitignore or licence → **Create**.

**A2.** In PowerShell, in the project folder:

```powershell
git init
git add .
git status
```

Check the `git status` list: **`.env`, `db.sqlite3` and `.venv` must NOT appear** (they're in `.gitignore`). Then:

```powershell
git commit -m "SOULSKI website"
git branch -M main
git remote add origin https://github.com/YOUR-GITHUB-USER/soulski.git
git push -u origin main
```

The server reads this private repo with a **deploy key**: a key that can only read this one repository (step B7). You don't need to give the server your GitHub password or a personal token.

---

## Part B · First-time server setup (once)

Run these over SSH. hPanel → VPS → **SSH access** shows the root login (`ssh root@YOUR.SERVER.IP`).

### B1. Update the server, set the time zone, add swap

```bash
apt update && apt -y upgrade
timedatectl set-timezone Asia/Kolkata
# 2 GB swap so builds and MySQL never run out of memory on a small plan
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

### B4. Create the app user

```bash
adduser --disabled-password --gecos "" soulski
usermod -aG www-data soulski
chmod 755 /home/soulski        # lets Nginx read the static files
```

### B5. MySQL database

```bash
mysql_secure_installation      # answer Y to the questions; choose a strong password policy
mysql
```

Inside the MySQL prompt (pick a strong password and keep it for step B10):

```sql
CREATE DATABASE soulski CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'soulski'@'localhost' IDENTIFIED BY 'CHOOSE-A-STRONG-DB-PASSWORD';
GRANT ALL PRIVILEGES ON soulski.* TO 'soulski'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

### B6. Redis (the email queue)

```bash
systemctl enable --now redis-server
redis-cli ping                 # should answer PONG
```

### B7. Deploy key: let the server read the private GitHub repo

```bash
su - soulski
ssh-keygen -t ed25519 -C "soulski-vps-deploy" -f ~/.ssh/soulski_deploy -N ""
cat ~/.ssh/soulski_deploy.pub
```

Copy the line it prints. Then, on GitHub, open the repository → **Settings → Deploy keys → Add deploy key**:
- **Title:** `Hostinger VPS`
- **Key:** paste the line
- **Allow write access:** leave **unticked**, so the server can only read

Back on the server (still as `soulski`):

```bash
cat >> ~/.ssh/config <<'EOF'
Host github-soulski
    HostName github.com
    User git
    IdentityFile ~/.ssh/soulski_deploy
    IdentitiesOnly yes
EOF
chmod 600 ~/.ssh/config
ssh -T github-soulski          # type "yes" once; expect: "Hi YOUR-GITHUB-USER/soulski! You've successfully authenticated"
```

### B8. Get the code

```bash
git clone git@github-soulski:YOUR-GITHUB-USER/soulski.git ~/app
cd ~/app
```

### B9. Python environment

```bash
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
```

### B10. The `.env` file (secrets stay on the server only)

```bash
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(64))"     # copy this for DJANGO_SECRET_KEY
nano .env
```

Fill in these values, then save with Ctrl+O and Enter, and exit with Ctrl+X:
- `DJANGO_SECRET_KEY`
- `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` (your domain and server IP)
- `DB_PASSWORD` (from B5)
- `CELERY_BROKER_URL=redis://127.0.0.1:6379/0`
- the `EMAIL_*` lines

Then lock the file:

```bash
chmod 600 .env
```

### B11. Set up the database and content

```bash
.venv/bin/python manage.py migrate
.venv/bin/python manage.py load_soulski          # loads text, prices, FAQs etc. from data/soulski.json
.venv/bin/python manage.py collectstatic --noinput
.venv/bin/python manage.py createsuperuser       # your login for /admin/
.venv/bin/python manage.py check --deploy
exit                                             # back to root
```

`check --deploy` warns about HSTS until step B15. That's expected.

### B12. Start the website and the email worker (as root)

```bash
cp /home/soulski/app/deploy/systemd/soulski-gunicorn.service /etc/systemd/system/
cp /home/soulski/app/deploy/systemd/soulski-celery.service   /etc/systemd/system/
install -m 440 /home/soulski/app/deploy/sudoers-soulski /etc/sudoers.d/soulski
visudo -c                                                     # must say "parsed OK"
systemctl daemon-reload
systemctl enable --now soulski-gunicorn soulski-celery
systemctl status soulski-gunicorn soulski-celery --no-pager   # both "active (running)"
```

### B13. Nginx

```bash
cp /home/soulski/app/deploy/nginx/soulski.conf /etc/nginx/sites-available/soulski
sed -i 's/your-domain.com/YOUR-REAL-DOMAIN/g' /etc/nginx/sites-available/soulski
ln -s /etc/nginx/sites-available/soulski /etc/nginx/sites-enabled/soulski
rm -f /etc/nginx/sites-enabled/default
nginx -t && systemctl reload nginx
```

### B14. Domain and HTTPS

1. **Point the domain at the server.** In your domain's DNS (hPanel → Domains → DNS / Nameservers, or your registrar), set:
   - an **A record** for `@` → `YOUR.SERVER.IP`
   - an **A record** for `www` → `YOUR.SERVER.IP`

   Then wait until `ping your-domain.com` shows the server IP.
2. **Get the free certificate:**

   ```bash
   certbot --nginx -d your-domain.com -d www.your-domain.com --redirect -m soulski@socialskiclub.com --agree-tos -n
   certbot renew --dry-run        # checks automatic renewal
   ```

### B15. Final hardening (once HTTPS works on both addresses)

```bash
su - soulski -c "sed -i 's/^SECURE_HSTS_SECONDS=.*/SECURE_HSTS_SECONDS=31536000/' ~/app/.env"
systemctl restart soulski-gunicorn
```

### B16. Test it end to end

- Open `https://your-domain.com`. The intro, pages and images should load.
- **Sign in** with your email. The 6-digit code should arrive within seconds. That proves Redis, Celery and SMTP all work.
- **Make a test booking.** You get the confirmation email, and `TEAM_EMAIL` gets the alert. Delete the test booking in `/admin/` afterwards so it doesn't hold a place in the 25-guest batch.
- **Before launch:** set `"is_sample": false` in `data/soulski.json` (the "sample content" notice), deploy with `--content`, and add the real Grand Mumtaz photos (`static/img/stay/grand-mumtaz-1.jpg` … `-6.jpg`).

---

## Part C · Updating the site later

**On your PC**, after making changes:

```powershell
git add .
git commit -m "Describe the change"
git push
```

**On the server**, then run one of these:

```bash
ssh soulski@YOUR.SERVER.IP          # or: ssh root@... then su - soulski
bash ~/app/deploy/deploy.sh                 # code changes
bash ~/app/deploy/deploy.sh --content       # also reload data/soulski.json (prices, FAQs, itinerary…)
```

`deploy.sh` does all of the following:
1. Pulls from GitHub
2. Installs packages
3. Runs migrations
4. Collects static files
5. Restarts the site and the email worker

It then reports whether both are running. Because CSS and JS file names change with each build, visitors always get the new version.

> `--content` overwrites admin edits to packages, activities, stays, days, FAQs and policies with what's in `data/soulski.json`. Bookings, guests and messages are never touched.

To SSH in as `soulski` directly, add your PC's public key to `/home/soulski/.ssh/authorized_keys`. Or keep logging in as root and use `su - soulski`.

---

## Part D · Everyday commands

| Task | Command |
|---|---|
| Website logs | `journalctl -u soulski-gunicorn -f` |
| Email worker logs | `journalctl -u soulski-celery -f` |
| Nginx errors | `tail -f /var/log/nginx/soulski.error.log` |
| Restart the website | `sudo systemctl restart soulski-gunicorn` |
| Restart emails | `sudo systemctl restart soulski-celery` |
| Is the worker alive? | `cd ~/app && .venv/bin/celery -A soulski inspect ping` |
| Django shell | `cd ~/app && .venv/bin/python manage.py shell` |

### Daily database backup (as root, once)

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
- `VPS_USER` = `soulski`
- `VPS_SSH_KEY` = a **private** key whose public half is in `/home/soulski/.ssh/authorized_keys` on the server. Make a separate key pair for this.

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
          script: bash ~/app/deploy/deploy.sh
```

---

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| **502 Bad Gateway** | Gunicorn isn't running: `journalctl -u soulski-gunicorn -n 50`. Usually a typo in `.env`. |
| **400 Bad Request** | The domain is missing from `DJANGO_ALLOWED_HOSTS` in `.env`. Restart Gunicorn after fixing. |
| **Pages load but no styling** | Run `collectstatic` again, and check `chmod 755 /home/soulski`. |
| **Sign-in code never arrives** | `journalctl -u soulski-celery -n 50`. Wrong SMTP password, or Gmail needs an App Password. |
| **MySQL "Access denied" / "caching_sha2"** | Check `DB_*` in `.env`. The `cryptography` package must be installed (it's in `requirements.txt`). |
| **`git pull` asks for a password** | The clone isn't using the deploy key. Run `git remote -v` and it must show `git@github-soulski:…`. |
