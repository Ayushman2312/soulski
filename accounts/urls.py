from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.login_email, name="login"),
    path("verify/", views.verify, name="verify"),
    path("resend/", views.resend, name="resend"),
    path("logout/", views.logout_view, name="logout"),
    path("", views.dashboard, name="dashboard"),
    path("profile/", views.profile, name="profile"),
    path("bookings/<str:ref>/", views.booking_detail, name="booking"),
]
