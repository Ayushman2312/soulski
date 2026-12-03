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

from .models import Booking, BookingGuest, Payment, PaymentLink, SalesTeamEmail

TMP = tempfile.mkdtemp(prefix="soulski-private-")


def png(size=(320, 640), colour=(36, 69, 58)):
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, "PNG")
    return SimpleUploadedFile("shot.png", out.getvalue(), content_type="image/png")


BROWSER = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", SECURE_SSL_REDIRECT=False,
                   PRIVATE_MEDIA_ROOT=TMP, TEAM_EMAIL="team@x.co", PRIVATE_LINKS_BLOCK_EMPTY_UA=False)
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
        self.assertContains(r, 'value="deposit" data-amount="₹20,000" data-value="20000" checked', html=False)  # chosen by default
        self.assertContains(r, "am=100000.00", html=False)  # the full amount too (3 Dec 2026), at the UPI limit
        self.assertContains(r, "Full amount")
        self.assertContains(r, 'value="custom"', html=False)  # and a custom amount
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
        r = self._upload(url, plan="custom", custom_amount="500")  # below the smallest custom amount
        self.assertContains(r, "Enter an amount between ₹1,000 and ₹1,00,000")
        r = self._upload(url, plan="custom", custom_amount="100001")  # more than the balance
        self.assertContains(r, "Enter an amount between")
        r = self._upload(url, plan="custom")  # no amount
        self.assertContains(r, "Enter the amount you are paying")
        r = self._upload(url, plan="request")  # no payment link was opened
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
        booking_page = reverse("accounts:booking", args=[self.b.ref])
        self.assertRedirects(r, booking_page)  # on to the booking: "verifying your payment", no I've paid
        p = Payment.objects.get()
        self.assertEqual((p.amount, p.plan, p.method, p.reference, p.status), (20000, "deposit", "upi", "433512345678", "submitted"))
        self.assertTrue(p.proof.name.endswith(".jpg"))  # re-drawn as a fresh JPEG
        self.b.refresh_from_db()
        self.assertEqual(self.b.payment_status, "submitted")
        page = self.client.get(booking_page)
        self.assertContains(page, "verifying your payment screenshot")
        self.assertNotContains(page, reverse("bookings:pay_start", args=[self.b.ref]))  # no Pay now while under review
        # the link is used up: opening it again (or Back) lands on the booking, never on "I've paid"
        self.assertRedirects(self.client.get(url), booking_page)
        self.assertNotContains(self.client.get(url, follow=True), "I&#x27;ve paid")
        self.assertRedirects(self._upload(url), booking_page)
        self.assertRedirects(self.client.get(reverse("bookings:pay_start", args=[self.b.ref])), booking_page)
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

        # the balance can still be paid online (3 Dec 2026): the full balance is now the default
        self.assertContains(self.client.get(booking_page), "Your place is secured. The balance of")
        r = self.client.get(reverse("bookings:pay_start", args=[self.b.ref]), follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'value="full" data-amount="₹80,000" data-value="80000" checked', html=False)
        self.assertContains(r, "am=80000.00", html=False)
        self.assertNotContains(r, 'value="deposit"', html=False)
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

    # ---------------------------------------------------------------- links expire; Pay now opens a new one
    def test_links_expire_and_pay_now_opens_a_new_one(self):
        booking_page = reverse("accounts:booking", args=[self.b.ref])
        url = self._pay_url()
        r = self.client.get(url)
        self.assertRegex(r.content.decode(), r'data-seconds="(899|900)"')  # 15 minutes (a second may tick by)
        self.assertContains(r, 'id="pay-timer"', html=False)
        with override_settings(PAYMENT_LINK_MINUTES=0):  # time's up
            r = self.client.get(url, follow=True)
            self.assertEqual(r.redirect_chain[-1][0], booking_page)
            self.assertContains(r, "payment links work for 0 minutes")
            self.assertRedirects(self._upload(url), booking_page)
        self.assertEqual(Payment.objects.count(), 0)
        # the account shows Pay now on the booking and on the dashboard; each press opens a new link for the same booking
        pay_now = reverse("bookings:pay_start", args=[self.b.ref])
        self.assertContains(self.client.get(booking_page), pay_now)
        self.assertContains(self.client.get(reverse("accounts:dashboard")), f'class="btn dk sm bk-pay" href="{pay_now}"', html=False)
        fresh = self._pay_url()
        self.assertNotEqual(fresh, url)
        self.assertEqual(self.client.get(fresh).status_code, 200)
        self.assertEqual(Booking.objects.count(), 1)

    # ---------------------------------------------------------------- amounts (3 Dec 2026)
    def test_custom_amount(self):
        url = self._pay_url()
        self._upload(url, plan="custom", custom_amount="25000")
        p = Payment.objects.get()
        self.assertEqual((p.amount, p.plan, p.method), (25000, "custom", "upi"))

    def test_qr_for_a_custom_amount(self):
        url = self._pay_url()
        qr = url + "qr/"
        d = self.client.get(qr, {"amount": "5000"}).json()
        self.assertTrue(d["ok"] and d["upi"])
        self.assertIn("am=5000.00", d["uri"])
        self.assertIn("<svg", d["qr"])
        self.assertEqual(self.client.get(qr, {"amount": "999999"}).status_code, 400)
        self.assertEqual(self.client.get(qr, {"amount": "abc"}).status_code, 400)
        intruder = Client()
        intruder.force_login(User.objects.create_user("nosy@x.co"))
        self.assertEqual(intruder.get(qr, {"amount": "5000"}).status_code, 404)

    def test_above_the_upi_limit_only_bank_transfer(self):
        self.b.package_unit_price = 150000  # 2 × ₹1,50,000: the full amount is over ₹1,00,000
        self.b.save()
        url = self._pay_url()
        r = self.client.get(url)
        self.assertContains(r, "am=20000.00", html=False)  # the deposit can still go by UPI
        self.assertNotContains(r, "am=300000.00", html=False)  # never a UPI QR above the limit
        self.assertContains(r, "UPI payments are limited to ₹1,00,000")
        d = self.client.get(url + "qr/", {"amount": "150000"}).json()
        self.assertEqual((d["ok"], d["upi"]), (True, False))
        self._upload(url, plan="full", method="upi")  # whatever the browser says, it can only be a bank transfer
        p = Payment.objects.get()
        self.assertEqual((p.amount, p.plan, p.method), (300000, "full", "bank"))

    # ---------------------------------------------------------------- Send payment link from the admin (3 Dec 2026)
    def _send_link(self, client, amount, note="Balance for your passes"):
        with self.captureOnCommitCallbacks(execute=True):
            return client.post(reverse("admin:bookings_booking_send_link", args=[self.b.pk]), {"amount": amount, "note": note})

    def test_send_payment_link_from_the_admin(self):
        boss = Client()
        boss.force_login(User.objects.create_superuser("boss@x.co", "pw-123456"))
        # the button is on every booking row and on the booking page, with the popup
        r = boss.get(reverse("admin:bookings_booking_changelist"))
        self.assertContains(r, "Send payment link")
        self.assertContains(r, 'id="ssk-pl"', html=False)
        self.assertContains(r, f'data-ref="{self.b.ref}"', html=False)
        r = boss.get(reverse("admin:bookings_booking_change", args=[self.b.pk]))
        self.assertContains(r, "Send payment link")
        self.assertContains(boss.get(reverse("admin:bookings_crmbooking_changelist")), 'id="ssk-pl"', html=False)
        # bad amounts are refused; guests can't use it
        self.assertEqual(self._send_link(boss, "100001").status_code, 400)
        self.assertEqual(self._send_link(boss, "abc").status_code, 400)
        self.assertEqual(self._send_link(self.client, "5000").status_code, 302)  # not staff: admin sign-in
        self.assertEqual(PaymentLink.objects.count(), 0)

        mail.outbox.clear()
        r = self._send_link(boss, "45,000")
        self.assertTrue(r.json()["ok"])
        link = PaymentLink.objects.get()
        self.assertEqual((link.amount, link.sent_to, link.sent_by, link.note), (45000, "guest@x.co", "boss@x.co", "Balance for your passes"))
        m = mail.outbox[-1]
        self.assertEqual(m.to, ["guest@x.co"])
        self.assertIn("₹45,000", m.subject)
        self.assertIn("cid:ssc-logo", m.alternatives[0][0])
        self.assertIn("Balance for your passes", m.alternatives[0][0])
        path = re.search(r"https?://[^/\s]+(/book/pay/link/[^\s\"]+/)", m.body).group(1)

        # signed out: sign in first, then straight back to the link
        r = Client().get(path)
        self.assertEqual(r.status_code, 302)
        self.assertIn("/account/login/?next=/book/pay/link/", r["Location"])
        # signed in with another account: no 404, but "sign in with the email it was sent to" (masked), never the page
        intruder = Client()
        intruder.force_login(User.objects.create_user("intruder@x.co"))
        r = intruder.get(path)
        self.assertEqual(r.status_code, 403)
        self.assertContains(r, "gu***@x.co", status_code=403)
        self.assertNotContains(r, "upi://", status_code=403)
        self.assertNotContains(r, "guest@x.co", status_code=403)
        r = intruder.post(path)  # the button: sign out, sign in with the right email, back to the link
        self.assertIn("/account/login/?next=/book/pay/link/", r["Location"])
        self.assertNotIn("_auth_user_id", intruder.session)
        # the guest lands on their private payment page with the requested amount chosen
        r = self.client.get(path, follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Payment requested by our team: ₹45,000")
        self.assertContains(r, 'value="request" data-amount="₹45,000" data-value="45000" checked', html=False)
        self.assertContains(r, "am=45000.00", html=False)
        self.assertContains(r, 'value="full"', html=False)
        pay_url = r.redirect_chain[-1][0]
        self._upload(pay_url, plan="request")
        p = Payment.objects.get()
        self.assertEqual((p.amount, p.plan, p.link_id), (45000, "request", link.pk))
        self.assertEqual(link.state, "Awaiting verification")
        # a second link can't be sent while that payment waits for verification
        self.assertContains(self._send_link(boss, "1000"), "awaiting verification", status_code=400)
        # the used link sends the guest to their booking
        self.client.get(path)
        p.status = Payment.REJECTED
        p.save()
        self.b.payment_status = Booking.PAY_REJECTED
        self.b.save()
        self.assertEqual(self.client.get(path).status_code, 302)
        self.assertIn("/book/pay/", self.client.get(path)["Location"])  # rejected: the link works again
        with override_settings(PAYMENT_REQUEST_DAYS=0):
            PaymentLink.objects.update(expires_at=link.created_at)
            r = self.client.get(path, follow=True)
            self.assertContains(r, "This payment link has expired")
        self.assertEqual(self.client.get(reverse("bookings:pay_link", args=["forged"])).status_code, 404)

    # ---------------------------------------------------------------- bots never reach payment links (3 Dec 2026)
    def test_bots_and_crawlers_never_reach_payment_links(self):
        url = self._pay_url()
        link = PaymentLink.objects.create(booking=self.b, amount=5000, sent_to="guest@x.co", expires_at=self.b.created_at.replace(year=2099))
        from .payments import link_token

        paths = [url, url + "qr/?amount=5000", reverse("bookings:pay_link", args=[link_token(link)]),
                 reverse("bookings:pay_start", args=[self.b.ref]), reverse("bookings:review", args=["x"])]
        bots = ["Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
                "Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X Build/MMB29P) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36 (compatible; Google-InspectionTool/1.0;)",
                "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; GPTBot/1.2; +https://openai.com/gptbot)",
                "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; ClaudeBot/1.0; +claudebot@anthropic.com)",
                "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
                "Mozilla/5.0 (compatible; PerplexityBot/1.0)", "CCBot/2.0 (https://commoncrawl.org/faq/)",
                "WhatsApp/2.23.20.0", "facebookexternalhit/1.1", "Slackbot-LinkExpanding 1.0", "curl/8.4.0",
                "python-requests/2.31.0", "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/120.0 Safari/537.36"]
        for ua in bots:
            for path in paths:
                r = self.client.get(path, HTTP_USER_AGENT=ua)
                self.assertEqual((r.status_code, r.content), (404, b""), f"{ua} reached {path}")
                self.assertIn("noindex", r["X-Robots-Tag"])
        with override_settings(PRIVATE_LINKS_BLOCK_EMPTY_UA=True):
            self.assertEqual(self.client.get(url).status_code, 404)  # no browser User-Agent at all
        # a real phone browser gets the page, which is never indexed, cached or given a canonical with the token
        r = self.client.get(url, HTTP_USER_AGENT=BROWSER)
        self.assertEqual(r.status_code, 200)
        self.assertIn("noindex", r["X-Robots-Tag"])
        self.assertIn("no-store", r["Cache-Control"])
        token = url.rstrip("/").rsplit("/", 1)[1]
        page = r.content.decode()
        self.assertNotIn(f'canonical" href="http://testserver{url}', page)
        self.assertNotIn(f'og:url" content="http://testserver{url}', page)
        self.assertEqual(page.count(token), page.count(f"{token}/qr/"))  # only the page's own QR address, nowhere in the metadata
        self.assertIn('content="noindex, nofollow', page)
        # 404s and redirects on these paths say noindex too
        r = self.client.get(reverse("bookings:pay", args=["forged"]), HTTP_USER_AGENT=BROWSER)
        self.assertEqual(r.status_code, 404)
        self.assertIn("noindex", r["X-Robots-Tag"])
        r = Client().get(reverse("bookings:pay_link", args=[link_token(link)]), HTTP_USER_AGENT=BROWSER)
        self.assertEqual(r.status_code, 302)
        self.assertIn("noindex", r["X-Robots-Tag"])
        robots = self.client.get("/robots.txt").content.decode()
        self.assertIn("Disallow: /book/pay/", robots)
        self.assertIn("Disallow: /book/review/", robots)

    def test_booking_again_updates_the_unpaid_booking_instead_of_a_new_lead(self):
        from catalog.models import Package

        pkg = Package.objects.filter(needs_batch=True).first()
        guest = Client()
        guest.force_login(User.objects.create_user("again@x.co"))

        def book(n):
            guest.post(reverse("bookings:builder"), {"package": pkg.slug, "guests": str(n), "week": "1"})
            guest.post(reverse("bookings:extras"), {"notes": f"try {n}"})
            d = {"g-TOTAL_FORMS": str(n), "g-INITIAL_FORMS": "0", "g-MIN_NUM_FORMS": str(n), "g-MAX_NUM_FORMS": str(n)}
            for i in range(n):
                d.update({f"g-{i}-name": f"Guest {i + 1}", f"g-{i}-phone": "+91 98765 43210", f"g-{i}-email": f"g{i}@x.co",
                          f"g-{i}-gender": "male", f"g-{i}-sport": "skier", f"g-{i}-level": "beginner", f"g-{i}-age": "28",
                          f"g-{i}-weight_kg": "62", f"g-{i}-height_cm": "168", f"g-{i}-dietary": "veg"})
            return guest.post(reverse("bookings:guests"), d)

        mail.outbox.clear()
        book(1)
        book(2)  # the link ran out, so they booked again with one more pass
        mine = Booking.objects.filter(user__email="again@x.co")
        self.assertEqual(mine.count(), 1)
        b = mine.get()
        self.assertEqual((b.guests, b.notes, b.people.count()), (2, "try 2", 2))
        self.assertEqual(len([m for m in mail.outbox if "New booking" in m.subject]), 1)  # one lead for the team
        # once a screenshot is sent, a new booking is a new booking
        b.payment_status = Booking.PAY_SUBMITTED
        b.save()
        Payment.objects.create(booking=b, amount=1, proof="x.jpg")
        book(1)
        self.assertEqual(mine.count(), 2)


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
