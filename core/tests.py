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
        data = {"package": "freeride", "guests": "2", "week": "1", "room": "premium", "occupancy": "shared",
                "act_snowmobile": "2", "act_wazwan-dinner": "1", "notes": "Sharing with my friend"}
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
        pkg = Package.objects.get(slug="freeride")
        snow = Activity.objects.get(slug="snowmobile")
        # Premium Room ₹14,000 a night, twin sharing: ₹7,000 x 6 nights = ₹42,000 per guest
        self.assertEqual((b.room.slug, b.occupancy, b.room_nights, b.room_unit_price), ("premium", "shared", 6, 42000))
        self.assertEqual(pkg.price_now + b.room_unit_price, 105500)  # Free Ride Pass + shared Premium Room
        # the Wazwan dinner is already included in the Free Ride Pass, so it is not charged again
        self.assertEqual(b.total, pkg.price_now * 2 + 42000 * 2 + snow.price_per_person * 2)
        self.assertEqual([ln.activity.slug for ln in b.lines.all()], ["snowmobile"])
        self.assertTrue(any(b.ref in m.subject for m in mail.outbox))
        page = self.client.get(reverse("accounts:booking", args=[b.ref]))
        self.assertContains(page, b.ref)
        self.assertContains(page, "Premium Room · twin sharing")

    def test_rooms_sharing_and_solo(self):
        self.client.force_login(User.objects.create_user("room@x.co"))
        self._book(week="1", room="premium", occupancy="solo")
        self._book(week="1", room="executive", occupancy="shared")
        self._book(week="1", room="executive", occupancy="solo")
        self._book(week="1")  # no accommodation
        self._book(package="apres", room="premium", occupancy="solo")  # the Après Pass can't add a room
        got = list(Booking.objects.order_by("created_at").values_list("package__slug", "room__slug", "room_unit_price"))
        self.assertEqual(got, [("freeride", "premium", 84000), ("freeride", "executive", 51000), ("freeride", "executive", 102000),
                               ("freeride", None, 0), ("apres", None, 0)])
        self.assertEqual(Booking.objects.order_by("created_at").first().total, 63500 + 84000)
        # deposit per person: ₹42,000 with accommodation (shared or solo), ₹21,000 for the pass alone, ₹5,000 for the Après Pass
        self.assertEqual(list(Booking.objects.order_by("created_at").values_list("deposit_unit", flat=True)), [42000, 42000, 42000, 21000, 5000])
        self.assertContains(self.client.get(reverse("catalog:stay")), "Twin sharing ₹42,000 · Solo ₹84,000 per person")

    def test_extra_hotel_nights_follow_the_room_rate(self):
        self.client.force_login(User.objects.create_user("n@x.co"))
        # sharing a Premium Room (₹14,000 a night): each guest pays ₹7,000 per extra night
        self.client.post(reverse("bookings:builder"), {"package": "freeride", "guests": "2", "week": "2", "room": "premium",
                                                       "occupancy": "shared", "act_extra-night-premium": "3", "act_snow-yoga": "2"})
        b = Booking.objects.get()
        night = Activity.objects.get(slug="extra-night-premium")
        self.assertEqual((night.price_per_person, night.price_unit), (14000, "per room, per night"))
        line = b.lines.get()  # snow yoga is not sold as an add-on, so only the hotel nights are booked
        self.assertEqual((line.activity, line.people, line.nights, line.unit_price), (night, 2, 3, 7000))
        self.assertEqual(b.activities_total, 7000 * 2 * 3)
        # solo in a Premium Executive Room: the full ₹17,000 per extra night
        self.client.post(reverse("bookings:builder"), {"package": "freeride", "guests": "1", "week": "2", "room": "executive",
                                                       "occupancy": "solo", "act_extra-night-executive": "2"})
        self.assertEqual(Booking.objects.order_by("-created_at").first().lines.get().unit_price, 17000)
        # without accommodation, extra nights can't be added
        self.client.post(reverse("bookings:builder"), {"package": "freeride", "guests": "1", "week": "2", "act_extra-night-premium": "2",
                                                       "act_snowmobile": "1"})
        self.assertEqual([ln.activity.slug for ln in Booking.objects.order_by("-created_at").first().lines.all()], ["snowmobile"])

    def _book(self, **data):
        self.client.post(reverse("bookings:builder"), {"package": "freeride", "guests": "1", **data})

    def test_offer_price_until_the_deadline(self):
        from datetime import timedelta

        from django.utils import timezone

        fest, pkg = Festival.current(), Package.objects.get(slug="freeride")
        self.assertEqual(pkg.name, "Free Ride Pass")
        self.assertFalse(Package.objects.filter(slug="comfort").exists())
        self.assertEqual(pkg.price_now, 63500)  # no offer configured
        fest.early_bird_ends = timezone.localdate() + timedelta(days=5)
        fest.save()
        pkg.early_bird, pkg.presale_price = True, 60000
        pkg.save()
        self.assertTrue(pkg.on_offer)
        self.assertEqual((pkg.price_now, pkg.offer_label), (60000, "Pre-sale price"))  # a fixed pre-sale price wins
        r = self.client.get("/")
        self.assertContains(r, "<s>₹63,500</s>", html=False)
        self.assertContains(r, "Pre-sale price")
        pkg.presale_price = None  # without one, the festival's early-bird percentage applies
        self.assertEqual(pkg.price_now, round(pkg.price_per_person * (100 - fest.early_bird_percent) / 100))
        pkg.save()
        # they're passes, not packages; the old address redirects
        self.assertRedirects(self.client.get("/packages/"), "/passes/", status_code=301)
        self.client.force_login(User.objects.create_user("eb@x.co"))
        self._book(week="1")
        self.assertEqual(Booking.objects.get().package_unit_price, pkg.price_now)
        fest.early_bird_ends = timezone.localdate()  # the offer has ended today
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
        self._book(week="1", guests="1")  # week 1 is now full
        self._book(package="apres", guests="2")  # the Après Pass doesn't use a batch
        self.assertEqual(list(Booking.objects.order_by("created_at").values_list("package__slug", "week", "guests")),
                         [("freeride", 1, 3), ("apres", None, 2)])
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
