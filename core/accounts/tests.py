from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from accounts.models import OTPCode
from accounts.services import OTPService
from accounts.services.otp import get_client_ip

User = get_user_model()

PHONE = "09120000000"
OTHER_PHONE = "09120000001"


class FakeSMS:
    def __init__(self, ok=True):
        self.ok = ok
        self.sent = []

    def send_otp(self, phone_number, otp_code):
        self.sent.append((phone_number, otp_code))
        return self.ok, None if self.ok else "خطا"


def age_codes(**delta):
    """Move every stored code back in time."""
    for otp in OTPCode.objects.all():
        OTPCode.objects.filter(pk=otp.pk).update(
            created_at=otp.created_at - timedelta(**delta)
        )


class OTPSendLimitTests(TestCase):
    def setUp(self):
        self.sms = FakeSMS()
        self.service = OTPService(sms_client=self.sms)

    def assertSendBlocked(self, phone=PHONE):
        with self.assertRaises(ValidationError) as ctx:
            self.service.create_and_send(phone)
        self.assertEqual(ctx.exception.code, "otp_send_limited")

    def test_code_is_six_digits(self):
        otp, _ = self.service.create_and_send(PHONE)

        self.assertRegex(otp.code, r"^[1-9]\d{5}$")

    def test_second_send_waits_for_cooldown(self):
        self.service.create_and_send(PHONE)
        self.assertSendBlocked()
        self.assertEqual(len(self.sms.sent), 1)

        age_codes(seconds=OTPService.RESEND_COOLDOWN_SECONDS + 1)
        self.service.create_and_send(PHONE)
        self.assertEqual(len(self.sms.sent), 2)

    def test_hourly_cap(self):
        for _ in range(OTPService.MAX_SENDS_PER_HOUR):
            self.service.create_and_send(PHONE)
            age_codes(minutes=2)
        self.assertSendBlocked()

        age_codes(hours=1)
        otp, _ = self.service.create_and_send(PHONE)
        self.assertIsNotNone(otp)

    def test_limit_is_per_phone(self):
        self.service.create_and_send(PHONE)

        otp, _ = self.service.create_and_send(OTHER_PHONE)
        self.assertIsNotNone(otp)

    def test_failed_sms_does_not_block_retry(self):
        self.sms.ok = False
        otp, error = self.service.create_and_send(PHONE)
        self.assertIsNone(otp)
        self.assertTrue(error)

        self.sms.ok = True
        otp, _ = self.service.create_and_send(PHONE)
        self.assertIsNotNone(otp)


class OTPAttemptLimitTests(TestCase):
    def setUp(self):
        self.service = OTPService(sms_client=FakeSMS())
        self.otp = OTPCode.objects.create(mobile=PHONE, code="123456")

    def guess(self, code):
        with self.assertRaises(ValidationError) as ctx:
            self.service.get_valid(PHONE, code)
        return ctx.exception.code

    def test_code_locks_after_too_many_wrong_guesses(self):
        for _ in range(OTPCode.MAX_FAILED_ATTEMPTS - 1):
            self.assertEqual(self.guess("000000"), "wrong_otp")
        self.assertEqual(self.guess("000000"), "otp_locked")

        # Even the right code is refused once locked.
        self.assertEqual(self.guess("123456"), "otp_locked")

    def test_correct_code_does_not_use_up_attempts(self):
        for _ in range(OTPCode.MAX_FAILED_ATTEMPTS + 2):
            self.assertEqual(self.service.get_valid(PHONE, "۱۲۳۴۵۶"), self.otp)

        self.otp.refresh_from_db()
        self.assertEqual(self.otp.failed_attempts, 0)

    def test_new_code_works_after_lock(self):
        for _ in range(OTPCode.MAX_FAILED_ATTEMPTS):
            self.guess("000000")
        new = OTPCode.objects.create(mobile=PHONE, code="654321")

        self.assertEqual(self.service.get_valid(PHONE, "654321"), new)


class PasswordResetOTPViewTests(TestCase):
    old_password = "Old-pass-9381"
    new_password = "New-pass-7264"

    def setUp(self):
        self.user = User.objects.create_customer(
            password=self.old_password, phone_number=PHONE, is_verified=True
        )
        self.url = reverse("accounts:password-reset")
        patcher = patch(
            "accounts.services.sms.MedianaSMS.send_otp", return_value=(True, None)
        )
        self.send_otp = patcher.start()
        self.addCleanup(patcher.stop)

    def request_code(self):
        return self.client.post(
            reverse("accounts:password-reset-send-otp"),
            {"phone_number": PHONE},
            headers={"HX-Request": "true"},
        )

    def submit(self, code):
        return self.client.post(
            self.url,
            {
                "phone_number": PHONE,
                "otp_code": code,
                "password1": self.new_password,
                "password2": self.new_password,
            },
        )

    def test_correct_code_changes_password(self):
        self.assertEqual(self.request_code().status_code, 200)

        response = self.submit(OTPCode.objects.get().code)

        self.assertRedirects(response, reverse("accounts:login"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.new_password))

    def test_guessing_locks_the_code_and_allows_resend(self):
        self.request_code()
        code = OTPCode.objects.get().code
        for _ in range(OTPCode.MAX_FAILED_ATTEMPTS):
            response = self.submit("000000")

        self.assertContains(response, "کد جدید دریافت کنید")
        self.assertNotIn("reset_otp_expires_at", self.client.session)

        self.submit(code)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.old_password))

        age_codes(seconds=OTPService.RESEND_COOLDOWN_SECONDS + 1)
        self.assertEqual(self.request_code().status_code, 200)

    def test_repeated_sends_are_refused(self):
        self.request_code()
        response = self.request_code()

        self.assertEqual(response.status_code, 429)
        self.assertIn("otpSendFailed", response["HX-Trigger"])
        self.assertEqual(self.send_otp.call_count, 1)


class RegisterOTPViewTests(TestCase):
    def test_repeated_sends_are_refused(self):
        with patch(
            "accounts.services.sms.MedianaSMS.send_otp", return_value=(True, None)
        ) as send_otp:
            responses = [
                self.client.post(
                    reverse("accounts:register-send-otp"),
                    {"phone_number": PHONE},
                    headers={"HX-Request": "true"},
                )
                for _ in range(2)
            ]

        self.assertEqual([r.status_code for r in responses], [200, 429])
        self.assertEqual(send_otp.call_count, 1)


class OTPIpLimitTests(TestCase):
    def setUp(self):
        self.service = OTPService(sms_client=FakeSMS())

    def send(self, number, ip="5.6.7.8"):
        return self.service.create_and_send(f"0912{number:07d}", ip=ip)

    @override_settings(OTP_MAX_SENDS_PER_IP_PER_HOUR=3)
    def test_one_visitor_cannot_text_many_numbers(self):
        for number in range(3):
            self.send(number)

        with self.assertRaises(ValidationError) as ctx:
            self.send(99)
        self.assertEqual(ctx.exception.code, "otp_send_limited")
        self.assertEqual(OTPCode.objects.count(), 3)

    @override_settings(OTP_MAX_SENDS_PER_IP_PER_HOUR=3)
    def test_other_visitors_and_next_hour_are_not_blocked(self):
        for number in range(3):
            self.send(number)

        self.send(50, ip="9.9.9.9")
        age_codes(hours=1, minutes=1)
        self.send(51)

    @override_settings(OTP_MAX_SENDS_PER_IP_PER_HOUR=0)
    def test_zero_turns_the_check_off(self):
        for number in range(5):
            self.send(number)

    def test_unknown_ip_is_not_limited(self):
        with override_settings(OTP_MAX_SENDS_PER_IP_PER_HOUR=1):
            self.send(1, ip=None)
            self.send(2, ip=None)


class ClientIpTests(TestCase):
    def ip(self, remote, forwarded=None):
        meta = {"REMOTE_ADDR": remote}
        if forwarded is not None:
            meta["HTTP_X_FORWARDED_FOR"] = forwarded
        return get_client_ip(RequestFactory().get("/", **meta))

    def test_direct_visitor(self):
        self.assertEqual(self.ip("5.6.7.8"), "5.6.7.8")

    def test_visitor_behind_private_proxies(self):
        self.assertEqual(self.ip("10.0.0.2", "5.6.7.8, 10.0.0.9"), "5.6.7.8")

    def test_fake_forwarded_entries_are_ignored(self):
        self.assertEqual(self.ip("10.0.0.2", "1.1.1.1, 5.6.7.8"), "5.6.7.8")

    def test_only_private_addresses_gives_none(self):
        self.assertIsNone(self.ip("10.0.0.2", "garbage, 192.168.1.4"))

    # Behind ArvanCloud the request reaches us from one of its edge servers.
    ARVAN_EDGE = "185.143.233.10"

    def test_visitor_behind_arvan(self):
        self.assertEqual(
            self.ip("10.0.0.2", f"5.6.7.8, {self.ARVAN_EDGE}, 10.0.0.9"), "5.6.7.8"
        )

    def test_fake_entries_before_arvan_are_ignored(self):
        self.assertEqual(
            self.ip("10.0.0.2", f"1.1.1.1, 5.6.7.8, {self.ARVAN_EDGE}"), "5.6.7.8"
        )

    def test_only_arvan_address_gives_none(self):
        self.assertIsNone(self.ip("10.0.0.2", self.ARVAN_EDGE))

    def test_trusted_list_can_be_turned_off(self):
        with override_settings(TRUSTED_PROXY_NETWORKS=[]):
            self.assertEqual(
                self.ip("10.0.0.2", f"5.6.7.8, {self.ARVAN_EDGE}"), self.ARVAN_EDGE
            )

    def test_every_arvan_range_is_skipped(self):
        import ipaddress

        from django.conf import settings

        for net in settings.TRUSTED_PROXY_NETWORKS:
            edge = str(next(ipaddress.ip_network(net).hosts()))
            with self.subTest(edge=edge):
                self.assertEqual(self.ip("10.0.0.2", f"5.6.7.8, {edge}"), "5.6.7.8")

    def test_send_view_stores_the_visitor_ip(self):
        with patch("accounts.views.OTPService") as service:
            service.return_value.create_and_send.return_value = (None, "x")
            self.client.post(
                reverse("accounts:register-send-otp"),
                {"phone_number": PHONE},
                REMOTE_ADDR="10.0.0.2",
                HTTP_X_FORWARDED_FOR="5.6.7.8",
            )

        service.return_value.create_and_send.assert_called_once_with(
            PHONE, ip="5.6.7.8"
        )
