from django import forms

from .models import User


class EmailForm(forms.Form):
    email = forms.EmailField(widget=forms.EmailInput(attrs={"autocomplete": "email", "placeholder": "you@example.com", "autofocus": True}))


class CodeForm(forms.Form):
    code = forms.CharField(min_length=6, max_length=6, widget=forms.TextInput(attrs={
        "inputmode": "numeric", "autocomplete": "one-time-code", "pattern": "[0-9]{6}", "placeholder": "••••••", "autofocus": True}))

    def clean_code(self):
        code = self.cleaned_data["code"].strip()
        if not code.isdigit():
            raise forms.ValidationError("The code is 6 digits.")
        return code


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["full_name", "phone", "city", "ski_level", "dietary", "marketing_ok"]
        widgets = {
            "full_name": forms.TextInput(attrs={"autocomplete": "name"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel", "placeholder": "+91"}),
            "city": forms.TextInput(attrs={"autocomplete": "address-level2"}),
            "dietary": forms.TextInput(attrs={"placeholder": "e.g. vegetarian, no nuts"}),
        }
