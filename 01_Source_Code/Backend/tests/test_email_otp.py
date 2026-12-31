"""Signup to e-mail code to verification, with real e-mail mode and demo SMS."""
import re
from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

from accounts.models import OtpChallenge, Profile

pytestmark = pytest.mark.django_db
FORM = {"name": "Asha Rao", "email": "asha@example.com", "phone": "9876543210", "password": "Str0ng-pass-9921",
        "password2": "Str0ng-pass-9921", "consent": "on", "language": "en"}


@pytest.fixture(autouse=True)
def modes(settings):
    settings.NIVARAN = {**settings.NIVARAN, "EMAIL_OTP_MODE": "live", "SMS_OTP_MODE": "demo", "OTP_MODE": "demo", "DEMO_MODE": True}
    settings.EMAIL_HOST = "smtp.example.com"


def signup(client):
    assert client.post("/accounts/signup/", FORM).status_code == 302
    return client.get("/accounts/verify/")


def emailed_code():
    return re.search(r"code is: (\d{6})", mail.outbox[-1].body).group(1)


def test_signup_emails_the_code_and_never_shows_it(client):
    page = signup(client)
    code = emailed_code()
    assert mail.outbox[0].to == ["asha@example.com"]
    assert code not in mail.outbox[0].subject and code in mail.outbox[0].alternatives[0][0]
    assert code not in page.content.decode() and "otp_demo_email" not in client.session
    assert client.session["otp_demo_sms"] in page.content.decode()  # SMS stays in demo


def test_emailed_code_verifies_and_wrong_or_expired_do_not(client):
    signup(client)
    code = emailed_code()
    wrong = "000000" if code != "000000" else "111111"
    client.post("/accounts/verify/", {"channel": "email", "code": wrong})
    assert not Profile.objects.get().email_verified_at
    OtpChallenge.objects.filter(channel="email").update(expires_at=timezone.now() - timedelta(seconds=1))
    client.post("/accounts/verify/", {"channel": "email", "code": code})
    assert not Profile.objects.get().email_verified_at
    client.post("/accounts/verify/", {"channel": "email", "action": "send"})
    client.post("/accounts/verify/", {"channel": "email", "code": emailed_code()})
    assert Profile.objects.get().email_verified_at


@pytest.mark.parametrize("sent", [OSError("down"), 0])
def test_delivery_failure_is_reported_at_signup_without_a_code(client, monkeypatch, sent):
    def fake(*a, **k):
        if isinstance(sent, Exception):
            raise sent
        return sent

    monkeypatch.setattr("agents.channels.send_mail", fake)
    page = signup(client)
    assert page.context["problems"]["email"]
    assert "otp_demo_email" not in client.session and not OtpChallenge.objects.filter(channel="email").exists()


def test_live_without_smtp_does_not_fall_back_to_demo(client, settings):
    settings.EMAIL_HOST, settings.EMAIL_BACKEND = "", "django.core.mail.backends.smtp.EmailBackend"
    page = signup(client)
    assert page.context["problems"]["email"] and page.context["demo"]["email"] is None


def test_hourly_send_limit(client):
    signup(client)
    for _ in range(6):
        client.post("/accounts/verify/", {"channel": "email", "action": "send"})
    assert len(mail.outbox) == 5
