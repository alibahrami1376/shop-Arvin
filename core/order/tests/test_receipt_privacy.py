import tempfile
from io import BytesIO
from pathlib import Path

from accounts.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from payment.models import PaymentMethodType, PaymentModel
from PIL import Image

from order.models import CardToCardReceipt, OrderModel


def png_bytes():
    buffer = BytesIO()
    Image.new("RGB", (2, 2), "red").save(buffer, "PNG")
    return buffer.getvalue()


class ReceiptPrivacyTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(media.cleanup)
        override = override_settings(MEDIA_ROOT=media.name)
        override.enable()
        self.addCleanup(override.disable)

        self.buyer = User.objects.create_customer(
            email="buyer@example.com", password="test-pass-123"
        )
        payment = PaymentModel.objects.create(
            authority_id="card-1",
            amount=1000,
            method=PaymentMethodType.card_to_card.value,
        )
        self.order = OrderModel.objects.create(
            user=self.buyer,
            address="-",
            state="Tehran",
            city="Tehran",
            zip_code="-",
            payment=payment,
        )
        self.client.force_login(self.buyer)
        response = self.client.post(
            reverse("order:card-payment-instructions", kwargs={"pk": self.order.pk}),
            {"image": SimpleUploadedFile("my-bank.PNG", png_bytes()), "note": ""},
        )
        self.assertEqual(response.status_code, 302)
        self.receipt = CardToCardReceipt.objects.get()
        self.url = self.receipt.image.url
        self.client.logout()

    def test_uploaded_name_is_random(self):
        self.assertRegex(
            self.receipt.image.name, r"^receipts/card-to-card/[0-9a-f]{32}\.png$"
        )

    def test_visitor_is_sent_to_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])

    def test_another_customer_gets_404(self):
        self.client.force_login(
            User.objects.create_customer(
                email="other@example.com", password="test-pass-123"
            )
        )
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_owner_and_admin_see_the_photo(self):
        admin = User.objects.create_superuser(
            email="admin@example.com", password="test-pass-123"
        )
        for user in (self.buyer, admin):
            self.client.force_login(user)
            response = self.client.get(self.url)
            self.assertEqual(b"".join(response.streaming_content), png_bytes())
            self.assertEqual(response["Content-Type"], "image/png")
            self.assertEqual(response["Cache-Control"], "private, no-store")

    def test_receipt_page_links_to_the_checked_address(self):
        self.client.force_login(self.buyer)
        page = self.client.get(
            reverse("order:card-receipt-confirmation", kwargs={"pk": self.order.pk})
        )
        self.assertContains(page, f'src="{self.url}"')

    def test_old_receipt_name_still_works(self):
        old_name = "receipts/card-to-card/رسید 1.png"
        path = Path(self.receipt.image.storage.path(old_name))
        path.write_bytes(png_bytes())
        CardToCardReceipt.objects.update(image=old_name)
        url = CardToCardReceipt.objects.get().image.url
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.buyer)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        response.close()

    def test_missing_and_unknown_files_are_404(self):
        self.client.force_login(self.buyer)
        self.assertEqual(
            self.client.get("/media/receipts/card-to-card/x.png").status_code, 404
        )
        self.receipt.image.storage.delete(self.receipt.image.name)
        self.assertEqual(self.client.get(self.url).status_code, 404)
