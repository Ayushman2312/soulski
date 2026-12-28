"""The event passes page, /pass (28 Dec 2026): admin upload, quantities, details, terms, payment, emails and CRM.

Run:  python manage.py test bookings
"""
import io
import shutil
import tempfile

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User

from . import crm
from .models import Booking, EventPass, Payment, SalesTeamEmail
from .tests import png

TMP = tempfile.mkdtemp(prefix="soulski-passes-")


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", SECURE_SSL_REDIRECT=False,
                   PRIVATE_MEDIA_ROOT=TMP, TEAM_EMAIL="team@x.co", PRIVATE_LINKS_BLOCK_EMPTY_UA=False,
                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class EventPassTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_soulski", verbosity=0)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.a = EventPass.objects.create(name="Alpha Pass", price=2500, terms="Alpha terms.\n\n<b>No refunds</b>", image=png((1080, 1350)), order=1)
        self.b = EventPass.objects.create(name="Beta Pass", price=4000, terms="Beta terms.", image=png((1080, 1350)), order=2)
        self.user = User.objects.create_user("buyer@x.co")

    def _choose(self, a=2, b=1):
        return self.client.post("/pass/", {f"qty_{self.a.pk}": a, f"qty_{self.b.pk}": b})

    def _people(self, n, **extra):
        data = {"g-TOTAL_FORMS": n, "g-INITIAL_FORMS": 0, "g-MIN_NUM_FORMS": n, "g-MAX_NUM_FORMS": n}
        for i in range(n):
            data.update({f"g-{i}-name": f"Guest {i + 1}", f"g-{i}-phone": f"+91 90000 0000{i}", f"g-{i}-age": 25 + i})
        return {**data, f"terms_{self.a.pk}": "on", f"terms_{self.b.pk}": "on", **extra}

    def _order(self):
        self.client.force_login(self.user)
        self._choose()
        r = self.client.post("/pass/details/", self._people(3))
        self.assertEqual(r.status_code, 302, r.content[:200])
        return Booking.objects.get(kind=Booking.PASS), r["Location"]

    # ---------------------------------------------------------------- admin
    def _admin_post(self, image):
        self.client.force_login(User.objects.create_superuser(f"boss{User.objects.count()}@x.co", "pw"))
        return self.client.post(reverse("admin:bookings_eventpass_add"), {
            "name": "Gamma", "price": 999, "terms": "T", "is_active": "on", "order": 3, "image": image})

    def test_admin_upload_takes_any_size(self):
        self.client.force_login(User.objects.create_superuser("root@x.co", "pw"))
        self.assertContains(self.client.get(reverse("admin:bookings_eventpass_add")), "1080 × 1350 px")
        for size in ((1350, 1080), (200, 300), (1080, 1080), (3000, 500)):
            self.assertEqual(self._admin_post(png(size)).status_code, 302, size)
        r = self._admin_post(SimpleUploadedFile("x.png", b"not an image", content_type="image/png"))
        self.assertEqual(r.status_code, 200)  # still has to be an image
        EventPass.objects.filter(name="Gamma").delete()
        self.assertEqual(self._admin_post(png((1080, 1350))).status_code, 302)
        p = EventPass.objects.get(name="Gamma")
        r = self.client.get(p.image.url)
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "image/jpeg"))
        self.assertIn("immutable", r["Cache-Control"])
        r.close()
        # saving again without a new image keeps the current one
        self.client.post(reverse("admin:bookings_eventpass_change", args=[p.pk]), {
            "name": "Gamma 2", "price": 999, "terms": "T", "is_active": "on", "order": 3})
        self.assertEqual(EventPass.objects.get(pk=p.pk).image.name, p.image.name)
        self.assertEqual(EventPass.objects.get(pk=p.pk).name, "Gamma 2")

    def test_images_view_serves_nothing_else(self):
        for name in ("nope.jpg", "..%2Fpayment-proofs", "../../manage.py"):
            self.assertEqual(self.client.get("/pass/image/" + name).status_code, 404, name)

    # ---------------------------------------------------------------- step 1
    def test_page_shows_every_active_pass(self):
        r = self.client.get("/pass/")
        for x in ("Alpha Pass", "Beta Pass", "₹2,500", "₹4,000", self.a.image.url, self.b.image.url, f'name="qty_{self.a.pk}"'):
            self.assertContains(r, x, html=False)
        self.assertContains(r, "noindex")
        self.assertEqual(self.client.get("/pass").status_code, 301)
        self.b.is_active = False
        self.b.save()
        self.assertNotContains(self.client.get("/pass/"), "Beta Pass")
        EventPass.objects.update(is_active=False)
        self.assertContains(self.client.get("/pass/"), "Passes are not on sale right now")

    def test_book_page_is_unchanged(self):
        r = self.client.get("/book/")
        self.assertContains(r, "Platinum Pass")
        self.assertNotContains(r, "Alpha Pass")

    def test_quantities(self):
        self.assertRedirects(self._choose(0, 0), "/pass/#steps", fetch_redirect_response=False)
        self.assertRedirects(self.client.get("/pass/details/"), "/pass/#steps", fetch_redirect_response=False)
        self._choose(2, 99)  # a pass has no limit of its own
        r = self.client.get("/pass/")
        self.assertEqual((r.context["count"], r.context["total"]), (101, 2 * 2500 + 99 * 4000))
        self._choose(1, 999999999)  # more than one form can carry: refused, and the last choice is kept
        r = self.client.get("/pass/")
        self.assertContains(r, "To buy more than 300 passes together")
        self.assertEqual(r.context["count"], 101)
        self._choose("abc", -4)
        self.assertEqual(self.client.get("/pass/").context["count"], 0)
        self._choose()
        # signed out: sign in first, then straight back here
        r = self.client.get("/pass/details/")
        self.assertContains(r, "Sign in with your email")
        self.assertContains(r, 'value="/pass/details/#steps"', html=False)

    def test_sign_in_returns_to_the_details(self):
        import re

        self._choose()
        self.client.post(reverse("accounts:login"), {"email": "new@x.co", "next": "/pass/details/#steps"})
        code = re.search(r"\b(\d{6})\b", mail.outbox[-1].subject).group(1)
        r = self.client.post(reverse("accounts:verify"), {"code": code})
        self.assertRedirects(r, "/pass/details/#steps", fetch_redirect_response=False)
        self.assertEqual(len(self.client.get("/pass/details/").context["guests"]), 3)  # the choice was kept

    # ---------------------------------------------------------------- step 2
    def test_details_and_terms_are_required(self):
        self.client.force_login(self.user)
        self._choose()
        r = self.client.get("/pass/details/")
        self.assertContains(r, "Alpha terms.")
        self.assertContains(r, "&lt;b&gt;No refunds&lt;/b&gt;", html=False)  # typed text, never HTML
        self.assertContains(r, "Beta terms.")
        bad = self._people(3)
        del bad[f"terms_{self.b.pk}"]
        r = self.client.post("/pass/details/", bad)
        self.assertContains(r, "Please agree to the terms of the Beta Pass to continue.")
        self.assertNotContains(r, "Please agree to the terms of the Alpha Pass")
        for field, value, message in (("g-0-name", "", "This field is required"), ("g-1-phone", "12", "Enter a valid mobile number"),
                                      ("g-2-age", "200", "Enter an age between 5 and 90")):
            self.assertContains(self.client.post("/pass/details/", self._people(3, **{field: value})), message)
        self.assertContains(self.client.post("/pass/details/", self._people(1)), "Your details")  # fewer guests than passes
        self.assertEqual(Booking.objects.count(), 0)
        self._choose(1, 0)  # only the chosen pass's terms are asked
        self.assertNotContains(self.client.get("/pass/details/"), "Beta terms.")

    def test_order(self):
        b, _ = self._order()
        self.assertEqual((b.total, b.guests, b.items_label), (9000, 3, "Alpha Pass × 2, Beta Pass × 1"))
        self.assertEqual([(g.name, g.event_pass.name, g.age) for g in b.people.all()],
                         [("Guest 1", "Alpha Pass", 25), ("Guest 2", "Alpha Pass", 26), ("Guest 3", "Beta Pass", 27)])
        self.assertEqual(b.passes.first().terms, self.a.terms)
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["buyer@x.co", "team@x.co"])
        # a new price or new terms never change an order already made
        EventPass.objects.update(price=1, terms="new")
        self.assertEqual(Booking.objects.get(pk=b.pk).total, 9000)
        # ordering again before paying updates the same order
        self._choose(1, 0)
        self.client.post("/pass/details/", self._people(1))
        b = Booking.objects.get(kind=Booking.PASS)
        self.assertEqual((b.guests, b.passes.count(), b.people.count()), (1, 1, 1))

    def test_a_festival_booking_is_never_reused(self):
        Booking.objects.create(user=self.user, guests=1, package_unit_price=95000)
        self._order()
        self.assertEqual(Booking.objects.count(), 2)

    def test_the_largest_order(self):
        self.client.force_login(self.user)
        self._choose(100, 200)
        data = self._people(300, **{f"g-{i}-age": 30 for i in range(300)}, **{f"g-{i}-phone": "+91 90000 00000" for i in range(300)})
        self.assertEqual(self.client.post("/pass/details/", data).status_code, 302)
        b = Booking.objects.get(kind=Booking.PASS)
        self.assertEqual((b.guests, b.people.count(), b.total), (300, 300, 100 * 2500 + 200 * 4000))

    # ---------------------------------------------------------------- payment
    def test_pay_screenshot_and_emails(self):
        SalesTeamEmail.objects.create(email="sales1@x.co")
        SalesTeamEmail.objects.create(email="sales2@x.co")
        b, start = self._order()
        url = self.client.get(start)["Location"]
        r = self.client.get(url)
        self.assertContains(r, "am=9000.00", html=False)
        self.assertContains(r, "Alpha Pass")
        self.assertNotContains(r, 'value="custom"', html=False)  # the full amount only
        self.assertNotContains(r, 'value="deposit"', html=False)
        self.assertEqual(self.client.get(url + "qr/?amount=5000").status_code, 404)
        self.client.post(url, {"plan": "custom", "custom_amount": 5000, "method": "upi", "proof": png()})
        self.assertEqual(Payment.objects.count(), 0)
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post(url, {"plan": "full", "method": "upi", "proof": png(), "reference": "433512345678"})
        self.assertRedirects(r, reverse("accounts:booking", args=[b.ref]))
        self.assertEqual(Payment.objects.get().amount, 9000)
        # the guest who paid and every sales address, each with the screenshot, names, numbers and ages
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["buyer@x.co", "sales1@x.co", "sales2@x.co"])
        for m in mail.outbox:
            html = m.alternatives[0][0]
            for text in ("Guest 3", "+91 90000 00002", "27 yrs", "cid:payment-proof"):
                self.assertIn(text, html, m.to)
            self.assertTrue(any(a.get("Content-ID") == "<payment-proof>" for a in m.attachments), m.to)
            for text in (html, m.body, m.subject):
                self.assertNotIn("SOULSKI", text)
        # the guest only sees a thank-you, nothing about waiting or verifying (client, 28 Dec 2026)
        guest = next(m for m in mail.outbox if m.to == ["buyer@x.co"])
        page = self.client.get(reverse("accounts:booking", args=[b.ref])).content.decode()
        for text in (page, self.client.get(reverse("accounts:dashboard")).content.decode(), guest.alternatives[0][0], guest.body):
            self.assertIn("Thank you for making the", text)
            for word in ("await", "verif", "under review", "Requested"):
                self.assertNotIn(word, text)
        for text in (page, guest.alternatives[0][0], guest.body):
            self.assertIn("Our team will reach out to you shortly.", text)
        self.assertRedirects(self.client.get(url), reverse("accounts:booking", args=[b.ref]))  # the used link says the same
        # the sales email has no approve / reject (client, 28 Dec 2026): the payment is approved in the admin
        for m in mail.outbox:
            for text in (m.alternatives[0][0], m.body):
                for word in ("approve", "reject", "/book/review/"):
                    self.assertNotIn(word, text.lower())
        mail.outbox.clear()
        staff = self.client_class()
        staff.force_login(User.objects.create_superuser("boss@x.co", "pw"))
        with self.captureOnCommitCallbacks(execute=True):
            staff.post(reverse("admin:bookings_payment_changelist"), {"action": "approve_selected", "_selected_action": [Payment.objects.get().pk]})
        b.refresh_from_db()
        self.assertEqual((b.status, b.payment_status, b.balance), (Booking.PAID, Booking.PAY_APPROVED, 0))
        self.assertEqual([m.to for m in mail.outbox], [["buyer@x.co"]])
        self.assertNotIn("festival", mail.outbox[0].body.lower())
        for page in (reverse("accounts:dashboard"), reverse("accounts:booking", args=[b.ref])):
            self.assertContains(self.client.get(page), "Alpha Pass")

    def test_festival_guests_still_get_no_extra_email(self):
        from . import payments

        b = Booking.objects.create(user=self.user, guests=1, package_unit_price=50000, deposit_unit=10000)
        with self.captureOnCommitCallbacks(execute=True):
            payments.submit(b, "deposit", 10000, "upi", "", payments.clean_screenshot(png()), None, "http://testserver")
        self.assertEqual([m.to for m in mail.outbox], [["team@x.co"]])

    # ---------------------------------------------------------------- admin lists and Excel
    def test_admin_and_crm(self):
        b, _ = self._order()
        self.client.force_login(User.objects.create_superuser("root@x.co", "pw"))
        for name in ("booking", "crmbooking"):
            self.assertContains(self.client.get(reverse(f"admin:bookings_{name}_changelist") + "?kind__exact=pass"), "Alpha Pass × 2, Beta Pass × 1")
            self.assertContains(self.client.get(reverse(f"admin:bookings_{name}_change", args=[b.pk])), "Terms the guest agreed to")
        data = crm.export_workbook(Booking.objects.all())
        from openpyxl import load_workbook

        ws = load_workbook(io.BytesIO(data))[crm.SHEET]
        rows = list(ws.iter_rows(values_only=True))
        self.assertEqual([r[-1] for r in rows[1:]], ["Alpha Pass", "Alpha Pass", "Beta Pass"])
        result = crm.import_workbook(SimpleUploadedFile("crm.xlsx", data))  # the export goes back in cleanly
        self.assertEqual((result.errors, result.updated, result.created), ([], 1, 0))
        b = Booking.objects.get(pk=b.pk)
        self.assertEqual((b.total, b.package, b.items_label), (9000, None, "Alpha Pass × 2, Beta Pass × 1"))
