import re

from core.templatetags.soulski import inr
from django import forms

from .models import PASS_IMAGE_H, PASS_IMAGE_W, BookingGuest, EventPass, Payment


class GuestChecks:
    """The checks every guest form shares."""

    def clean_phone(self):
        v = self.cleaned_data["phone"].strip()
        if not 7 <= len(re.sub(r"\D", "", v)) <= 15 or re.search(r"[^\d+\-\s()]", v):
            raise forms.ValidationError("Enter a valid mobile number.")
        return v

    def _range(self, field, lo, hi, label):
        v = self.cleaned_data[field]
        if v is None or not lo <= v <= hi:
            raise forms.ValidationError(f"Enter {label} between {lo} and {hi}.")
        return v

    def clean_age(self):
        return self._range("age", 5, 90, "an age")


class GuestForm(GuestChecks, forms.ModelForm):
    """One guest's details on step 3 of Book Now; one form per Festival Pass."""

    class Meta:
        model = BookingGuest
        fields = ["name", "phone", "email", "gender", "sport", "level", "age", "weight_kg", "height_cm", "dietary", "allergies"]
        widgets = {
            "name": forms.TextInput(attrs={"autocomplete": "name", "placeholder": "Full name"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel", "placeholder": "+91 98765 43210"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email", "placeholder": "you@example.com"}),
            "gender": forms.RadioSelect, "sport": forms.RadioSelect, "level": forms.RadioSelect, "dietary": forms.RadioSelect,
            "age": forms.NumberInput(attrs={"min": 5, "max": 90, "inputmode": "numeric", "placeholder": "28"}),
            "weight_kg": forms.NumberInput(attrs={"min": 15, "max": 200, "inputmode": "numeric", "placeholder": "65"}),
            "height_cm": forms.NumberInput(attrs={"min": 90, "max": 230, "inputmode": "numeric", "placeholder": "170"}),
            "allergies": forms.TextInput(attrs={"placeholder": "e.g. peanuts, lactose (leave empty if none)"}),
        }

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        for f in ("gender", "sport", "level", "dietary"):
            self.fields[f].choices = [c for c in self.fields[f].choices if c[0]]  # no "---------" option
        for name, field in self.fields.items():  # the model allows gaps (offline imports); the website doesn't
            field.required = name != "allergies"

    def clean_weight_kg(self):
        return self._range("weight_kg", 15, 200, "a weight in kg")

    def clean_height_cm(self):
        return self._range("height_cm", 90, 230, "a height in cm")


class PassGuestForm(GuestChecks, forms.ModelForm):
    """One guest on a /pass order: name, number and age (client, 28 Dec 2026)."""

    class Meta:
        model = BookingGuest
        fields = ["name", "phone", "age"]
        widgets = {k: GuestForm.Meta.widgets[k] for k in fields}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        for field in self.fields.values():
            field.required = True


class PassTermsForm(forms.Form):
    """One "I agree to the terms" box for each pass type in the order."""

    def __init__(self, *a, passes=(), **kw):
        super().__init__(*a, **kw)
        for p in passes:
            self.fields[f"terms_{p.pk}"] = forms.BooleanField(
                label=p.name, error_messages={"required": f"Please agree to the terms of the {p.name} to continue."})


class EventPassAdminForm(forms.ModelForm):
    """Checks the image's shape, so a pass never shows cropped or stretched on the page."""

    class Meta:
        model = EventPass
        fields = "__all__"

    def clean_image(self):
        from .payments import BadImage, redraw

        def size(w, h):
            if w < PASS_IMAGE_W or h < PASS_IMAGE_H or abs(w / h - PASS_IMAGE_W / PASS_IMAGE_H) > 0.01:
                raise BadImage(f"This image is {w} × {h} px. Please upload one of {PASS_IMAGE_W} × {PASS_IMAGE_H} px (portrait, 4:5).")

        upload = self.cleaned_data["image"]
        if "image" not in self.changed_data:
            return upload
        try:
            return redraw(upload, "image", size, quality=90)
        except BadImage as e:
            raise forms.ValidationError(str(e))


def guest_formset(n, *args, form=GuestForm, **kwargs):
    """Exactly n guest forms, all required."""
    cls = forms.formset_factory(form, extra=0, min_num=n, max_num=n, validate_min=True, validate_max=True)
    return cls(*args, prefix="g", **kwargs)


class PaymentForm(forms.Form):
    """The screenshot upload on the payment page. The amount comes from the booking (deposit, full balance or the
    amount in an emailed payment link); a custom amount is checked against the booking (see payments.resolve_amount)."""
    plan = forms.ChoiceField(widget=forms.RadioSelect)
    custom_amount = forms.IntegerField(label="Amount (₹)", required=False, min_value=1,
                                       widget=forms.NumberInput(attrs={"inputmode": "numeric", "step": "1", "placeholder": "e.g. 50000"}))
    method = forms.ChoiceField(choices=[("upi", "UPI"), ("bank", "Bank transfer")], initial="upi", widget=forms.HiddenInput)
    proof = forms.FileField(label="Payment screenshot", widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}))
    reference = forms.CharField(label="UPI transaction ID / UTR", max_length=64, required=False,
                                widget=forms.TextInput(attrs={"placeholder": "e.g. 433512345678 (optional)", "autocomplete": "off",
                                                              "inputmode": "text", "spellcheck": "false"}))
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))  # bots fill this

    def __init__(self, *a, options=(), booking=None, requested=0, **kw):
        super().__init__(*a, **kw)
        self.booking, self.requested = booking, requested
        choices = [(p, label) for p, label, _ in options]
        if booking is not None and booking.balance > 0 and not booking.is_pass_order:  # event passes are paid in full
            choices.append((Payment.CUSTOM, "Custom amount"))
        self.fields["plan"].choices = choices
        if choices:
            self.fields["plan"].initial = choices[0][0]

    def clean(self):
        from .payments import resolve_amount

        data = super().clean()
        plan = data.get("plan")
        if plan and self.booking is not None:
            custom = data.get("custom_amount")
            if plan == Payment.CUSTOM and custom is None and "custom_amount" not in self.errors:
                self.add_error("custom_amount", "Enter the amount you are paying.")
                return data
            amount = resolve_amount(self.booking, plan, custom, self.requested)
            if amount is None:
                b = self.booking
                self.add_error("custom_amount" if plan == Payment.CUSTOM else None,
                               f"Enter an amount between {inr(b.custom_min)} and {inr(b.balance)}." if plan == Payment.CUSTOM
                               else "That amount can't be paid here any more. Please refresh the page.")
            else:
                data["amount"] = amount
        return data

    def clean_reference(self):
        v = self.cleaned_data["reference"].strip()
        if v and not re.fullmatch(r"[A-Za-z0-9\-_/ ]{4,64}", v):
            raise forms.ValidationError("Use only letters and numbers from your payment app.")
        return v

    def clean_proof(self):
        from .payments import BadImage, clean_screenshot

        try:
            return clean_screenshot(self.cleaned_data["proof"])
        except BadImage as e:
            raise forms.ValidationError(str(e))


class RejectForm(forms.Form):
    reason = forms.ChoiceField(choices=Payment.REASONS, initial="not_received", widget=forms.RadioSelect)
    note = forms.CharField(label="Note to the guest (optional)", max_length=400, required=False,
                           widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Anything the guest should know"}))
