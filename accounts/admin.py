from django.contrib import admin

from .models import EmailOTP, User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("email", "full_name", "phone", "ski_level", "date_joined", "is_staff")
    search_fields = ("email", "full_name", "phone")
    list_filter = ("ski_level", "is_staff", "marketing_ok")
    readonly_fields = ("date_joined", "last_login")
    exclude = ("password", "groups", "user_permissions")


@admin.register(EmailOTP)
class EmailOTPAdmin(admin.ModelAdmin):
    list_display = ("email", "created_at", "expires_at", "attempts", "used_at", "ip")
    readonly_fields = ("email", "code_hash", "created_at", "expires_at", "attempts", "used_at", "ip")
    search_fields = ("email",)
