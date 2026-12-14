import json

from accounts.models import User
from django.test import TestCase
from django.urls import reverse
from shop.models import ProductModel, ProductStatusType


class CartStockTests(TestCase):
    def setUp(self):
        user = User.objects.create_customer(
            email="seller@example.com", password="test-pass-123"
        )
        self.product = ProductModel.objects.create(
            user=user,
            title="Seat",
            slug="seat",
            description="d",
            stock=3,
            price=1000,
            status=ProductStatusType.publish.value,
        )

    def add(self, quantity):
        response = self.client.post(
            reverse("cart:session-add-product"),
            {"product_id": self.product.pk, "quantity": quantity},
        )
        return json.loads(response["HX-Trigger"])["showToast"]

    def update(self, quantity):
        return self.client.post(
            reverse("cart:session-update-product-quantity"),
            {"product_id": self.product.pk, "quantity": quantity},
        )

    def cart_quantity(self):
        items = self.client.session.get("cart", {"items": []})["items"]
        return sum(item["quantity"] for item in items)

    def set_stock(self, stock):
        ProductModel.objects.filter(pk=self.product.pk).update(stock=stock)

    def test_cannot_add_more_than_stock(self):
        self.assertEqual(self.add(2)["className"], "success")
        toast = self.add(2)
        self.assertEqual(toast["className"], "error")
        self.assertIn("فقط 3 عدد", toast["text"])
        self.assertEqual(self.cart_quantity(), 2)
        self.assertEqual(self.add(1)["className"], "success")
        self.assertEqual(self.cart_quantity(), 3)

    def test_cannot_add_sold_out_product(self):
        self.set_stock(0)
        self.assertEqual(self.add(1)["text"], "این محصول ناموجود است")
        self.assertEqual(self.cart_quantity(), 0)

    def test_update_is_kept_between_one_and_stock(self):
        self.add(1)
        for sent, kept in ((2, 2), (99, 3), (-5, 1), ("abc", 1)):
            self.assertEqual(self.update(sent).status_code, 200)
            self.assertEqual(self.cart_quantity(), kept)

    def test_cart_page_warns_when_stock_dropped(self):
        self.add(3)
        url = reverse("cart:cart-summary")
        self.assertNotContains(self.client.get(url), "عدد موجود است")
        self.set_stock(1)
        for agent in ("Mozilla/5.0 (Windows NT 10.0)", "Mozilla/5.0 (iPhone) Mobile"):
            response = self.client.get(url, HTTP_USER_AGENT=agent)
            self.assertContains(response, "فقط 1 عدد موجود است")
            self.assertContains(response, "<option selected disabled>3</option>")

    def test_sold_out_product_page_has_no_buy_button(self):
        url = self.product.get_absolute_url()
        self.assertContains(self.client.get(url), f"addToCart('{self.product.pk}'")
        self.set_stock(0)
        response = self.client.get(url)
        self.assertContains(response, "ناموجود</button>")
        self.assertNotContains(response, f"addToCart('{self.product.pk}'")
