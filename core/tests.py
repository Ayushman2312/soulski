"""End-to-end checks: every page renders, OTP sign-in works, bookings save, Barfi answers.

Run:  python manage.py test
"""
import json
import re

from django.conf import settings
from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import EmailOTP, User
from bookings.models import Booking
from bookings.views import DRAFT
from catalog.models import Activity, Festival, LegalPage, Package
from chatbot.models import ChatLog


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", SECURE_SSL_REDIRECT=False)
class SiteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_soulski", verbosity=0)
        from datetime import timedelta

        from django.utils import timezone
        Festival.objects.update(early_bird_ends=timezone.localdate() - timedelta(days=1))  # pre-sale over (see test_presale_*)

    def test_public_pages_render(self):
        urls = [reverse(n) for n in ["core:home", "core:about", "core:faq", "core:contact",
                                     "catalog:stay", "catalog:week",
                                     "bookings:builder", "accounts:login"]]
        urls += [p.get_absolute_url() for p in LegalPage.objects.all()]
        for u in urls:
            with self.subTest(url=u):
                r = self.client.get(u)
                self.assertEqual(r.status_code, 200, u)
                self.assertContains(r, 'id="barfi"', html=False)

    def test_activities_pages_removed(self):
        # the Activities pages were removed (27 Nov 2026); old links redirect to the festival highlight page
        week = reverse("catalog:week")
        self.assertRedirects(self.client.get("/activities/"), week, status_code=301)
        slug = Activity.objects.filter(is_active=True).first().slug
        self.assertRedirects(self.client.get(f"/activities/{slug}/"), week, status_code=301)

    def test_highlight_pages(self):
        # the home page shows one card per highlight; each opens its own page with a hero and a detail section
        from django.utils.html import escape

        from core.views import HIGHLIGHTS
        home = self.client.get("/")
        for h in HIGHLIGHTS:
            url = reverse("core:highlight", args=[h["slug"]])
            self.assertContains(home, f'href="{url}"')
            page = self.client.get(url)
            self.assertEqual(page.status_code, 200)
            self.assertContains(page, escape(h["line"]))
            for it in h["items"]:
                self.assertContains(page, escape(it["label"]))
        # Adventure: Skiing & Snowboarding has selectable level tags
        adv = self.client.get(reverse("core:highlight", args=["adventure"]))
        for level in ("Beginner", "Intermediate", "Expert"):
            self.assertContains(adv, f"<span>{level}</span>", html=False)
        self.assertContains(adv, 'type="radio"', count=3)
        self.assertNotContains(adv, "hl-lv-info")  # no text under the tags
        self.assertEqual(self.client.get("/highlights/no-such/").status_code, 404)
        self.assertContains(self.client.get("/sitemap.xml"), "/highlights/apres-ski/")

    def test_accommodation_page_without_prices_and_home_lists_every_addon(self):
        stay = self.client.get(reverse("catalog:stay"))
        self.assertEqual(reverse("catalog:stay"), "/accommodation/")
        self.assertRedirects(self.client.get("/stay/"), "/accommodation/", status_code=301)
        # the word "stay" is never shown: it is "accommodation" everywhere (client, 28 Nov 2026)
        self.client.post(reverse("bookings:builder"), {"package": "gold", "guests": "1", "week": "1"})
        urls = ["/", reverse("catalog:stay"), reverse("catalog:week"), reverse("core:faq"), reverse("core:about"),
                reverse("core:contact"), reverse("bookings:builder"), reverse("bookings:extras"), reverse("bookings:guests"), "/llms.txt"]
        urls += [reverse("core:legal", args=[p.slug]) for p in LegalPage.objects.all()]
        for url in urls:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            text = re.sub(r"<(script|style)[^>]*>.*?</>|<[^>]+>", " ", r.content.decode(), flags=re.S)
            self.assertNotRegex(text, r"(?i)stay", url)
        # accommodation is in every pass (client, 13 Dec 2026): no room prices on the page or the home section
        home = self.client.get("/")
        for page in (stay, home):
            for price in ("₹14,000", "₹16,500", "₹7,000", "₹8,250", "Rs.", "rcost", "per room / night", "booked separately"):
                self.assertNotContains(page, price)
        self.assertContains(stay, "Every festival pass includes six nights of accommodation with breakfast and dinner.")
        self.assertContains(stay, "Premium Executive Room")  # the rooms and their photos stay
        for a in Activity.objects.filter(is_active=True, is_addon=True):
            self.assertContains(home, f"?add={a.slug}")
        # extra ski / snowboard days and extra nights are not sold (client, 1 Dec 2026): one line points to Contact
        for slug in ("ski-snowboard", "extra-night-premium", "extra-night-executive"):
            self.assertNotContains(home, f"?add={slug}")
        self.assertContains(home, f'Please <a href="{reverse("core:contact")}">contact us</a> for customised arrangements', html=False)

    def test_client_changes_28_nov(self):
        book = self.client.get(reverse("bookings:builder"))
        self.assertContains(book, "How many passes?")
        self.assertContains(book, 'id="cart"')
        self.assertNotContains(book, "How many guests?")
        self.assertNotContains(book, "places left")
        home = self.client.get("/")
        html = home.content.decode()
        self.assertContains(home, "Three steps, no stress.")
        self.assertContains(home, "Pick your pass, select the number of guests, and any activities you want.")
        self.assertContains(home, "Pay booking amount now.")
        self.assertNotContains(home, "knows their name")
        self.assertNotContains(home, "places left")
        incx = html[html.index('id="inclusions"'):]
        incx = incx[:incx.index('</section>')]
        self.assertNotIn("Please note", incx)  # no note under the exclusions
        self.assertContains(home, "instagram.com/socialskiclub_")
        # inclusions: ski days, then the instructor, then equipment, then the rest
        order = [html.index(t) for t in ("5 days of skiing/snowboarding", "Personal instructor for beginners", "Equipment: Helmet", "4x4 vehicle airport transfers")]
        self.assertEqual(order, sorted(order))
        self.assertNotContains(home, "either through us or on your own")

    def test_passes_page_removed(self):
        # the Passes page and the Après Pass were removed (27 Nov 2026): the passes live under Book Now
        book = reverse("bookings:builder")
        self.assertRedirects(self.client.get("/passes/"), book, status_code=301, fetch_redirect_response=False)
        self.assertRedirects(self.client.get("/packages/"), book, status_code=301, fetch_redirect_response=False)
        page = self.client.get(book)
        self.assertNotContains(page, "Après Pass")
        self.client.post(book, {"package": "gold", "guests": "1", "week": "1"})
        # step 2 is add-ons only: every pass includes accommodation (client, 13 Dec 2026)
        extras = self.client.get(reverse("bookings:extras"))
        html = extras.content.decode()
        for gone in ('name="acc"', 'id="staystep"', "No accommodation", "Twin sharing", "per room, per night", "Pre-sale"):
            self.assertNotIn(gone, html)
        self.assertIn("Add activities", html)
        self.assertIn("<small>Step 2</small>Add-ons", html)
        # add-ons show their price but not their duration
        for a in Activity.objects.filter(is_active=True, is_addon=True).exclude(duration=""):
            self.assertNotContains(extras, f"· {a.duration}<")

    def test_platinum_gold_and_silver_passes(self):
        """Client, 13 Dec 2026: three passes replace the Festival Pass, each card in its own metal."""
        self.assertEqual(list(Package.objects.active().values_list("slug", "name", "price_per_person", "deposit_per_person", "badge")),
                         [("platinum", "Platinum Pass", 105000, 50000, ""), ("gold", "Gold Pass", 95000, 50000, ""),
                          ("silver", "Silver Pass", 65000, 30000, "")])
        self.assertFalse(Package.objects.get(slug="freeride").is_active)  # kept only for the bookings made with it
        self.assertFalse(Package.objects.active().filter(stay_optional=True).exists())
        for url in ("/", reverse("bookings:builder")):
            page = self.client.get(url)
            for t in ("tier tier-platinum", "tier tier-gold", "tier tier-silver", "₹1,05,000", "₹95,000", "₹65,000",
                      "Reserve with ₹50,000 per person", "Reserve with ₹30,000 per person",
                      "6-night accommodation in a 3-star property (for property name and photos, contact our team)",
                      "Dedicated Trip Captain", "Contact our team for any add-ons in this pass"):
                self.assertContains(page, t, html=False, msg_prefix=url)
            self.assertNotContains(page, "₹63,500")
            self.assertNotContains(page, "Festival Pass</h3>")
            # client, 13 Dec 2026: no tags on the passes ("Most Popular", "Newly Introduced"), even if one is set in /admin/
            self.assertNotContains(page, 'class="badge"')
            self.assertNotContains(page, "Most Popular")
        home = self.client.get("/").content.decode()
        self.assertLess(home.index("tier-platinum"), home.index("tier-gold"))
        self.assertLess(home.index("tier-gold"), home.index("tier-silver"))
        # inclusions and exclusions: one tab per pass, Gold open first
        incx = home[home.index('id="inclusions"'):]
        incx = incx[:incx.index("</section>")]
        for slug in ("platinum", "gold", "silver"):
            self.assertIn(f'data-p="{slug}"', incx)
        self.assertIn('data-p="gold" role="tabpanel" aria-label="Gold Pass">', incx)
        silver = incx[incx.index('data-p="silver" role="tabpanel"'):]
        for x in ("Kashmiri Wazwan Dinner", "Après-Ski Party", "Dedicated Trip Captain"):
            self.assertIn(x, silver[silver.index('class="col no"'):])
        # the old Festival Pass can't be chosen any more: it falls back to the most popular pass
        self.client.post(reverse("bookings:builder"), {"package": "freeride", "guests": "1", "week": "1"})
        self.assertEqual(self.client.session[DRAFT]["package"], "gold")

    def test_deposit_per_pass(self):
        """Client, 13 Dec 2026: the payment page asks ₹50,000 per Platinum or Gold Pass and ₹30,000 per Silver Pass;
        the full amount and a custom amount stay as they were."""
        for n, slug in enumerate(("platinum", "gold", "silver")):
            self.client.force_login(User.objects.create_user(f"dep{n}@x.co"))
            self._book(package=slug, guests="2", week="1", room="premium", occupancy="solo")  # a room can't be added any more
        got = list(Booking.objects.order_by("created_at").values_list("package__slug", "package_unit_price", "deposit_unit", "room"))
        self.assertEqual(got, [("platinum", 105000, 50000, None), ("gold", 95000, 50000, None), ("silver", 65000, 30000, None)])
        for b, deposit in zip(Booking.objects.order_by("created_at"), (100000, 100000, 60000)):
            self.assertEqual(b.total, b.package_unit_price * 2)
            self.assertEqual(b.pay_options(), [("deposit", "Deposit", deposit), ("full", "Full amount", b.total)])
        b = Booking.objects.get(package__slug="silver")
        self.client.force_login(b.user)
        browser = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
        page = self.client.get(reverse("bookings:pay_start", args=[b.ref]), follow=True, HTTP_USER_AGENT=browser)
        self.assertContains(page, "₹30,000 per Silver Pass")
        self.assertContains(page, "₹60,000")

    def test_safety_page_removed(self):
        # removed at the client's request (28 Nov 2026): the old address goes home and nothing links to it
        self.assertRedirects(self.client.get("/safety/"), "/", status_code=301)
        for url in ("/", reverse("core:about"), reverse("core:faq")):
            self.assertNotContains(self.client.get(url), "/safety/")

    def test_pass_count_survives_a_refresh(self):
        self.client.post(reverse("bookings:builder"), {"package": "gold", "guests": "2", "week": "1"})
        # back on step 1, the guest lowers the count to 1 (saved in the background) and refreshes
        r = self.client.post(reverse("bookings:save"), {"step": "1", "package": "gold", "guests": "1", "week": "1"})
        self.assertEqual(r.status_code, 204)
        page = self.client.get(reverse("bookings:builder")).content.decode()
        self.assertIn('name="guests" id="guests" value="1"', page)
        self.assertIn('id="cartn">1<', page)
        # step 2 choices are kept the same way
        self.client.post(reverse("bookings:save"), {"step": "2", "act_snowmobile": "1"})
        # (a browser's refresh sends the same Referer the page first had: here, step 1)
        page = self.client.get(reverse("bookings:extras"), HTTP_REFERER="http://testserver" + reverse("bookings:builder")).content.decode()
        self.assertIn('name="act_snowmobile" value="1"', page)

    def test_404(self):
        self.assertEqual(self.client.get("/no-such-page/").status_code, 404)

    def test_account_requires_login(self):
        r = self.client.get(reverse("accounts:dashboard"))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("accounts:login"), r["Location"])

    def _code_from_mail(self):
        return re.search(r"\b(\d{6})\b", mail.outbox[-1].subject).group(1)

    def test_otp_login_flow(self):
        r = self.client.post(reverse("accounts:login"), {"email": "Guest@Example.com"})
        self.assertRedirects(r, reverse("accounts:verify"))
        self.assertEqual(len(mail.outbox), 1)
        code = self._code_from_mail()
        # wrong code first
        r = self.client.post(reverse("accounts:verify"), {"code": "000000" if code != "000000" else "111111"})
        self.assertContains(r, "doesn")
        r = self.client.post(reverse("accounts:verify"), {"code": code})
        self.assertRedirects(r, reverse("accounts:profile"))
        user = User.objects.get(email="guest@example.com")
        self.assertFalse(user.has_usable_password())
        # code can't be reused
        self.assertFalse(EmailOTP.latest("guest@example.com").is_live)
        r = self.client.post(reverse("accounts:profile"), {"full_name": "Asha Rao", "phone": "+91 90000 11111", "city": "Delhi", "ski_level": "never", "dietary": "", "marketing_ok": "on"})
        self.assertRedirects(r, reverse("accounts:dashboard"))
        self.assertContains(self.client.get(reverse("accounts:dashboard")), "Asha")

    def test_resend_cooldown(self):
        self.client.post(reverse("accounts:login"), {"email": "a@b.co"})
        self.client.post(reverse("accounts:resend"))
        self.assertEqual(len(mail.outbox), 1)  # second send blocked by the 60s cooldown

    def test_booking_in_three_pages_with_sign_in_on_step_3(self):
        # 1 · passes and week
        # each Continue lands on the step form (#steps), not the top of the page
        r = self.client.post(reverse("bookings:builder"), {"package": "gold", "guests": "2", "week": "1"})
        self.assertRedirects(r, reverse("bookings:extras") + "#steps")
        # 2 · add-ons (the Wazwan dinner is in the Gold Pass, so it is dropped; a room can't be added: it's in the pass)
        r = self.client.post(reverse("bookings:extras"), {"room": "premium", "occupancy": "shared", "act_snowmobile": "2",
                                                          "act_wazwan-dinner": "1", "notes": "Sharing with my friend"})
        self.assertRedirects(r, reverse("bookings:guests") + "#steps")
        # 3 · signed out: sign in with an email code, which brings the guest straight back to step 3
        page = self.client.get(reverse("bookings:guests"))
        self.assertContains(page, "Sign in with your email")
        self.client.post(reverse("accounts:login"), {"email": "b@c.co", "next": reverse("bookings:guests")})
        otp = mail.outbox[-1]
        self.assertIn("cid:ssc-logo", otp.alternatives[0][0])  # the Social Ski Club logo is embedded in the code email
        self.assertTrue(any("ssc-logo" in str(att.get("Content-ID", "")) for att in otp.message().walk()))
        r = self.client.post(reverse("accounts:verify"), {"code": self._code_from_mail()})
        self.assertRedirects(r, reverse("bookings:guests"), fetch_redirect_response=False)
        page = self.client.get(reverse("bookings:guests"))
        self.assertContains(page, "Guest details")
        self.assertContains(page, 'name="g-1-name"')  # one form per pass
        self.assertNotContains(page, 'name="g-2-name"')
        # every field is required except allergies
        bad = self._guests(2)
        bad["g-1-height_cm"] = ""
        bad["g-1-sport"] = ""
        r = self.client.post(reverse("bookings:guests"), bad)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Booking.objects.count(), 0)
        r = self.client.post(reverse("bookings:guests"), self._guests(2))
        b = Booking.objects.get()
        # Pay now (29 Nov 2026): on to the private payment page
        self.assertRedirects(r, reverse("bookings:pay_start", args=[b.ref]), fetch_redirect_response=False)
        self.assertEqual(b.payment_status, "pending")
        pkg = Package.objects.get(slug="gold")
        snow = Activity.objects.get(slug="snowmobile")
        self.assertEqual((b.room, b.occupancy, b.room_unit_price, b.deposit_unit), (None, "", 0, 50000))
        self.assertEqual(b.total, pkg.price_now * 2 + snow.price_per_person * 2)
        self.assertEqual([ln.activity.slug for ln in b.lines.all()], ["snowmobile"])
        self.assertEqual(b.notes, "Sharing with my friend")
        self.assertEqual([(g.name, g.sport, g.level, g.age, g.weight_kg, g.height_cm, g.dietary) for g in b.people.all()],
                         [("Guest 1", "skier", "beginner", 28, 62, 168, "veg"), ("Guest 2", "snowboarder", "intermediate", 31, 75, 180, "nonveg")])
        self.assertEqual(b.people.get(order=2).allergies, "Peanuts")
        b.user.refresh_from_db()
        self.assertEqual((b.user.full_name, b.user.phone), ("Guest 1", "+91 98765 43210"))  # the lead guest fills the profile
        self.assertTrue(any(b.ref in m.subject for m in mail.outbox))
        self.assertIn("Snowboarder · Intermediate", [m for m in mail.outbox if "New booking" in m.subject or b.ref in m.body][-1].body)
        page = self.client.get(reverse("accounts:booking", args=[b.ref]))
        self.assertContains(page, "Gold Pass")
        self.assertContains(page, "Guest 2")
        # the draft is cleared, so step 2 and 3 send a new booking back to step 1
        self.assertRedirects(self.client.get(reverse("bookings:guests")), reverse("bookings:builder") + "#steps")

    def _guests(self, n):
        d = {"g-TOTAL_FORMS": str(n), "g-INITIAL_FORMS": "0", "g-MIN_NUM_FORMS": str(n), "g-MAX_NUM_FORMS": str(n)}
        rows = [("skier", "beginner", "28", "62", "168", "veg", ""), ("snowboarder", "intermediate", "31", "75", "180", "nonveg", "Peanuts")]
        for i in range(n):
            sport, level, age, kg, cm, diet, allergies = rows[i % 2]
            d.update({f"g-{i}-name": f"Guest {i + 1}", f"g-{i}-phone": "+91 98765 43210", f"g-{i}-email": f"g{i}@x.co",
                      f"g-{i}-gender": "female" if i % 2 else "male", f"g-{i}-sport": sport, f"g-{i}-level": level,
                      f"g-{i}-age": age, f"g-{i}-weight_kg": kg, f"g-{i}-height_cm": cm, f"g-{i}-dietary": diet, f"g-{i}-allergies": allergies})
        return d

    def test_no_presale_on_the_new_passes(self):
        """The ₹5,000 pre-sale was for a pass booked with accommodation (1 Dec 2026). Every pass now includes accommodation
        (13 Dec 2026), so no pass carries that discount, even while the pre-sale date is ahead."""
        from datetime import timedelta

        from django.utils import timezone
        Festival.objects.update(early_bird_ends=timezone.localdate() + timedelta(days=5))
        for pkg in Package.objects.active():
            self.assertEqual(pkg.stay_discount_now, 0, pkg.slug)
        self.assertNotContains(self.client.get(reverse("bookings:builder")), "presale-tag")
        self.client.force_login(User.objects.create_user("pre@x.co"))
        self._book(guests="2", week="2", room="premium", occupancy="shared")
        b = Booking.objects.get()
        self.assertEqual((b.stay_discount_total, b.total), (0, 2 * 95000))
        self.assertNotIn("Pre-sale discount", mail.outbox[-2].body + mail.outbox[-1].body)

    def test_home_films_section(self):
        """Client, 1 Dec 2026: the four films after the highlights, as portrait cards; every file is in static/video/."""
        from django.contrib.staticfiles import finders

        from core.views import VIDEOS
        home = self.client.get("/").content.decode()
        self.assertEqual(len(VIDEOS), 4)
        self.assertLess(home.index('id="highlight"'), home.index('id="films"'))  # after the highlights,
        self.assertLess(home.index('id="films"'), home.index('id="week"'))       # before the day plan
        self.assertEqual(home.count('class="vid-open"'), 4)
        for v in VIDEOS:
            self.assertIn(v["title"], home)
            self.assertIn(f'href="{v["reel"]}" target="_blank"', home)  # each film opens its Instagram reel (client, 6 Dec 2026)
            for path in (f"video/{v['slug']}-card.mp4", f"video/{v['slug']}.jpg"):
                self.assertTrue(finders.find(path), path)
                self.assertIn(path, home)
        self.assertIn('muted loop playsinline preload="none"', home)  # the card loops load only when on screen (site.js)

    def test_extra_days_and_nights_are_not_bookable(self):
        """Client, 1 Dec 2026: no extra ski / snowboard days or extra nights on a pass. Guests contact the team."""
        self.client.force_login(User.objects.create_user("n@x.co"))
        gone = ("ski-snowboard", "extra-night-premium", "extra-night-executive")
        self._book(guests="2", week="2", room="premium", occupancy="shared",
                   **{f"act_{g}": "2" for g in gone}, **{"act_snowmobile": "1"})
        self.assertEqual([ln.activity.slug for ln in Booking.objects.get().lines.all()], ["snowmobile"])
        # an old "add" link no longer puts one in the booking
        self.client.get(reverse("bookings:builder") + "?add=extra-night-premium")
        self.assertNotIn("extra-night-premium", self.client.session.get(DRAFT, {}).get("acts", {}))
        self.client.post(reverse("bookings:builder"), {"package": "gold", "guests": "1", "week": "1"})
        extras = self.client.get(reverse("bookings:extras"))
        self.assertEqual(extras.status_code, 200)
        for g in gone:
            self.assertNotContains(extras, f'data-slug="{g}"')
        self.assertContains(extras, f'Please <a href="{reverse("core:contact")}">contact us</a> for customised arrangements', html=False)

    def test_accommodation_is_in_every_pass(self):
        """Client, 13 Dec 2026: Book Now no longer asks about accommodation, and a room can't be added from any form or link."""
        self.client.post(reverse("bookings:builder"), {"package": "silver", "guests": "1", "week": "1"})
        self.assertNotContains(self.client.get(reverse("bookings:extras")), 'name="acc"')
        for data in ({"room": "premium", "occupancy": "solo"}, {"acc": "premium:solo"}):
            self.client.post(reverse("bookings:extras"), data)
            self.assertEqual(self.client.session[DRAFT]["room"], "")
        self.client.get(reverse("bookings:builder") + "?package=silver&room=premium")  # a link can't add a room
        self.assertEqual(self.client.session[DRAFT]["room"], "")

    def _book(self, **data):
        """Walk the three Book Now pages (signed in): passes and week, accommodation and add-ons, guest details."""
        data = {"package": "gold", "guests": "1", **data}
        step1 = ("package", "guests", "week")
        self.client.post(reverse("bookings:builder"), {k: data[k] for k in step1 if k in data})
        self.client.post(reverse("bookings:extras"), {k: v for k, v in data.items() if k not in step1})
        return self.client.post(reverse("bookings:guests"), self._guests(int(data["guests"])))

    def test_offer_price_until_the_deadline(self):
        from datetime import timedelta

        from django.utils import timezone

        fest, pkg = Festival.current(), Package.objects.get(slug="gold")
        self.assertEqual(pkg.name, "Gold Pass")
        self.assertFalse(Package.objects.filter(slug="comfort").exists())
        self.assertEqual(pkg.price_now, 95000)  # no offer configured
        fest.early_bird_ends = timezone.localdate() + timedelta(days=5)
        fest.save()
        pkg.early_bird, pkg.presale_price = True, 60000
        pkg.save()
        self.assertTrue(pkg.on_offer)
        self.assertEqual((pkg.price_now, pkg.offer_label), (60000, "Pre-sale price"))  # a fixed pre-sale price wins
        r = self.client.get("/")
        self.assertContains(r, "<s>₹95,000</s>", html=False)
        self.assertContains(r, "Pre-sale price")
        pkg.presale_price = None  # without one, the festival's early-bird percentage applies
        self.assertEqual(pkg.price_now, round(pkg.price_per_person * (100 - fest.early_bird_percent) / 100))
        pkg.save()
        self.client.force_login(User.objects.create_user("eb@x.co"))
        self._book(week="1")
        self.assertEqual(Booking.objects.get().package_unit_price, pkg.price_now)
        fest.early_bird_ends = timezone.localdate() - timedelta(days=1)  # the offer's last day was yesterday
        fest.save()
        self.assertFalse(pkg.on_offer)
        self.assertEqual(pkg.price_now, pkg.price_per_person)

    def test_batches_are_capped(self):
        fest = Festival.current()
        fest.batch_size = 3
        fest.save()
        self.client.force_login(User.objects.create_user("cap@x.co"))
        self._book()  # no week chosen
        self._book(week="1", guests="4")  # more than the batch holds
        self.assertEqual(Booking.objects.count(), 0)
        self._book(week="1", guests="3")
        self.client.force_login(User.objects.create_user("cap2@x.co"))
        self._book(week="1", guests="1")  # week 1 is now full
        self.assertEqual(list(Booking.objects.order_by("created_at").values_list("package__slug", "week", "guests")),
                         [("gold", 1, 3)])
        self.assertEqual([b["left"] for b in fest.batches()], [0, 3])

    def test_other_users_cannot_see_booking(self):
        owner = User.objects.create_user("own@x.co")
        b = Booking.objects.create(user=owner, guests=1)
        other = User.objects.create_user("other@x.co")
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("accounts:booking", args=[b.ref])).status_code, 404)

    def test_contact_form(self):
        r = self.client.post(reverse("core:contact"), {"name": "R", "email": "r@x.co", "phone": "", "topic": "group", "message": "Group of 10?"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)

    def _chat(self, msg):
        r = self.client.post(reverse("chatbot:chat"), data=json.dumps({"message": msg}), content_type="application/json")
        self.assertEqual(r.status_code, 200)
        return r.json()

    @override_settings(GEMINI_API_KEY="", OPENAI_API_KEY="")
    def test_chatbot_structured_answers(self):
        self.assertEqual(self._chat("")["intent"], "welcome")
        self.assertIn("table", [b["type"] for b in self._chat("compare the packages")["blocks"]])
        snow = Activity.objects.get(slug="snowmobile")
        self.assertIn(f"₹{snow.price_per_person:,}", json.dumps(self._chat("how much is a snowmobile ride?"), ensure_ascii=False))
        self.assertIn("steps", [b["type"] for b in self._chat("what happens on day 3")["blocks"]])
        self.assertEqual(self._chat("I have never skied, which package?")["intent"], "recommend")
        self.assertIn("list", [b["type"] for b in self._chat("list wellness activities")["blocks"]])
        self.assertEqual(self._chat("can I get a refund if I cancel")["intent"], "faq")
        self.assertEqual(self._chat("book it")["intent"], "book")  # follow-up uses the last topic
        self.assertEqual(self._chat("qwerty zxcv")["intent"], "fallback")
        self.assertTrue(ChatLog.objects.filter(intent="fallback").exists())

    @override_settings(GEMINI_API_KEY="", OPENAI_API_KEY="")
    def test_chatbot_says_what_it_can_do(self):
        """"What can you do for me?" lists what Barfi helps with (it used to ask "which sounds most like you?")."""
        for q in ("what you can do for me?", "What can you do?", "how can you help me", "help"):
            r = self._chat(q)
            self.assertEqual(r["intent"], "help", q)
            self.assertIn("Gold Pass", json.dumps(r["blocks"]))
            self.assertIn("list", [b["type"] for b in r["blocks"]])
        self.assertEqual(self._chat("which pass suits me?")["intent"], "recommend")

    @override_settings(GEMINI_API_KEY="", OPENAI_API_KEY="")
    def test_chatbot_pass_inclusions_only(self):
        """"List the inclusions" gets just the inclusions as a list, not the whole pass card with the exclusions."""
        p = Package.objects.get(slug="gold")  # the most popular pass, when the guest names none
        for q in ("Please list the inclusions in the gold pass", "What's in the Gold Pass?", "what is included in the gold pass"):
            r = self._chat(q)
            self.assertEqual(r["intent"], "includes", q)
            self.assertEqual([b["type"] for b in r["blocks"]], ["text", "list"], q)
            self.assertEqual(r["blocks"][1]["items"], p.includes_list())
            self.assertNotIn("Not included", json.dumps(r))
        r = self._chat("what's not included in the gold pass?")
        self.assertEqual(r["intent"], "excludes")
        self.assertEqual(r["blocks"][1]["items"], p.excludes_list())
        self.assertNotEqual(self._chat("is lunch included?")["intent"], "includes")  # a yes/no question about one thing
        self.assertEqual(self._chat("what's included with the room")["intent"], "stay")

    @override_settings(GEMINI_API_KEY="", OPENAI_API_KEY="")
    def test_chatbot_accommodation_and_price_wording(self):
        """Barfi's own accommodation and price replies use the site's words: accommodation is in every pass and no room
        price is quoted (client, 13 Dec 2026)."""
        from chatbot.engine import Barfi, blocks_text

        bot = Barfi()
        for reply in (bot.answer_stay("auto"), bot.answer_price("auto")):
            text = blocks_text(reply["blocks"])
            self.assertNotIn("per room, per night", text.lower())
            self.assertNotIn("₹14,000", text)
            self.assertNotRegex(text.lower(), r"\bstay(s|ing)?\b|\bhotel|\bpackage")
            self.assertNotIn("Pre-sale", text)
        stay = blocks_text(bot.answer_stay("auto")["blocks"])
        self.assertIn("included in every festival pass", stay)
        self.assertIn("**Silver Pass**: 6-night accommodation in a 3-star property", stay)
        self.assertIn("contact us for customised arrangements", stay)  # extra nights aren't sold online
        price = blocks_text(bot.answer_price("auto")["blocks"])
        for t in ("Platinum Pass", "₹1,05,000", "Gold Pass", "₹95,000", "Silver Pass", "₹65,000", "₹50,000", "₹30,000"):
            self.assertIn(t, price)
        k = bot.knowledge()
        self.assertNotIn("PASS + ACCOMMODATION", k)
        self.assertIn("ACCOMMODATION: included in every festival pass", k)
        self.assertIn("EXTRAS NOT SOLD ONLINE", k)
        self.assertIn("no pre-sale discount running now", k)

    @override_settings(OPENAI_API_KEY="test-key", GEMINI_API_KEY="")
    def test_chatbot_ai_remembers_the_chat(self):
        from unittest import mock

        with mock.patch("chatbot.ai.ask", return_value=("For **2 people** that's ₹2,11,000.", "openai:test")) as ask:
            first = self._chat("compare the packages")  # the rules answer this one
            self.assertEqual(first["intent"], "packages")
            ask.assert_not_called()
            r = self._chat("and for 2 people?")  # a follow-up: goes to the AI with the chat so far
            self.assertEqual(r["intent"], "ai")
            question, knowledge, history = ask.call_args.args
            self.assertEqual(question, "and for 2 people?")
            self.assertIn("PASS ", knowledge)
            self.assertEqual(history[0]["q"], "compare the packages")
            self.assertIn("Gold Pass", history[0]["a"])  # Barfi's own earlier answer is remembered too
            self._chat("what about week 2?")
            self.assertEqual([t["q"] for t in ask.call_args.args[2]], ["compare the packages", "and for 2 people?"])
            self.assertTrue(ChatLog.objects.filter(intent="ai", matched="openai:test").exists())
            self._chat("")  # chat restarted: history cleared
            self._chat("qwerty zxcv")  # unknown: the AI, with no history
            self.assertEqual(ask.call_args.args[2], [])
        with mock.patch("chatbot.ai.ask", return_value=(None, None)):  # AI down: the normal reply
            self.assertEqual(self._chat("qwerty zxcv")["intent"], "fallback")

    @override_settings(OPENAI_API_KEY="test-key", GEMINI_API_KEY="", AI_DAILY_LIMIT=0)
    def test_chatbot_ai_reads_free_typed_questions(self):
        """With the AI on, the rules answer only what they surely understood; real questions go to the AI."""
        from unittest import mock

        answer = ("Yes, she can join: the Platinum Pass includes yoga, the Wazwan dinner and the Après-Ski Party.\n"
                  "LINKS: book, accommodation", "openai:test")
        with mock.patch("chatbot.ai.ask", return_value=answer) as ask:
            for q in ("what happens on day 3", "list the inclusions in the gold pass", "snowmobile price", "hi"):
                self.assertNotEqual(self._chat(q)["intent"], "ai", q)  # certain: the rules' exact answer, no AI call
            ask.assert_not_called()
            r = self._chat("My wife doesn't ski, can she still come along and what would she do all week?")
            self.assertEqual(r["intent"], "ai")
            self.assertEqual([b["type"] for b in r["blocks"]], ["text", "links"])  # the LINKS line becomes buttons
            self.assertNotIn("LINKS", r["blocks"][0]["text"])
            self.assertEqual([i["label"] for i in r["blocks"][1]["items"]], ["Start my booking", "See the accommodation"])
            self.assertEqual(self._chat("price for 2 people")["intent"], "ai")  # a group total
            n = ask.call_count
            self.assertNotEqual(self._chat(r["suggestions"][0])["intent"], "ai")  # a chip, word for word: rules
            self.assertEqual(ask.call_count, n)

    @override_settings(OPENAI_API_KEY="test-key", GEMINI_API_KEY="", AI_DAILY_LIMIT=2)
    def test_chatbot_ai_daily_limit(self):
        from unittest import mock

        ChatLog.objects.bulk_create([ChatLog(message="q", intent="ai") for _ in range(2)])
        with mock.patch("chatbot.ai.ask", return_value=("Hello", "openai:test")) as ask:
            self.assertEqual(self._chat("qwerty zxcv")["intent"], "fallback")  # limit reached: rules only
            ask.assert_not_called()

    @override_settings(OPENAI_API_KEY="o-key", GEMINI_API_KEY="g-key", AI_PROVIDERS="openai,gemini", AI_TIMEOUT=30)
    def test_ai_checks_prices_and_wording(self):
        from unittest import mock

        from chatbot import ai
        from chatbot.engine import Barfi, text_blocks

        k = Barfi().knowledge()
        self.assertEqual(ai.check("The Gold Pass is ₹95,000 per person.", k), [])
        self.assertEqual(ai.check("For 2 guests: ₹1,90,000 (₹95,000 each).", k), [])  # per person x guests is fine
        self.assertTrue(ai.check("The Gold Pass is ₹59,999.", k))  # not a site price
        for bad in ("Enjoy your stay!", "Our ski package", "the partner hotel", "We confirm within 24 hours.", "Only 3 places left"):
            self.assertTrue(ai.check(bad, k), bad)
        self.assertEqual(ai.check("Daily transfers from the hotel to the ski slope/Gondola and back.", k), [])  # site wording

        good, bad = ("The Gold Pass is **₹95,000** per person.", "m"), ("Your stay is ₹12,345.", "m")
        with mock.patch("chatbot.openai_api.chat", side_effect=[bad, good]) as oa, mock.patch("chatbot.gemini.chat") as gm:
            self.assertEqual(ai.ask("price?", k)[0], good[0])  # rewritten once by the same AI
            self.assertEqual(oa.call_count, 2)
            self.assertIn("Problems:", oa.call_args.args[2])
            gm.assert_not_called()
        with mock.patch("chatbot.openai_api.chat", return_value=bad), mock.patch("chatbot.gemini.chat", return_value=("Ok ❄ ₹95,000.", "g")):
            self.assertEqual(ai.ask("price?", k), ("Ok ❄ ₹95,000.", "gemini:g"))  # OpenAI kept failing: Gemini answers
        with mock.patch("chatbot.openai_api.chat", return_value=bad), mock.patch("chatbot.gemini.chat", return_value=bad):
            self.assertEqual(ai.ask("price?", k), (None, None))  # nothing passed: Barfi's normal reply

        blocks = text_blocks("Here you go:\n- **Snowmobile** ₹2,500\n- ATV ₹2,500\n\nAnything else?")
        self.assertEqual([b["type"] for b in blocks], ["text", "list", "text"])
        self.assertEqual(blocks[1]["items"][0], "**Snowmobile** ₹2,500")

    @override_settings(OPENAI_API_KEY="o-key", OPENAI_MODEL="mini", OPENAI_FALLBACK_MODEL="nano", OPENAI_REASONING_EFFORT="low", OPENAI_MAX_TOKENS=500)
    def test_openai_client(self):
        import time
        from unittest import mock

        from chatbot import openai_api

        ok = {"choices": [{"message": {"content": "Hello"}, "finish_reason": "stop"}]}
        far = time.monotonic() + 30
        with mock.patch("chatbot.openai_api.time.sleep"):
            # sends the system prompt, the earlier turns and the question
            with mock.patch("chatbot.openai_api._post", return_value=(ok, 200, "")) as post:
                self.assertEqual(openai_api.chat("SYS", [{"q": "q1", "a": "a1"}], "q2", far), ("Hello", "mini"))
                body = post.call_args.args[1]
                self.assertEqual([m["role"] for m in body["messages"]], ["system", "user", "assistant", "user"])
                self.assertEqual((body["model"], body["reasoning_effort"], body["max_completion_tokens"]), ("mini", "low", 500))
            # a model that doesn't take reasoning_effort: asked again without it
            unsupported = (None, 400, "Unsupported parameter: 'reasoning_effort' is not supported with this model.")
            with mock.patch("chatbot.openai_api._post", side_effect=[unsupported, (ok, 200, "")]) as post:
                self.assertEqual(openai_api.chat("SYS", [], "q", far)[0], "Hello")
                self.assertNotIn("reasoning_effort", post.call_args.args[1])
            # busy twice: the backup model answers
            busy = (None, 503, "overloaded")
            with mock.patch("chatbot.openai_api._post", side_effect=[busy, busy, (ok, 200, "")]):
                self.assertEqual(openai_api.chat("SYS", [], "q", far), ("Hello", "nano"))
            # bad key or no credit: stop at once
            for err in ((None, 401, "Incorrect API key"), (None, 429, '{"error": {"code": "insufficient_quota"}}')):
                with mock.patch("chatbot.openai_api._post", return_value=err) as post:
                    self.assertEqual(openai_api.chat("SYS", [], "q", far), (None, None))
                    self.assertEqual(post.call_count, 1)

    @override_settings(GEMINI_API_KEY="test-key", GEMINI_MODEL="main", GEMINI_FALLBACK_MODEL="backup")
    def test_gemini_retries_busy_errors(self):
        import time
        from unittest import mock

        from chatbot import gemini

        def ask():
            return gemini.chat("SYS", [], "hi", time.monotonic() + 30)[0]

        ok = {"candidates": [{"content": {"parts": [{"text": "Hello"}]}}]}
        busy = (None, 503, "This model is currently experiencing high demand")
        hiccup = (None, 500, "Internal error")
        gemini._busy_until.clear()
        self.addCleanup(gemini._busy_until.clear)
        with mock.patch("chatbot.gemini.time.sleep"):
            # 503 on the main model: no retry, straight to the backup model
            with mock.patch("chatbot.gemini._post", side_effect=[busy, (ok, 200, "")]) as post:
                self.assertEqual(ask(), "Hello")
                self.assertEqual([c.args[0] for c in post.call_args_list], ["main", "backup"])
            # the busy main model is now tried last, so the next question goes to the backup first
            with mock.patch("chatbot.gemini._post", return_value=(ok, 200, "")) as post:
                self.assertEqual(ask(), "Hello")
                self.assertEqual([c.args[0] for c in post.call_args_list], ["backup"])
            gemini._busy_until.clear()
            # a 500 that clears on the retry
            with mock.patch("chatbot.gemini._post", side_effect=[hiccup, (ok, 200, "")]) as post:
                self.assertEqual(ask(), "Hello")
                self.assertEqual([c.args[0] for c in post.call_args_list], ["main", "main"])
            # a bad key is not retried
            with mock.patch("chatbot.gemini._post", return_value=(None, 400, "API key not valid")) as post:
                self.assertIsNone(ask())
                self.assertEqual(post.call_count, 1)


@override_settings(SECURE_SSL_REDIRECT=False, SITE_URL="https://socialskiclub.com", LANDING_HOSTS=["soulski.socialskiclub.com"],
                   ALLOWED_HOSTS=["testserver", "socialskiclub.com", "soulski.socialskiclub.com"])
class LandingTests(TestCase):
    """soulski.socialskiclub.com: the landing page only, every booking action handed to Book Now on the main site."""
    HOST = "soulski.socialskiclub.com"

    @classmethod
    def setUpTestData(cls):
        call_command("load_soulski", verbosity=0)

    def test_client_changes_dec13(self):
        """Client, 13 Dec 2026: no pass tags, the pass picker in each pass's metal, the dates on one line, and the
        FAQ answers in the client's words, on the landing page and the FAQ page."""
        Package.objects.filter(slug="gold").update(badge="Most Popular")       # even one set in /admin/ is not shown
        landing = self.client.get("/", HTTP_HOST=self.HOST)
        faq = self.client.get("/faq/")
        for page in (landing, faq):
            self.assertNotContains(page, "Decathlon")
            self.assertContains(page, "we would still recommend you to get your own gloves and goggles.")
            self.assertContains(page, "Absolutely! SOULSKI goes beyond skiing and snowboarding")
        self.assertNotContains(landing, "Most Popular")
        self.assertNotContains(landing, "Newly Introduced")
        self.assertContains(landing, '<label class="popt lp-tier tier-gold">', html=False)
        # the client's note under the pass cards, highlighted, on the landing page and the home page
        note = "<b>Each festival pass has a different set of inclusions.</b> We request all guests to carefully review"
        for page in (landing, self.client.get("/")):
            self.assertContains(page, '<aside class="pk-note" aria-label="Please note">', html=False)
            self.assertContains(page, note, html=False)
        self.assertContains(faq, "Does the festival pass include accommodation?")
        self.assertNotContains(faq, "Do the festival passes include accommodation?")
        self.assertContains(faq, "Each festival pass has its own inclusions. Please check the inclusions of your preferred pass.")
        css = (settings.BASE_DIR / "static" / "landing" / "landing.css").read_text(encoding="utf-8")
        self.assertIn(".lp-idx{white-space:nowrap;flex-wrap:nowrap", css)
        site = (settings.BASE_DIR / "static" / "css" / "site.css").read_text(encoding="utf-8")
        self.assertIn(":where(main,.foot) :where(p,li,blockquote,figcaption,details .a){text-align:justify", site)
        self.assertIn("animation:plat-sweep", site)   # the Platinum card shines (a sweep of light), on both sites

    def test_landing_page(self):
        r = self.client.get("/", HTTP_HOST=self.HOST)
        self.assertEqual(r.status_code, 200)
        self.assertTemplateUsed(r, "landing/soulski.html")
        for text in ["The week, day by day", "Inclusions &amp; exclusions.", "Everything <em>you asked</em>", "₹1,05,000", "₹95,000", "₹65,000",
                     "25 really cool people, 7 days</span> <span class=\"ln\">and", "It’s time to redefine the ski culture in India.",
                     "Three steps, no stress.", "Included in your <em>festival pass.</em>", "Places for <em>SOULSKI, 2027</em>",
                     'action="https://socialskiclub.com/book/"', 'name="w" value="2"',
                     # the three passes (13 Dec 2026): their own section, and a choice in the form (Gold first)
                     'id="passes"', "tier tier-platinum", "tier tier-gold", "tier tier-silver", 'data-pick="silver"',
                     'name="package" value="platinum" data-name="Platinum Pass" required',
                     'name="package" value="gold" data-name="Gold Pass" checked required',
                     'name="package" value="silver" data-name="Silver Pass" required',
                     "The Final Shred", "Kashmiri Sufi Night", '"@type": "FAQPage"',
                     "youtube-nocookie.com/embed/lYqaZHxmngk",
                     # the website's own theme: its stylesheets, script and components (client, 10 Dec 2026)
                     "/static/css/site.css", "/static/css/editorial.css", "/static/css/inner.css", "/static/css/nav.css",
                     "/static/js/site.js", 'class="h2o lp-hero"', 'class="wksw"', 'class="tl"',
                     'class="hsteps"', 'class="incx"', 'class="wrap fgroups"', 'class="sec moss reserve"',
                     'href="https://socialskiclub.com/legal/cancellation/"', 'href="https://socialskiclub.com/faq/"',
                     # Meta Pixel and the home page's hero film (client, 11 Dec 2026)
                     "fbq('init', '1159803936755978')", 'class="hero-film"', "/static/video/hero-3up.mp4", "/static/video/hero-1up.jpg",
                     # client changes, 11 Dec 2026: dates in the cover, every inclusion + the note, film and week wording
                     'class="lp-dt"', "Yoga and Sound Meditation Sessions", "<b>Please note:</b>", "Founder’s Message",
                     "Festival <em>Highlight</em>", "Hear what SoulSki is all about, straight from the founder of Social Ski Club.",
                     "Know what happens each day, from the Srinagar airport to the last après ski.", 'class="lp-more"',
                     "Visit Phase-1 Gondola", "Extra Ski Day / Snowmobile / ATV Ride / Ice Skating", "Grand Après Ski Party"]:
            self.assertContains(r, text, html=False)
        # 6th February is the same in both weeks
        self.assertContains(r, "Visit Phase-1 Gondola", count=2)
        for gone in ["Begin your festival with an Après Ski Party", "The most awaited Après Ski Party", "The SoulSki <em>film</em>"]:
            self.assertNotContains(r, gone)
        # no prices in the planner's Book now bar, the booking form, the Included box or the phone bar (client, 11 Dec 2026)
        html = r.content.decode()
        for start, end in [('class="lp-more"', '</section>'), ('id="book"', '</form>'), ('class="col yes"', '</div>'),
                           ('id="dock"', '</div>')]:
            part = html[html.index(start):]
            self.assertNotIn("₹", part[:part.index(end)], start)
        self.assertContains(r, 'Estimated total', count=0)
        home = self.client.get("/", HTTP_HOST="socialskiclub.com").content.decode()
        self.assertRegex(home, r'class="col yes"><h3>Included <small>.*₹95,000 pp')  # the website keeps its price
        for gone in ("₹63,500", "per room / night", "Book your room", 'class="pkc pop lp-pass"'):
            self.assertNotContains(r, gone)
        self.assertNotContains(r, 'id="barfi"')  # no site chrome on the landing page
        text = re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", r.content.decode()))
        self.assertNotRegex(text, r"(?i)\bstay|places left|24 hours")

    def test_other_paths_go_to_main_site(self):
        r = self.client.get("/book/?w=2&guests=3", HTTP_HOST=self.HOST)
        self.assertEqual(r.status_code, 301)
        self.assertEqual(r["Location"], "https://socialskiclub.com/book/?w=2&guests=3")
        self.assertEqual(self.client.get("/robots.txt", HTTP_HOST=self.HOST).status_code, 200)

    def test_main_site_untouched(self):
        r = self.client.get("/", HTTP_HOST="socialskiclub.com")
        self.assertTemplateUsed(r, "core/home.html")

    def test_same_circle_icons_as_the_main_site(self):
        """The landing page links the main site's circle icons, and both hosts serve circle root icons (13 Dec 2026)."""
        def icon_links(html):
            return re.findall(r'<link rel="(?:icon|apple-touch-icon|manifest)"[^>]*>', html)

        main = icon_links(self.client.get("/", HTTP_HOST="socialskiclub.com").content.decode())
        land = icon_links(self.client.get("/", HTTP_HOST=self.HOST).content.decode())
        self.assertEqual(land, main)
        self.assertTrue(any("favicon-round.svg" in link for link in land))
        self.assertFalse([link for link in land if re.search(r"favicon\.svg|/favicon\.ico|/apple-touch-icon\.png", link)])
        brand = settings.BASE_DIR / "static" / "img" / "brand"
        for host in ("socialskiclub.com", self.HOST):
            for path, name in (("/favicon.ico", "favicon-round.ico"), ("/apple-touch-icon.png", "apple-touch-icon-round.png")):
                r = self.client.get(path, HTTP_HOST=host)
                self.assertEqual(r.status_code, 200, (host, path))
                self.assertEqual(b"".join(r.streaming_content), (brand / name).read_bytes(), (host, path))
            manifest = json.loads(self.client.get("/site.webmanifest", HTTP_HOST=host).content)
            srcs = [i["src"] for i in manifest["icons"] if i.get("purpose") != "maskable"]
            self.assertTrue(srcs and all("round" in s for s in srcs), srcs)

    def test_schema_matches_the_three_passes(self):
        """Structured data (main site, landing page) and llms.txt describe the three passes as the pages do (13 Dec 2026)."""
        def nodes(html):
            out = []
            for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
                g = json.loads(m)
                out += g.get("@graph", [g])
            return out

        main = nodes(self.client.get("/", HTTP_HOST="socialskiclub.com").content.decode())
        land = nodes(self.client.get("/", HTTP_HOST=self.HOST).content.decode())
        events = [n for n in main if n["@type"] == "Festival"] + [n for n in land if n["@type"] == "Event"]
        self.assertEqual(len(events), 3)
        for ev in events:
            self.assertIn("Three festival passes: Platinum, Gold and Silver.", ev["description"])
            self.assertNotIn("snow yoga and sound meditation, bonfires", ev["description"])
            offers = {o["name"]: o for o in ev["offers"]}
            self.assertEqual({k: o["price"] for k, o in offers.items()},
                             {"Platinum Pass": 105000, "Gold Pass": 95000, "Silver Pass": 65000})
            self.assertIn("Reserve with ₹50,000 per person", offers["Gold Pass"]["description"])
            self.assertIn("Not included: Kashmiri Sufi Night", offers["Gold Pass"]["description"])
            self.assertIn("Reserve with ₹30,000 per person", offers["Silver Pass"]["description"])
        text = json.dumps(main + land, ensure_ascii=False)
        self.assertNotIn("Festival Pass\"", text)
        self.assertNotIn("63500", text)
        llms = self.client.get("/llms.txt", HTTP_HOST="socialskiclub.com").content.decode()
        self.assertIn("Three festival passes: Platinum, Gold and Silver.", llms)
        self.assertNotIn("Festival Pass**", llms)


@override_settings(SITE_URL="https://socialskiclub.com",
                   ALLOWED_HOSTS=["socialskiclub.com", "www.socialskiclub.com", "soulski.socialskiclub.com"])
class CanonicalHostTests(TestCase):
    """www.socialskiclub.com redirects to socialskiclub.com in one hop, keeping path and query (11 Dec 2026)."""

    @classmethod
    def setUpTestData(cls):
        call_command("load_soulski", verbosity=0)

    def test_www_redirects_to_bare_domain(self):
        for path in ["/", "/faq/", "/the-week/?w=2", "/stay/"]:
            r = self.client.get(path, HTTP_HOST="www.socialskiclub.com")
            self.assertEqual(r.status_code, 301, path)
            self.assertEqual(r["Location"], "https://socialskiclub.com" + path)

    def test_bare_domain_and_landing_untouched(self):
        self.assertEqual(self.client.get("/faq/", HTTP_HOST="socialskiclub.com").status_code, 200)
        self.assertEqual(self.client.get("/", HTTP_HOST="soulski.socialskiclub.com").status_code, 200)


class CsrfFailureTests(TestCase):
    """A failed form check never shows Django's bare "CSRF verification failed" page (core/csrf.py, 9 Dec 2026)."""

    @classmethod
    def setUpTestData(cls):
        call_command("load_soulski", verbosity=0)

    def setUp(self):
        from django.test import Client
        self.c = Client(enforce_csrf_checks=True)

    def _token(self, url):
        r = self.c.get(url)
        return re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', r.content.decode()).group(1)

    def _code(self):
        return re.search(r"\b(\d{6})\b", mail.outbox[-1].subject).group(1)

    def test_second_tap_on_verify_after_sign_in_carries_on(self):
        login, verify = reverse("accounts:login"), reverse("accounts:verify")
        r = self.c.post(login, {"email": "new@guest.co", "csrfmiddlewaretoken": self._token(login)})
        self.assertRedirects(r, verify)
        old = self._token(verify)
        self.assertIn("no-store", self.c.get(verify)["Cache-Control"])  # never restored from cache with an old token
        code = self._code()
        r = self.c.post(verify, {"code": code, "csrfmiddlewaretoken": old})
        self.assertRedirects(r, reverse("accounts:profile"))  # signed in: the CSRF cookie is replaced
        r = self.c.post(verify, {"code": code, "csrfmiddlewaretoken": old}, HTTP_REFERER="http://testserver" + verify)
        self.assertRedirects(r, reverse("accounts:profile"))  # the late second tap: no 403, straight on

    def test_out_of_date_token_goes_back_to_the_form(self):
        login = reverse("accounts:login")
        self._token(login)  # this browser has a cookie
        from django.middleware.csrf import _get_new_csrf_string, _mask_cipher_secret
        stale = _mask_cipher_secret(_get_new_csrf_string())  # a token from an older cookie
        r = self.c.post(login, {"email": "a@b.co", "csrfmiddlewaretoken": stale}, HTTP_REFERER="http://testserver" + login)
        self.assertRedirects(r, login, fetch_redirect_response=False)
        self.assertContains(self.c.get(login), "refreshed it for you")
        self.assertEqual(len(mail.outbox), 0)  # nothing was sent

    def test_no_cookie_gets_a_friendly_page(self):
        r = self.c.post(reverse("accounts:login"), {"email": "a@b.co"})
        self.assertEqual(r.status_code, 403)
        self.assertContains(r, "try <em>that again</em>", status_code=403)
        self.assertContains(r, "allow cookies", status_code=403)
        self.assertNotContains(r, "CSRF verification failed", status_code=403)
        self.assertIn("csrftoken", r.cookies)  # Try again works straight away
        self.assertEqual(len(mail.outbox), 0)

    def test_foreign_origin_refused(self):
        login = reverse("accounts:login")
        token = self._token(login)
        r = self.c.post(login, {"email": "a@b.co", "csrfmiddlewaretoken": token}, HTTP_ORIGIN="https://evil.example")
        self.assertEqual(r.status_code, 403)
        self.assertContains(r, "try <em>that again</em>", status_code=403)
        self.assertEqual(len(mail.outbox), 0)

    def test_chat_gets_a_fresh_token_back(self):
        self._token(reverse("core:home"))
        r = self.c.post(reverse("chatbot:chat"), json.dumps({"message": "hi"}), content_type="application/json",
                        HTTP_X_CSRFTOKEN="x" * 64)
        self.assertEqual(r.status_code, 403)
        fresh = r.json()["csrf"]
        r = self.c.post(reverse("chatbot:chat"), json.dumps({"message": "hi"}), content_type="application/json",
                        HTTP_X_CSRFTOKEN=fresh)
        self.assertEqual(r.status_code, 200)


class TimeZoneTablesTests(TestCase):
    """MySQL without its time zone tables: the admin hides the date bar instead of crashing (core/dbtime.py)."""

    def test_admin_date_bar_hidden_without_time_zone_tables(self):
        from unittest import mock
        self.client.force_login(User.objects.create_superuser("boss@x.co", "pw-123456"))
        for name in ("admin:bookings_payment_changelist", "admin:bookings_paymentlink_changelist"):
            r = self.client.get(reverse(name))
            self.assertEqual(r.context["cl"].date_hierarchy, r.context["cl"].model_admin.date_hierarchy)
            with mock.patch("core.dbtime.time_zones_ok", return_value=False):
                r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 200)
            self.assertIsNone(r.context["cl"].date_hierarchy)

    def test_check_warns(self):
        from unittest import mock

        from core.dbtime import mysql_time_zone_tables
        self.assertEqual(mysql_time_zone_tables(None, databases=["default"]), [])
        with mock.patch("core.dbtime.time_zones_ok", return_value=False):
            self.assertEqual([w.id for w in mysql_time_zone_tables(None, databases=["default"])], ["core.W001"])

    def test_ai_daily_count_without_date_lookup(self):
        from chatbot import ai
        ChatLog.objects.create(message="q", intent="ai")
        ChatLog.objects.create(message="q", intent="faq")
        self.assertEqual(ai.used_today(), 1)
