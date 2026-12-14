from accounts.models import User, UserType
from cart.models import CartItemModel, CartModel
from django.test import TestCase
from django.urls import reverse
from payment.models import (
    PaymentMethodSettings,
    PaymentMethodType,
    PaymentModel,
    PaymentStatusType,
)
from payment.services import mark_payment_success
from shop.models import ProductModel, ProductStatusType

from order.models import City, OrderItemModel, OrderModel, OrderStatusType, Province
from order.services.stock import change_order_status, has_stock_shortage

SUCCESS = OrderStatusType.success.value
FAILED = OrderStatusType.failed.value
PENDING = OrderStatusType.pending.value


class StockTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_customer(
            email="buyer@example.com", password="test-pass-123"
        )
        self.product = ProductModel.objects.create(
            user=self.user,
            title="Seat",
            slug="seat",
            description="d",
            stock=5,
            price=1000,
            status=ProductStatusType.publish.value,
        )

    def make_order(self, quantity=2):
        payment = PaymentModel.objects.create(
            authority_id=f"card-{PaymentModel.objects.count()}",
            amount=1000 * quantity,
            method=PaymentMethodType.card_to_card.value,
        )
        order = OrderModel.objects.create(
            user=self.user,
            address="-",
            state="Tehran",
            city="Tehran",
            zip_code="-",
            payment=payment,
        )
        OrderItemModel.objects.create(
            order=order, product=self.product, quantity=quantity, price=1000
        )
        return order

    def assertStock(self, expected):
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, expected)


class OrderStatusStockTests(StockTestCase):
    def test_payment_success_takes_stock_once(self):
        order = self.make_order()
        self.assertTrue(mark_payment_success(order.payment))
        self.assertStock(3)
        self.assertFalse(mark_payment_success(order.payment))
        self.assertStock(3)

    def test_same_status_does_not_take_stock_again(self):
        order = self.make_order()
        stale = OrderModel.objects.get(pk=order.pk)
        change_order_status(order, SUCCESS)
        change_order_status(stale, SUCCESS)
        self.assertStock(3)

    def test_cancel_returns_stock_and_reapproval_takes_it_again(self):
        order = self.make_order()
        change_order_status(order, SUCCESS)
        change_order_status(order, FAILED)
        self.assertStock(5)
        change_order_status(order, FAILED)
        self.assertStock(5)
        change_order_status(order, SUCCESS)
        self.assertStock(3)

    def test_unpaid_order_cancel_does_not_add_stock(self):
        change_order_status(self.make_order(), FAILED)
        self.assertStock(5)

    def test_order_paid_before_this_feature_is_left_alone(self):
        order = self.make_order()
        OrderModel.objects.filter(pk=order.pk).update(status=SUCCESS)
        change_order_status(order, SUCCESS)
        self.assertStock(5)
        change_order_status(order, FAILED)
        self.assertStock(5)
        self.assertFalse(has_stock_shortage(order))

    def test_shortage_is_recorded_and_only_taken_stock_is_returned(self):
        order = self.make_order(quantity=7)
        with self.assertLogs("order.services.stock", "ERROR"):
            self.assertTrue(mark_payment_success(order.payment))
        self.assertStock(0)
        self.assertTrue(has_stock_shortage(order))
        self.assertEqual(order.order_items.get().stock_shortage, 2)
        order.refresh_from_db()
        self.assertEqual(order.status, SUCCESS)
        change_order_status(order, FAILED)
        self.assertStock(5)


class AdminOrderStockTests(StockTestCase):
    def setUp(self):
        super().setUp()
        admin = User.objects.create_superuser(
            email="admin@example.com", password="test-pass-123"
        )
        self.assertEqual(admin.type, UserType.superuser.value)
        self.client.force_login(admin)

    def set_payment_status(self, order, status):
        return self.client.post(
            reverse(
                "dashboard:admin:order-change-payment-status", kwargs={"pk": order.pk}
            ),
            {"payment-status": status},
        )

    def set_order_status(self, order, status):
        return self.client.post(
            reverse("dashboard:admin:order-change-status", kwargs={"pk": order.pk}),
            {"status": status},
        )

    def test_payment_stages_move_stock(self):
        order = self.make_order()
        for status, stock, order_status in (
            (PaymentStatusType.preparing.value, 3, SUCCESS),
            (PaymentStatusType.shipped.value, 3, SUCCESS),
            (PaymentStatusType.cancelled.value, 5, FAILED),
            (PaymentStatusType.preparing.value, 3, SUCCESS),
            (PaymentStatusType.awaiting_payment.value, 5, PENDING),
        ):
            self.set_payment_status(order, status)
            self.assertStock(stock)
            order.refresh_from_db()
            self.assertEqual(order.status, order_status)

    def test_order_status_form_moves_stock(self):
        order = self.make_order()
        self.set_order_status(order, SUCCESS)
        self.assertStock(3)
        self.set_order_status(order, FAILED)
        self.assertStock(5)

    def test_django_admin_moves_stock(self):
        order = self.make_order()
        url = reverse("admin:order_ordermodel_change", args=[order.pk])
        data = {
            "user": order.user_id,
            "shipping_method": order.shipping_method,
            "address": "-",
            "state": "Tehran",
            "city": "Tehran",
            "zip_code": "-",
            "payment": order.payment_id,
            "total_price": 0,
            "discount_amount": 0,
            "shipping_amount": 0,
            "tax_amount": 0,
            "status": SUCCESS,
            "card_receipt-TOTAL_FORMS": 0,
            "card_receipt-INITIAL_FORMS": 0,
        }
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertStock(3)

    def test_shortage_is_shown_to_admin(self):
        order = self.make_order(quantity=7)
        with self.assertLogs("order.services.stock", "ERROR"):
            self.set_payment_status(order, PaymentStatusType.preparing.value)
        response = self.client.get(
            reverse("dashboard:admin:order-detail", kwargs={"pk": order.pk})
        )
        self.assertContains(response, "کمبود موجودی: 2 عدد")
        self.assertContains(response, "موجودی انبار برای این سفارش کافی نبود")


class CheckoutStockTests(StockTestCase):
    def setUp(self):
        super().setUp()
        PaymentMethodSettings.get_solo()
        self.province = Province.objects.create(name="استان تست")
        self.city = City.objects.create(province=self.province, name="شهر تست")
        self.cart = CartModel.objects.create(user=self.user)
        self.client.force_login(self.user)

    def checkout(self, quantity):
        CartItemModel.objects.filter(cart__user=self.user).delete()
        cart = CartModel.objects.get(user=self.user)
        CartItemModel.objects.create(cart=cart, product=self.product, quantity=quantity)
        return self.client.post(
            reverse("order:checkout"),
            {
                "delivery_type": "freight",
                "freight_province": self.province.pk,
                "freight_city": self.city.pk,
                "freight_notes": "note",
                "coupon": "",
                "payment_method": PaymentMethodType.card_to_card.value,
            },
        )

    def test_more_than_stock_is_refused(self):
        response = self.checkout(6)
        self.assertRedirects(response, reverse("cart:cart-summary"))
        self.assertFalse(OrderModel.objects.exists())
        self.assertEqual(CartItemModel.objects.get().quantity, 6)

    def test_within_stock_places_order_without_taking_stock(self):
        self.checkout(5)
        self.assertEqual(OrderModel.objects.get().status, PENDING)
        self.assertStock(5)
