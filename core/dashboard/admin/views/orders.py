from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import FieldError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views.generic import DetailView, ListView, View
from order.models import OrderModel, OrderStatusType
from order.services.stock import change_order_status, has_stock_shortage
from payment.models import PaymentStatusType

from dashboard.admin.forms import AdminOrderStatusForm, AdminPaymentStatusForm
from dashboard.permissions import HasAdminAccessPermission

# The order status that goes with each payment stage the admin can pick.
_ORDER_STATUS_BY_PAYMENT_STATUS = {
    PaymentStatusType.awaiting_payment.value: OrderStatusType.pending.value,
    PaymentStatusType.preparing.value: OrderStatusType.success.value,
    PaymentStatusType.shipped.value: OrderStatusType.success.value,
    PaymentStatusType.payment_failed.value: OrderStatusType.failed.value,
    PaymentStatusType.cancelled.value: OrderStatusType.failed.value,
}


def _warn_on_stock_shortage(request, order):
    if order.is_successful and has_stock_shortage(order):
        messages.warning(
            request,
            "موجودی انبار برای این سفارش کافی نبود. کمبود هر کالا در جدول مشخص است.",
        )


class AdminOrderListView(LoginRequiredMixin, HasAdminAccessPermission, ListView):
    template_name = "dashboard/admin/orders/order-list.html"
    paginate_by = 10

    def get_paginate_by(self, queryset):
        return self.request.GET.get("page_size", self.paginate_by)

    def get_queryset(self):
        queryset = OrderModel.objects.all()
        if search_q := self.request.GET.get("q"):
            queryset = queryset.filter(
                Q(id__icontains=search_q) | Q(tracking_code__icontains=search_q)
            )
        if status := self.request.GET.get("status"):
            queryset = queryset.filter(status=status)
        if order_by := self.request.GET.get("order_by"):
            try:
                queryset = queryset.order_by(order_by)
            except FieldError:
                pass
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["total_items"] = self.get_queryset().count()
        context["status_types"] = OrderStatusType.choices
        return context


class AdminOrderDetailView(LoginRequiredMixin, HasAdminAccessPermission, DetailView):
    template_name = "dashboard/admin/orders/order-detail.html"

    def get_queryset(self):
        return OrderModel.objects.select_related(
            "user", "user__user_profile", "payment", "card_receipt"
        ).all()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["status_form"] = AdminOrderStatusForm(instance=self.object)
        pay = self.object.payment
        context["payment_form"] = (
            AdminPaymentStatusForm(instance=pay) if pay is not None else None
        )
        return context


class AdminOrderChangeStatusView(LoginRequiredMixin, HasAdminAccessPermission, View):
    http_method_names = ["post"]

    def post(self, request, pk, *args, **kwargs):
        order = get_object_or_404(OrderModel, pk=pk)
        form = AdminOrderStatusForm(request.POST, instance=order)
        if form.is_valid():
            change_order_status(order, form.cleaned_data["status"])
            messages.success(request, "وضعیت سفارش به‌روزرسانی شد.")
            _warn_on_stock_shortage(request, order)
        else:
            messages.error(
                request,
                "تغییر وضعیت انجام نشد. دوباره تلاش کنید.",
            )
        return redirect(reverse_lazy("dashboard:admin:order-detail", kwargs={"pk": pk}))


class AdminOrderPaymentStatusView(LoginRequiredMixin, HasAdminAccessPermission, View):
    http_method_names = ["post"]

    def post(self, request, pk, *args, **kwargs):
        order = get_object_or_404(
            OrderModel.objects.select_related("payment"),
            pk=pk,
        )
        if order.payment is None:
            messages.error(request, "برای این سفارش رکورد پرداختی ثبت نشده است.")
            return redirect(
                reverse_lazy("dashboard:admin:order-detail", kwargs={"pk": pk})
            )
        form = AdminPaymentStatusForm(
            request.POST,
            instance=order.payment,
        )
        if form.is_valid():
            with transaction.atomic():
                payment = form.save()
                order_status = _ORDER_STATUS_BY_PAYMENT_STATUS[payment.status]
                if (
                    form.has_changed()
                    or order_status == OrderStatusType.success.value
                ):
                    change_order_status(order, order_status)
            messages.success(request, "مرحلهٔ پرداخت و ارسال به‌روزرسانی شد.")
            _warn_on_stock_shortage(request, order)
        else:
            messages.error(
                request,
                "تغییر وضعیت پرداخت انجام نشد. ورودی را بررسی کنید.",
            )
        return redirect(reverse_lazy("dashboard:admin:order-detail", kwargs={"pk": pk}))


class AdminOrderInvoiceView(LoginRequiredMixin, HasAdminAccessPermission, DetailView):
    template_name = "dashboard/admin/orders/order-invoice.html"

    def get_queryset(self):
        return OrderModel.objects.filter(status=OrderStatusType.success.value)
