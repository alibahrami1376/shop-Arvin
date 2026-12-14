"""Keep product stock in step with order status.

Stock is only checked when an order is placed. It is taken when the order
becomes successful and given back if a successful order is later cancelled.
"""

import logging

from django.db import transaction
from django.db.models import F
from shop.models import ProductModel

from order.models import OrderModel, OrderStatusType

logger = logging.getLogger(__name__)


class InsufficientStockError(Exception):
    message = "موجودی بعضی کالاها کافی نیست. لطفاً تعداد آن‌ها را در سبد خرید اصلاح کنید."

    def __init__(self):
        super().__init__(self.message)


def ensure_cart_in_stock(cart) -> None:
    for item in cart.cart_items.select_related("product"):
        if not 1 <= item.quantity <= item.product.stock:
            raise InsufficientStockError()


@transaction.atomic
def change_order_status(order: OrderModel, new_status: int) -> None:
    """Set the order status and move stock once per real transition."""
    locked = OrderModel.objects.select_for_update().get(pk=order.pk)
    old_status = locked.status
    if old_status != new_status:
        locked.status = new_status
        locked.save(update_fields=["status", "updated_date"])
        if new_status == OrderStatusType.success.value:
            _take_stock(locked)
        elif old_status == OrderStatusType.success.value:
            _return_stock(locked)
    order.status = new_status


def has_stock_shortage(order: OrderModel) -> bool:
    return order.order_items.filter(stock_deducted__lt=F("quantity")).exists()


def _take_stock(order: OrderModel) -> None:
    # Always lock products in the same order, so two orders cannot deadlock.
    items = order.order_items.filter(stock_deducted__isnull=True)
    for item in items.order_by("product_id", "pk"):
        product = ProductModel.objects.filter(pk=item.product_id)
        stock = product.select_for_update().values_list("stock", flat=True).get()
        # The customer has already paid, so a shortage is recorded, not refused.
        taken = min(stock, item.quantity)
        if taken < item.quantity:
            logger.error(
                "Stock shortage: order=%s product=%s wanted=%s available=%s",
                order.pk,
                item.product_id,
                item.quantity,
                stock,
            )
        product.update(stock=F("stock") - taken)
        item.stock_deducted = taken
        item.save(update_fields=["stock_deducted", "updated_date"])


def _return_stock(order: OrderModel) -> None:
    items = order.order_items.filter(stock_deducted__isnull=False)
    for item in items.order_by("product_id", "pk"):
        ProductModel.objects.filter(pk=item.product_id).update(
            stock=F("stock") + item.stock_deducted
        )
        item.stock_deducted = None
        item.save(update_fields=["stock_deducted", "updated_date"])
