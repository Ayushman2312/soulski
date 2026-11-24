from django.db import models


class ChatLog(models.Model):
    """Every question asked to Barfi. Filter by intent = fallback to see what the bot couldn't answer."""

    session_key = models.CharField(max_length=40, blank=True)
    message = models.CharField(max_length=500)
    intent = models.CharField(max_length=40)
    matched = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "chat question"

    def __str__(self):
        return self.message[:60]
