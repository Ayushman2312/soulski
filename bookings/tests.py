"""Payment page, sales team review, emails and the CRM Excel round trip (29 Nov 2026).

Run:  python manage.py test bookings
"""
import io
import re
import shutil
import tempfile

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import User

from .models import Booking, BookingGuest, Payment, SalesTeamEmail

TMP = tempfile.mkdtemp(prefix="soulski-private-")


def png(size=(320, 640), colour=(36, 69, 58)):
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, "PNG")
    return SimpleUploadedFile("shot.png", out.getvalue(), content_type="image/png")


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", SECURE_SSL_REDIRECT=False,
                   PRIVATE_MEDIA_ROOT=TMP, TEAM_EMAIL="team@x.co")
class PaymentTests(TestCase):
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
        self.owner = User.objects.create_user("guest@x.co", full_name="Asha Rao")
        self.b = Booking.objects.create(user=self.owner, guests=2, package_unit_price=50000, deposit_unit=10000)
        BookingGuest.objects.create(booking=self.b, order=1, name="Asha Rao", phone="+91 90000 00000", email="guest@x.co")
        self.client.force_login(self.owner)

    def _pay_url(self, client=None):
        r = (client or self.client).get(reverse("bookings:pay_start", args=[self.b.ref]))
        self.assertEqual(r.status_code, 302)
        return r["Location"]

    def _upload(self, url, **extra):
        with self.captureOnCommitCallbacks(execute=True):  # emails go out once the payment is saved
            return self.client.post(url, {"plan": "deposit", "method": "upi", "proof": png(), "reference": "433512345678", **extra})

    def _decide(self, client, link, **data):
        with self.captureOnCommitCallbacks(execute=True):
            return client.post(link, data)

    def _review_links(self):
        m = [m for m in mail.outbox if "Verify payment" in m.subject]
        return m, [re.search(r"(/book/review/[^?\s\"]+)\?action=approve", x.body).group(1) for x in m]

    # ---------------------------------------------------------------- the payment page
    def test_payment_page_is_private(self):
        url = self._pay_url()
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "tripntonic@axisbank")
        self.assertContains(r, "<svg", html=False)  # the QR code
        self.assertContains(r, "upi://pay?pa=tripntonic@axisbank", html=False)
        self.assertContains(r, "am=20000.00", html=False)  # the deposit, 2 × ₹10,000
        self.assertNotContains(r, "am=100000.00", html=False)  # never the full amount (client, 29 Nov 2026)
        self.assertNotContains(r, "Full amount")
        self.assertNotContains(r, 'qr-c tl', html=False)  # no corner brackets on the QR
        self.assertContains(r, 'id="tab-bank"', html=False)
        self.assertIn("no-store", r["Cache-Control"])
        self.assertIn("noindex", r["X-Robots-Tag"])
        self.assertEqual(r["Referrer-Policy"], "same-origin")
        self.assertEqual(r["X-Frame-Options"], "DENY")
        # signed out: sign in first; anyone else (even signed in): 404
        self.assertEqual(Client().get(url).status_code, 302)
        intruder = Client()
        intruder.force_login(User.objects.create_user("intruder@x.co"))
        self.assertEqual(intruder.get(url).status_code, 404)
        self.assertEqual(intruder.get(reverse("bookings:pay_start", args=[self.b.ref])).status_code, 404)
        # the owner in another browser can't reuse the link (it opens a fresh one from their account instead)
        other_browser = Client()
        other_browser.force_login(self.owner)
        self.assertEqual(other_browser.get(url).status_code, 404)
        self.assertEqual(other_browser.get(self._pay_url(other_browser)).status_code, 200)
        # forged tokens
        self.assertEqual(self.client.get(url[:-6] + "abcdef/").status_code, 404)
        self.assertEqual(self.client.get(reverse("bookings:pay", args=["nope"])).status_code, 404)
        self.assertIn("Disallow: /book/pay/", self.client.get("/robots.txt").content.decode())

    def test_bad_links_are_refused_after_a_while(self):
        for _ in range(20):
            self.client.get(reverse("bookings:pay", args=["forged"]))
        # 20 forged links from this address: for the next hour even a real link is refused
        r = self.client.get(reverse("bookings:pay_start", args=[self.b.ref]))
        self.assertEqual(self.client.get(r["Location"]).status_code, 404)

    def test_upload_checks(self):
        url = self._pay_url()
        fake = SimpleUploadedFile("shot.png", b"<?php echo 'hi'; ?>", content_type="image/png")
        r = self.client.post(url, {"plan": "deposit", "method": "upi", "proof": fake})
        self.assertContains(r, "isn&#x27;t a readable image")
        self.assertEqual(Payment.objects.count(), 0)
        r = self._upload(url, plan="full")  # only the deposit can be paid here
        self.assertEqual(Payment.objects.count(), 0)
        r = self._upload(url, reference="<script>")
        self.assertContains(r, "Use only letters and numbers")
        self.assertEqual(self.client.post(url, {"plan": "deposit", "proof": png(), "website": "http://spam"}).status_code, 404)
        self.assertEqual(Payment.objects.count(), 0)

    # ---------------------------------------------------------------- approve
    def test_upload_then_approve_from_the_email(self):
        SalesTeamEmail.objects.create(email="sales1@x.co", name="Riya")
        SalesTeamEmail.objects.create(email="sales2@x.co")
        SalesTeamEmail.objects.create(email="old@x.co", is_active=False)
        url = self._pay_url()
        mail.outbox.clear()
        r = self._upload(url)
        self.assertRedirects(r, url)
        p = Payment.objects.get()
        self.assertEqual((p.amount, p.plan, p.method, p.reference, p.status), (20000, "deposit", "upi", "433512345678", "submitted"))
        self.assertTrue(p.proof.name.endswith(".jpg"))  # re-drawn as a fresh JPEG
        self.b.refresh_from_db()
        self.assertEqual(self.b.payment_status, "submitted")
        self.assertContains(self.client.get(url), "verifying your")
        self.assertEqual(self._upload(url).status_code, 302)  # nothing to pay while under review
        self.assertEqual(Payment.objects.count(), 1)

        sent, links = self._review_links()
        self.assertEqual(sorted(m.to[0] for m in sent), ["sales1@x.co", "sales2@x.co"])
        html = sent[0].alternatives[0][0]
        self.assertIn("cid:ssc-logo", html)
        self.assertIn("cid:payment-proof", html)
        self.assertIn("Approve now", html)
        self.assertIn("Reject", html)
        parts = [str(x.get("Content-ID", "")) for x in sent[0].message().walk()]
        self.assertIn("<ssc-logo>", parts)
        self.assertIn("<payment-proof>", parts)

        # opening the link (or an email scanner fetching it) changes nothing
        staff = Client()
        page = staff.get(links[0] + "?action=approve")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Verify")
        self.assertIn("noindex", page["X-Robots-Tag"])
        self.assertEqual(staff.get(links[0] + "proof/")["Content-Type"], "image/jpeg")
        p.refresh_from_db()
        self.assertEqual(p.status, "submitted")

        mail.outbox.clear()
        self._decide(staff, links[0], decision="approve")
        self._decide(staff, links[1], decision="approve")  # a second reviewer can't count it twice
        p.refresh_from_db()
        self.b.refresh_from_db()
        self.assertEqual((p.status, p.reviewed_by), ("approved", sent[0].to[0]))
        self.assertEqual((self.b.amount_paid, self.b.payment_status, self.b.status), (20000, "approved", Booking.DEPOSIT_PAID))
        guest = [m for m in mail.outbox if m.to == ["guest@x.co"]]
        self.assertEqual(len(guest), 1)
        self.assertIn("successfully verified by our team", guest[0].body)
        self.assertIn("cid:ssc-logo", guest[0].alternatives[0][0])

        # only the deposit is taken online: the page now says the place is secured, with no QR for the balance
        r = self.client.get(self._pay_url())
        self.assertContains(r, "Your place is <em>secured</em>", html=False)
        self.assertNotContains(r, "upi://pay", html=False)
        self.assertEqual(self._upload(self._pay_url()).status_code, 302)
        self.assertEqual(Payment.objects.count(), 1)

        # a removed reviewer's links stop working; a forged one never did
        SalesTeamEmail.objects.filter(email=sent[0].to[0]).update(is_active=False)
        self.assertEqual(Client().get(links[0]).status_code, 404)
        self.assertEqual(Client().get(links[0][:-8] + "xxxxxxx/").status_code, 404)

    # ---------------------------------------------------------------- reject
    def test_reject_with_a_reason_then_pay_again(self):
        url = self._pay_url()
        self._upload(url)
        sent, links = self._review_links()
        self.assertEqual(sent[0].to, ["team@x.co"])  # no sales emails yet: the team inbox gets it
        mail.outbox.clear()
        staff = Client()
        self.assertContains(staff.get(links[0] + "?action=reject"), "Why is it being rejected?")
        self._decide(staff, links[0], decision="reject", reason="failed", note="UPI shows the payment as pending.")
        p = Payment.objects.get()
        self.b.refresh_from_db()
        self.assertEqual((p.status, p.reason, self.b.payment_status, self.b.amount_paid), ("rejected", "failed", "rejected", 0))
        m = mail.outbox[-1]
        self.assertEqual(m.to, ["guest@x.co"])
        self.assertIn("The transaction was not successful", m.body)
        self.assertIn("UPI shows the payment as pending.", m.body)
        self.assertIn("cid:ssc-logo", m.alternatives[0][0])
        page = self.client.get(self._pay_url())
        self.assertContains(page, "couldn't verify your last payment")
        self._upload(self._pay_url())
        self.assertEqual(Payment.objects.filter(status="submitted").count(), 1)

    def test_admin_can_decide_and_see_the_screenshot(self):
        self._upload(self._pay_url())
        p = Payment.objects.get()
        admin = User.objects.create_superuser("boss@x.co", "pw-123456")
        c = Client()
        c.force_login(admin)
        self.assertEqual(c.get(reverse("bookings:admin_proof", args=[p.pk]))["Content-Type"], "image/jpeg")
        self.assertEqual(self.client.get(reverse("bookings:admin_proof", args=[p.pk])).status_code, 302)  # guests can't
        self._decide(c, reverse("admin:bookings_payment_changelist"), action="approve_selected", _selected_action=[p.pk])
        p.refresh_from_db()
        self.assertEqual((p.status, p.reviewed_by), ("approved", "boss@x.co"))


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", SECURE_SSL_REDIRECT=False)
class CRMTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_soulski", verbosity=0)

    def setUp(self):
        self.admin = User.objects.create_superuser("boss@x.co", "pw-123456")
        self.client.force_login(self.admin)
        owner = User.objects.create_user("web@x.co")
        self.b = Booking.objects.create(user=owner, guests=1, package_unit_price=50000, deposit_unit=10000)
        BookingGuest.objects.create(booking=self.b, order=1, name="Web Guest", phone="+91 1", email="web@x.co", sport="skier",
                                    level="beginner", age=30, weight_kg=70, height_cm=175, dietary="veg", gender="male")
        Booking.objects.create(user=owner, guests=1, payment_status="approved")

    def test_filter_and_export(self):
        cl = reverse("admin:bookings_crmbooking_changelist")
        r = self.client.get(cl)
        self.assertContains(r, "Export Excel")
        self.assertContains(r, "Import Excel")
        self.assertContains(r, "Pending <b>1</b>", html=False)
        r = self.client.get(cl + "?payment=approved")
        self.assertContains(r, "1 CRM record")
        r = self.client.get(cl + "export/?payment=pending")
        self.assertEqual(r["Content-Type"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        from openpyxl import load_workbook

        ws = load_workbook(io.BytesIO(r.content))["Bookings"]
        rows = list(ws.iter_rows(values_only=True))
        self.assertEqual(len(rows), 2)  # header + the one pending booking
        head = rows[0]
        row = dict(zip(head, rows[1]))
        self.assertEqual((row["Booking ref"], row["Guest name"], row["Sport"], row["Age"], row["Payment status"]),
                         (self.b.ref, "Web Guest", "Skier", 30, "Pending"))
        self.assertIn("Total (₹) (read only)", head)

    def test_import_updates_and_adds_offline_bookings_whose_guests_can_sign_in(self):
        from openpyxl import load_workbook

        r = self.client.get(reverse("admin:bookings_crmbooking_changelist") + "export/")
        wb = load_workbook(io.BytesIO(r.content))
        ws = wb["Bookings"]
        head = [c.value for c in ws[1]]
        col = {h.replace(" (read only)", ""): i for i, h in enumerate(head)}
        # update the web booking: a phone number and the payment status
        for row in ws.iter_rows(min_row=2):
            if row[col["Booking ref"]].value == self.b.ref:
                row[col["Mobile"]].value = "+91 99999 11111"
                row[col["Payment status"]].value = "Approved"
                row[col["Amount paid (₹)"]].value = 10000
        # an offline booking with two guests
        pass_name = __import__("catalog.models", fromlist=["Package"]).Package.objects.first().name
        for n, name in ((1, "Off Line"), (2, "Plus One")):
            vals = [""] * len(head)
            vals[col["Account email"]] = "Offline@X.co"
            vals[col["Pass"]] = pass_name
            vals[col["Week"]] = 2
            vals[col["Payment status"]] = "approved"
            vals[col["Guest no."]] = n
            vals[col["Guest name"]] = name
            vals[col["Mobile"]] = 9876543210
            vals[col["Sport"]] = "snowboarder"
            vals[col["Age"]] = 27.0
            vals[col["Total (₹)"]] = 1  # read only: ignored
            ws.append(vals)
        # a broken row is skipped and reported, the rest still imports
        bad = [""] * len(head)
        bad[col["Account email"]] = "bad@x.co"
        bad[col["Guest name"]] = "Bad Row"
        bad[col["Age"]] = "old"
        ws.append(bad)
        out = io.BytesIO()
        wb.save(out)
        upload = SimpleUploadedFile("crm.xlsx", out.getvalue())
        r = self.client.post(reverse("admin:bookings_crmbooking_changelist") + "import/", {"file": upload})
        self.assertContains(r, "Age should be a number")

        self.b.refresh_from_db()
        self.assertEqual((self.b.payment_status, self.b.amount_paid, self.b.people.get().phone), ("approved", 10000, "+91 99999 11111"))
        off = Booking.objects.get(user__email="offline@x.co")
        self.assertEqual((off.source, off.week, off.guests, off.payment_status), ("offline", 2, 2, "approved"))
        self.assertEqual([(g.order, g.name, g.phone, g.sport, g.age) for g in off.people.all()],
                         [(1, "Off Line", "9876543210", "snowboarder", 27), (2, "Plus One", "9876543210", "snowboarder", 27)])
        self.assertFalse(Booking.objects.filter(user__email="bad@x.co").exists())
        self.assertFalse(User.objects.filter(email="bad@x.co").exists())
        # importing the same file again updates, it doesn't duplicate
        r = self.client.post(reverse("admin:bookings_crmbooking_changelist") + "import/", {"file": SimpleUploadedFile("crm.xlsx", out.getvalue())})
        self.assertEqual(Booking.objects.filter(user__email="offline@x.co").count(), 1)  # same email + lead guest: same booking
        # the offline guest signs in with their email and a code, and sees the booking
        guest = Client()
        guest.post(reverse("accounts:login"), {"email": "offline@x.co"})
        code = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
        guest.post(reverse("accounts:verify"), {"code": code})
        self.assertContains(guest.get(reverse("accounts:dashboard")), off.ref)

    def test_import_rejects_other_files(self):
        r = self.client.post(reverse("admin:bookings_crmbooking_changelist") + "import/",
                             {"file": SimpleUploadedFile("crm.csv", b"a,b")})
        self.assertContains(r, "Please choose an .xlsx file")
        r = self.client.post(reverse("admin:bookings_crmbooking_changelist") + "import/",
                             {"file": SimpleUploadedFile("crm.xlsx", b"not really excel")})
        self.assertContains(r, "couldn")
