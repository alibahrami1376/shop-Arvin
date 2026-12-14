from django.contrib import admin

from .models import (
    CardToCardReceipt,
    CheckoutPricingSettings,
    City,
    CouponModel,
    OrderItemModel,
    OrderModel,
    Province,
    UserAddressModel,
)
from .services.stock import change_order_status

# Register your models here.


@admin.register(Province)
class ProvinceAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "is_active", "sort_order")
    list_filter = ("is_active",)
    search_fields = ("name",)
    ordering = ("sort_order", "name")


@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "province", "is_active", "sort_order")
    list_filter = ("province", "is_active")
    search_fields = ("name", "province__name")
    autocomplete_fields = ("province",)
    ordering = ("province__name", "sort_order", "name")


class CardToCardReceiptInline(admin.StackedInline):
    model = CardToCardReceipt
    extra = 0
    max_num = 1
    fields = (
        "image",
        "note",
        "amount",
        "transfer_datetime",
        "tracking_ref",
        "created_date",
        "updated_date",
    )
    readonly_fields = ("created_date", "updated_date")


@admin.register(OrderModel)
class OrderModelAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "tracking_code",
        "user",
        "shipping_method",
        "city",
        "total_price",
        "discount_amount",
        "shipping_amount",
        "tax_amount",
        "coupon",
        "status",
        "created_date",
    )
    search_fields = ("tracking_code", "user__email")
    readonly_fields = ("tracking_code",)
    inlines = (CardToCardReceiptInline,)

    def save_model(self, request, obj, form, change):
        if not change or "status" not in form.changed_data:
            super().save_model(request, obj, form, change)
            return
        new_status = obj.status
        obj.status = form.initial["status"]
        super().save_model(request, obj, form, change)
        change_order_status(obj, new_status)


@admin.register(OrderItemModel)
class OrderItemModelAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "order",
        "product",
        "quantity",
        "stock_deducted",
        "price",
        "created_date",
    )


@admin.register(CouponModel)
class CouponModelAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "code",
        "discount_percent",
        "max_limit_usage",
        "used_by_count",
        "expiration_date",
        "created_date",
    )

    def used_by_count(self, obj):
        return obj.used_by.all().count()


@admin.register(CheckoutPricingSettings)
class CheckoutPricingSettingsAdmin(admin.ModelAdmin):
    list_display = (
        "shipping_enabled",
        "shipping_tehran_amount",
        "shipping_province_amount",
        "tax_enabled",
        "tax_percent",
        "updated_date",
    )

    def has_add_permission(self, request):
        return not CheckoutPricingSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(UserAddressModel)
class UserAddressModelAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "state", "city", "zip_code", "created_date")
