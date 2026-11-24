from django.contrib import admin

from .models import ChatLog


@admin.register(ChatLog)
class ChatLogAdmin(admin.ModelAdmin):
    list_display = ("message", "intent", "matched", "created_at")
    list_filter = ("intent",)
    search_fields = ("message",)
    readonly_fields = ("session_key", "message", "intent", "matched", "created_at")
