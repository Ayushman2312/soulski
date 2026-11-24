from django.db import models


class ContactMessage(models.Model):
    TOPICS = [("general", "General question"), ("booking", "Booking"), ("group", "Group or corporate trip"), ("partner", "Partnership"), ("press", "Press")]
    name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=30, blank=True)
    topic = models.CharField(max_length=20, choices=TOPICS, default="general")
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    handled = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} · {self.get_topic_display()}"
