# SOULSKI · Himalayan Ski Festival website

Django website for **SOULSKI by Social Ski Club**: packages, paid activities, stays, the 7-day programme, guest accounts with email sign-in codes, booking requests, and **Barfi**, the FAQ chatbot.

Design: *Glacier Glass* layout (glass panels, bento, 3D snowflake, timeline) in the *Deodar Green* palette with Newsreader + Public Sans, the hero entrance from moodboard 01 and the Day 1 route from moodboard 06.

## What's inside

| Area | URL | Notes |
|---|---|---|
| Home | `/` | Hero, who it's for, inclusions, activities, 7-day roadmap, stay, packages, safety, team, promises, how booking works, FAQ, reserve |
| The Week | `/the-week/` | Hour-by-hour schedule for every day |
| Activities | `/activities/`, `/activities/<slug>/` | Adventure, Wellness, Culture, Music. All paid add-ons |
| Accommodation | `/accommodation/` | Rooms, comforts, distance to gondola |
| Packages | `/packages/` | Cards + side-by-side comparison table |
| About, Safety, FAQ, Contact | `/about/`, `/safety/`, `/faq/`, `/contact/` | Contact form is saved and emailed to the team |
| Policies | `/legal/terms/`, `/legal/privacy/`, `/legal/cancellation/` | Drafts: have them reviewed |
| Book | `/book/` | Package + guests + activities, live total. Sign-in happens on submit, the draft is kept |
| Guest account | `/account/` | Sign in with email code, profile, bookings, booking detail with progress |
| Admin | `/admin/` | Edit all content, see bookings, contact messages, chatbot questions |
| Chatbot API | `POST /api/chat/` | Used by the Barfi widget on every page |

## Run it locally (quick preview, no MySQL needed)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env      # then set DB_ENGINE=sqlite and leave EMAIL_HOST empty
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py load_soulski
.venv\Scripts\python manage.py createsuperuser
.venv\Scripts\python manage.py runserver
```

With `EMAIL_HOST` empty, sign-in codes and booking emails are printed in the terminal.

## Production: MySQL + SMTP

1. Create the database (MySQL 8):
   ```sql
   CREATE DATABASE soulski CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   CREATE USER 'soulski'@'localhost' IDENTIFIED BY 'a-strong-password';
   GRANT ALL PRIVILEGES ON soulski.* TO 'soulski'@'localhost';
   ```
2. In `.env`: `DB_ENGINE=mysql` plus `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`.
3. SMTP in `.env`: `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`. For Gmail/Workspace use an **App Password**. Set `DEFAULT_FROM_EMAIL` and `TEAM_EMAIL` (receives booking and contact alerts).
4. Set `DJANGO_DEBUG=false`, a long random `DJANGO_SECRET_KEY`, your domain in `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS`.
5. Then:
   ```powershell
   .venv\Scripts\python manage.py migrate
   .venv\Scripts\python manage.py load_soulski
   .venv\Scripts\python manage.py collectstatic
   .venv\Scripts\python manage.py createsuperuser
   ```
6. Serve it with Gunicorn behind Nginx, with Celery + Redis for emails. **Full step-by-step VPS guide: [DEPLOY.md](DEPLOY.md).**

## Editing content (and what the chatbot knows)

All text, prices, activities, stays, the 7 days, FAQs, team, partners, promises and policies live in **`data/soulski.json`**. Edit it with the client's real data and reload:

```powershell
.venv\Scripts\python manage.py load_soulski
```

It updates rows in place (matched by slug / day number / question), so it's safe to run again. You can also edit everything in `/admin/`.

**Barfi answers only from this data**, so it always matches the website. Questions its rules can't answer can go to **Google Gemini**: set `GEMINI_API_KEY` in `.env` (key from https://aistudio.google.com/apikey; optional `GEMINI_MODEL`, default `gemini-flash-latest`). Gemini is given the same site data and told to answer only from it; with no key, or if Gemini is down, Barfi gives its usual "not sure" reply. If Google answers 503 ("model is overloaded") or 429, Barfi retries once and then tries `GEMINI_FALLBACK_MODEL` (default `gemini-flash-lite-latest`). To test the key and see Google's exact error, run `python manage.py gemini_check`. Gemini answers are logged with intent `ai`. To teach it new words, add them to an activity's or package's `aliases`, or to an FAQ's `keywords`. Every question guests ask is logged in *Admin → Chatbot → Chat questions*; filter by intent `fallback` to see what it couldn't answer, then add an FAQ for it.

Barfi replies in the format the guest asks for: "compare …" or "… in a table" gives a table, "list …" a list, "short" a one-liner, "tell me about …" a full card. It also understands follow-ups such as "how much is it?" or "book it", and recommends a package from "I've never skied" or "I won't ski".

## Sign-in codes (OTP)

- 6 digits, valid for `OTP_TTL_MINUTES` (default 10), single use, stored hashed.
- 5 wrong tries per code, 5 codes per email per hour, 60 s between resends.
- First sign-in creates the guest account. Guests have no password; staff use passwords for `/admin/`.

## Bookings

A booking is a **request** (no online payment yet). The team confirms it in `/admin/` by changing the status: Requested → Confirmed → Deposit paid → Paid in full. Guests see the progress in their account. A payment gateway (Razorpay etc.) can be added later on the confirmation step.

## Tests

```powershell
.venv\Scripts\python manage.py test
```

Covers every page, the full email-code sign-in, booking (including signing in halfway), privacy of other guests' bookings, the contact form and chatbot answers.

## Before launch

- Replace sample prices, dates, places, team, partners, contact details, company name and GST in `data/soulski.json`, then set `"is_sample": false`.
- Replace the AI concept photos in `static/img/photos/` with real photography (same file names, or update the paths in the JSON).
- Have the Terms, Privacy and Cancellation drafts reviewed.
