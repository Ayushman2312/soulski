import re

from django import forms

from .models import BookingGuest


class GuestForm(forms.ModelForm):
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

    def clean_weight_kg(self):
        return self._range("weight_kg", 15, 200, "a weight in kg")

    def clean_height_cm(self):
        return self._range("height_cm", 90, 230, "a height in cm")


def guest_formset(n, *args, **kwargs):
    """Exactly n guest forms, all required."""
    cls = forms.formset_factory(GuestForm, extra=0, min_num=n, max_num=n, validate_min=True, validate_max=True)
    return cls(*args, prefix="g", **kwargs)
