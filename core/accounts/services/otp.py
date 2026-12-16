import ipaddress
from datetime import timedelta
from functools import lru_cache

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db.models import F
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from accounts.models import OTPCode
from accounts.services.sms import MedianaSMS


@lru_cache(maxsize=8)
def _trusted_networks(entries: tuple) -> tuple:
    networks = []
    for entry in entries:
        try:
            networks.append(ipaddress.ip_network(entry.strip(), strict=False))
        except ValueError:
            continue
    return tuple(networks)


def get_client_ip(request) -> str | None:
    """
    The visitor's public IP, or None when it can't be told.

    Proxies append the address they received from to X-Forwarded-For, so
    reading from the right and skipping private (proxy) addresses and CDN
    edges (settings.TRUSTED_PROXY_NETWORKS) finds the real visitor; anything
    a visitor writes into the header sits further left.
    """
    trusted = _trusted_networks(
        tuple(getattr(settings, "TRUSTED_PROXY_NETWORKS", ()) or ())
    )
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    candidates = [part.strip() for part in forwarded.split(",")][::-1]
    candidates.insert(0, request.META.get("REMOTE_ADDR", ""))
    for candidate in candidates:
        try:
            address = ipaddress.ip_address(candidate)
        except ValueError:
            continue
        if not address.is_global:
            continue
        if any(address in network for network in trusted):
            continue
        return str(address)
    return None


class OTPService:
    """ساخت، ارسال و تأیید کد OTP ثبت‌نام موبایل."""

    RESEND_COOLDOWN_SECONDS = 60
    MAX_SENDS_PER_HOUR = 5

    def __init__(self, sms_client: MedianaSMS | None = None):
        self.sms = sms_client or MedianaSMS()

    def create_and_send(
        self,
        phone_number: str,
        user=None,
        ip: str | None = None,
    ) -> tuple[OTPCode | None, str | None]:
        """
        OTP می‌سازد و با مدیانا می‌فرستد.
        برمی‌گرداند: (otp, پیام خطا)
        اگر سقف ارسال این شماره پر باشد ValidationError می‌دهد.
        """
        self._check_ip_limit(ip)
        self._check_send_limit(phone_number)
        otp = OTPCode(mobile=phone_number, user=user, requested_ip=ip)
        otp.save()
        ok, err = self.sms.send_otp(phone_number=phone_number, otp_code=otp.code)
        if not ok:
            otp.delete()
            return None, err or "ارسال پیامک با خطا مواجه شد."
        return otp, None

    def _check_ip_limit(self, ip: str | None) -> None:
        """Stops one visitor from texting many different numbers."""
        limit = settings.OTP_MAX_SENDS_PER_IP_PER_HOUR
        if not ip or not limit:
            return
        recent = OTPCode.objects.filter(
            requested_ip=ip, created_at__gt=timezone.now() - timedelta(hours=1)
        ).count()
        if recent >= limit:
            raise ValidationError(
                "تعداد درخواست کد از این اینترنت زیاد است. یک ساعت دیگر تلاش کنید.",
                code="otp_send_limited",
            )

    def _check_send_limit(self, phone_number: str) -> None:
        now = timezone.now()
        sent_times = list(
            OTPCode.objects.filter(
                mobile=phone_number, created_at__gt=now - timedelta(hours=1)
            )
            .order_by("-created_at")
            .values_list("created_at", flat=True)
        )
        if len(sent_times) >= self.MAX_SENDS_PER_HOUR:
            raise ValidationError(
                "تعداد درخواست کد برای این شماره زیاد است. یک ساعت دیگر تلاش کنید.",
                code="otp_send_limited",
            )
        if sent_times:
            elapsed = (now - sent_times[0]).total_seconds()
            wait = self.RESEND_COOLDOWN_SECONDS - int(elapsed)
            if wait > 0:
                raise ValidationError(
                    f"برای دریافت کد جدید {wait} ثانیه دیگر صبر کنید.",
                    code="otp_send_limited",
                )

    def get_valid(self, phone_number: str, code: str) -> OTPCode:
        persian = "۰۱۲۳۴۵۶۷۸۹"
        latin = "0123456789"
        normalized_code = str(code).strip().translate(str.maketrans(persian, latin))
        normalized_code = "".join(ch for ch in normalized_code if ch.isdigit())

        otp = (
            OTPCode.objects.filter(mobile=phone_number, is_used=False)
            .order_by("-created_at", "-pk")
            .first()
        )
        if not otp or not otp.is_valid():
            raise ValidationError(
                "کد نامعتبر یا منقضی شده است. دوباره درخواست دهید.",
                code="invalid_otp",
            )

        locked_error = ValidationError(
            "تعداد تلاش‌های اشتباه زیاد است. کد جدید دریافت کنید.",
            code="otp_locked",
        )
        # Count the attempt before comparing, so parallel guesses can't exceed the cap.
        this_otp = OTPCode.objects.filter(pk=otp.pk)
        if not this_otp.filter(failed_attempts__lt=OTPCode.MAX_FAILED_ATTEMPTS).update(
            failed_attempts=F("failed_attempts") + 1
        ):
            raise locked_error
        if not constant_time_compare(otp.code, normalized_code):
            otp.refresh_from_db(fields=["failed_attempts"])
            if otp.failed_attempts >= OTPCode.MAX_FAILED_ATTEMPTS:
                raise locked_error
            raise ValidationError("کد وارد شده اشتباه است.", code="wrong_otp")
        this_otp.update(failed_attempts=F("failed_attempts") - 1)
        return otp

    def consume(self, otp: OTPCode, user=None) -> None:
        otp.is_used = True
        update_fields = ["is_used"]
        if user is not None and otp.user_id != user.pk:
            otp.user = user
            update_fields.append("user")
        otp.save(update_fields=update_fields)
