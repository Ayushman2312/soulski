"""End-to-end checks: every page renders, OTP sign-in works, bookings save, Barfi answers.

Run:  python manage.py test
"""
import json
import re

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import EmailOTP, User
from bookings.models import Booking
from catalog.models import Activity, Festival, LegalPage, Package
from chatbot.models import ChatLog


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", SECURE_SSL_REDIRECT=False)
class SiteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_soulski", verbosity=0)

    def test_public_pages_render(self):
        urls = [reverse(n) for n in ["core:home", "core:about", "core:safety", "core:faq", "core:contact",
                                     "catalog:activities", "catalog:packages", "catalog:stay", "catalog:week",
                                     "bookings:builder", "accounts:login"]]
        urls += [a.get_absolute_url() for a in Activity.objects.filter(is_active=True)]
        urls += [p.get_absolute_url() for p in LegalPage.objects.all()]
        for u in urls:
            with self.subTest(url=u):
                r = self.client.get(u)
                self.assertEqual(r.status_code, 200, u)
                self.assertContains(r, 'id="barfi"', html=False)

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

    def test_booking_flow_with_login_in_the_middle(self):
        data = {"package": "comfort", "guests": "2", "week": "1", "act_snowmobile": "2", "act_wazwan-dinner": "1", "notes": "Twin room"}
        r = self.client.post(reverse("bookings:builder"), data)
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("accounts:login"), r["Location"])
        self.client.post(reverse("accounts:login") + "?next=/book/%3Fresume%3D1", {"email": "b@c.co", "next": "/book/?resume=1"})
        code = self._code_from_mail()
        self.client.post(reverse("accounts:verify"), {"code": code})
        r = self.client.get(reverse("bookings:builder") + "?resume=1")
        self.assertContains(r, "just as you left it")
        r = self.client.post(reverse("bookings:builder"), data)
        b = Booking.objects.get()
        self.assertRedirects(r, reverse("accounts:booking", args=[b.ref]))
        pkg = Package.objects.get(slug="comfort")
        snow = Activity.objects.get(slug="snowmobile")
        # the Wazwan dinner is already included in the Comfort Pass, so it is not charged again
        self.assertEqual(b.total, pkg.price_now * 2 + snow.price_per_person * 2)  # early-bird price while it applies
        self.assertEqual([ln.activity.slug for ln in b.lines.all()], ["snowmobile"])
        self.assertTrue(any(b.ref in m.subject for m in mail.outbox))
        self.assertContains(self.client.get(reverse("accounts:booking", args=[b.ref])), b.ref)

    def test_extra_hotel_nights_are_charged_per_guest_per_night(self):
        self.client.force_login(User.objects.create_user("n@x.co"))
        self.client.post(reverse("bookings:builder"), {"package": "comfort", "guests": "2", "week": "2", "act_extra-night-premium": "3",
                                                       "act_snow-yoga": "2"})
        b = Booking.objects.get()
        night = Activity.objects.get(slug="extra-night-premium")
        line = b.lines.get()  # snow yoga is not sold as an add-on, so only the hotel nights are booked
        self.assertEqual((line.activity, line.people, line.nights), (night, 2, 3))
        self.assertEqual(b.activities_total, night.price_per_person * 2 * 3)

    def _book(self, **data):
        self.client.post(reverse("bookings:builder"), {"package": "comfort", "guests": "1", **data})

    def test_early_bird_price_until_the_deadline(self):
        from datetime import timedelta

        from django.utils import timezone

        fest, comfort = Festival.current(), Package.objects.get(slug="comfort")
        fest.early_bird_ends = timezone.localdate() + timedelta(days=5)
        fest.save()
        self.assertTrue(comfort.on_offer)
        # Comfort has a fixed pre-sale price (₹97,000 against ₹1,05,500), which wins over the percentage
        self.assertEqual((comfort.price_per_person, comfort.presale_price), (105500, 97000))
        self.assertEqual(comfort.price_now, 97000)
        self.assertEqual(comfort.offer_label, "Pre-sale price")
        comfort.presale_price = None  # without one, the festival's early-bird percentage applies
        self.assertEqual(comfort.price_now, round(comfort.price_per_person * (100 - fest.early_bird_percent) / 100))
        comfort.refresh_from_db()
        self.assertEqual(Package.objects.get(slug="freeride").price_now, Package.objects.get(slug="freeride").price_per_person)
        r = self.client.get("/")
        self.assertContains(r, "<s>₹1,05,500</s>", html=False)
        self.assertContains(r, "Pre-sale price")
        # Comfort always shows its breakdown: ₹63,500 + ₹42,000 accommodation = ₹1,05,500
        self.assertEqual((comfort.festival_price, comfort.accommodation_price), (63500, 42000))
        self.assertContains(r, "Accommodation cost <b>₹42,000</b>", html=False)
        # they're passes, not packages; the old address redirects
        self.assertRedirects(self.client.get("/packages/"), "/passes/", status_code=301)
        self.client.force_login(User.objects.create_user("eb@x.co"))
        self._book(week="1")
        self.assertEqual(Booking.objects.get().package_unit_price, comfort.price_now)
        fest.early_bird_ends = timezone.localdate()  # the offer has ended today
        fest.save()
        self.assertFalse(comfort.on_offer)
        self.assertEqual(comfort.price_now, comfort.price_per_person)

    def test_batches_are_capped(self):
        fest = Festival.current()
        fest.batch_size = 3
        fest.save()
        self.client.force_login(User.objects.create_user("cap@x.co"))
        self._book()  # no week chosen
        self._book(week="1", guests="4")  # more than the batch holds
        self.assertEqual(Booking.objects.count(), 0)
        self._book(week="1", guests="3")
        self._book(week="1", guests="1")  # week 1 is now full
        self._book(package="apres", guests="2")  # the Après Pass doesn't use a batch
        self.assertEqual(list(Booking.objects.order_by("created_at").values_list("package__slug", "week", "guests")),
                         [("comfort", 1, 3), ("apres", None, 2)])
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
