"""One-time codes that confirm a mobile number or an e-mail address.

Delivery is honest. With an SMS provider (Twilio) or an SMTP server configured, the code is really sent and never shown on
screen. Without one, and only while the site is in demo mode, the code is returned to the page and labelled "demo code";
nothing is claimed to have been sent. With neither (a real deployment that lacks a provider) no code is issued at all.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from agents import channels

from .models import OtpChallenge

log = logging.getLogger(__name__)
TTL_MINUTES, MAX_ATTEMPTS, MAX_SENDS_PER_HOUR = 10, 5, 5

EMAIL_SUBJECT = "VITaminX - Email Verification Code"
EMAIL_TEXT = """Hello,

Thank you for registering with VITaminX.

Your email verification code is: {code}

This code is valid for {ttl} minutes.
For security reasons, do not share this code with anyone.
If you did not request this verification, please ignore this email.

Regards,
VITaminX Team
"""
EMAIL_HTML = """<div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;border:1px solid #ddd;border-radius:8px;overflow:hidden">
<div style="background:#4b2a7b;color:#fff;padding:16px 24px;font-size:20px;font-weight:bold">VITaminX</div>
<div style="padding:24px;color:#222">
<p>Hello,</p><p>Thank you for registering with VITaminX.</p><p>Your email verification code is:</p>
<p style="font-size:32px;font-weight:bold;letter-spacing:8px;text-align:center">{code}</p>
<p>This code is valid for {ttl} minutes.</p>
<p>For security reasons, do not share this code with anyone.</p>
<p>If you did not request this verification, please ignore this email.</p>
<p>Regards,<br>VITaminX Team</p></div></div>"""


class OtpError(Exception):
    """``code`` is a catalogue key suffix (err.otp_<code>) so the page can show it in the reader's language."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _hash(salt: str, code: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f"{salt}:{code}".encode(), hashlib.sha256).hexdigest()


def sms_configured() -> bool:
    return channels.sms_configured()


def delivery_mode(channel: str) -> str:
    """live | demo | none. ``demo`` only while NIVARAN_DEMO_MODE is on and no real provider exists for that channel."""
    live = channels.sms_configured() if channel == OtpChallenge.SMS else channels.email_configured()
    own = settings.NIVARAN.get("SMS_OTP_MODE" if channel == OtpChallenge.SMS else "EMAIL_OTP_MODE", "")
    if own == "live":
        return "live" if live else "none"
    if own == "demo":
        return "demo"
    mode = settings.NIVARAN.get("OTP_MODE", "auto")
    if mode == "demo" or (mode == "auto" and not live and settings.NIVARAN.get("DEMO_MODE")):
        return "demo"
    return "live" if live else "none"


def issue(user, channel: str) -> tuple[OtpChallenge, str | None]:
    """Send a new code. Returns (challenge, code_to_show): the code is not None only in demo delivery."""
    profile = user.profile
    dest = profile.phone if channel == OtpChallenge.SMS else user.email
    if not dest:
        raise OtpError("no_destination")
    mode = delivery_mode(channel)
    log.warning("otp requested: channel=%s mode=%s", channel, mode)  # never log the code or the destination
    if mode == "none":
        raise OtpError("not_configured")
    now = timezone.now()
    with transaction.atomic():
        recent = OtpChallenge.objects.filter(user=user, channel=channel, created_at__gte=now - timedelta(hours=1)).count()
        if recent >= MAX_SENDS_PER_HOUR:
            raise OtpError("too_many")
        OtpChallenge.objects.filter(user=user, channel=channel, consumed_at__isnull=True).update(consumed_at=now)  # an older code stops working
        code = f"{secrets.randbelow(1_000_000):06d}"
        salt = secrets.token_hex(8)
        delivery = "demo"
        if mode == "live":
            text = f"Nivaran: your code is {code}. It works for {TTL_MINUTES} minutes. Do not share it."
            if channel == OtpChallenge.SMS:
                status, delivery = channels.send_sms(dest, text)
            else:
                status, delivery = channels.send_email(dest, EMAIL_SUBJECT, EMAIL_TEXT.format(code=code, ttl=TTL_MINUTES),
                                                       html=EMAIL_HTML.format(code=code, ttl=TTL_MINUTES))
            if status != "SENT":
                raise OtpError("delivery_failed")
        ch = OtpChallenge.objects.create(user=user, channel=channel, salt=salt, code_hash=_hash(salt, code), created_at=now,
                                         expires_at=now + timedelta(minutes=TTL_MINUTES), delivery=delivery)
    return ch, (code if delivery == "demo" else None)


def check(user, channel: str, code: str) -> None:
    """Raises OtpError unless ``code`` is the live code. On success the matching contact is marked verified.

    A wrong guess must be counted even though it ends in an error: the error is raised after the transaction has committed,
    otherwise the rollback would also undo the counter and the five-attempt limit would never trigger.
    """
    code = (code or "").strip()
    now = timezone.now()
    failure = ""
    with transaction.atomic():
        ch = (OtpChallenge.objects.select_for_update().filter(user=user, channel=channel, consumed_at__isnull=True)
              .order_by("-created_at").first())
        if ch is None:
            failure = "none_pending"
        elif now > ch.expires_at:
            failure = "expired"
        elif ch.attempts >= MAX_ATTEMPTS:
            failure = "locked"
        else:
            ch.attempts += 1
            if not (code.isdigit() and len(code) == 6 and hmac.compare_digest(_hash(ch.salt, code), ch.code_hash)):
                ch.save(update_fields=["attempts"])
                failure = "wrong"
            else:
                ch.consumed_at = now
                ch.save(update_fields=["attempts", "consumed_at"])
                profile = user.profile
                if channel == OtpChallenge.SMS:
                    profile.phone_verified_at = now
                    profile.save(update_fields=["phone_verified_at"])
                else:
                    profile.email_verified_at = now
                    profile.save(update_fields=["email_verified_at"])
    if failure:
        raise OtpError(failure)
