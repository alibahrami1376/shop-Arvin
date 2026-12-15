import json
import re
from collections import Counter
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponsePermanentRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.generic import DetailView, ListView, View
from review.models import ReviewModel, ReviewStatusType

from core.seo import (
    breadcrumb_for_category,
    breadcrumb_for_product,
    breadcrumb_home_shop,
    breadcrumb_json_ld,
    normalize_meta_description,
)
from core.views_meta import ObjectMetadataMixin, SiteMetadataMixin

from .models import (
    ProductCategoryModel,
    ProductModel,
    ProductStatusType,
    WishlistProductModel,
)


# The price column holds 10 digits; a bigger number would overflow PostgreSQL.
MAX_PRICE = Decimal("9999999999")
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def parse_price(raw):
    """Price from the filter box (Persian digits and commas allowed), or None."""
    text = (raw or "").translate(_DIGITS)
    for mark in (",", "٬", "،", " "):
        text = text.replace(mark, "")
    try:
        price = Decimal(text)
    except InvalidOperation:
        return None
    if not price.is_finite() or price < 0:
        return None
    return min(price, MAX_PRICE)


class ShopProductListMixin:
    """Shared list/filter/pagination for product grid and category landings."""

    template_name = "shop/product-grid.html"
    htmx_template_name = "shop/partials/product-grid-fragment.html"
    paginate_by = 12
    allowed_page_sizes = (12, 15, 18, 24, 30, 36)
    # Only the sorts the page offers; anything else falls back to the default.
    allowed_orderings = ("-price", "price", "-created_date", "created_date")
    default_ordering = "-price"

    def get_ordering(self):
        order_by = self.request.GET.get("order_by")
        if order_by in self.allowed_orderings:
            return order_by
        return self.default_ordering

    def get_template_names(self):
        headers = self.request.headers
        # On a history-cache miss, htmx re-requests the URL and needs the full page.
        if (
            headers.get("HX-Request") == "true"
            and headers.get("HX-History-Restore-Request") != "true"
        ):
            return [self.htmx_template_name]
        return [self.template_name]

    def get_paginate_by(self, queryset):
        raw = self.request.GET.get("page_size")
        try:
            page_size = int(raw)
        except (TypeError, ValueError):
            return self.paginate_by
        if page_size in self.allowed_page_sizes:
            return page_size
        return self.paginate_by

    def get_published_queryset(self):
        return ProductModel.objects.filter(
            status=ProductStatusType.publish.value
        ).prefetch_related("category")

    def apply_common_filters(self, queryset):
        if search_q := self.request.GET.get("q"):
            queryset = queryset.filter(title__icontains=search_q)
        if (min_price := parse_price(self.request.GET.get("min_price"))) is not None:
            queryset = queryset.filter(price__gte=min_price)
        if (max_price := parse_price(self.request.GET.get("max_price"))) is not None:
            queryset = queryset.filter(price__lte=max_price)
        # "-id" keeps products with the same price in a fixed order across pages.
        return queryset.order_by(self.get_ordering(), "-id")

    def get_list_context_data(self, context):
        context["total_items"] = context["paginator"].count
        context["current_ordering"] = self.get_ordering()
        context["wishlist_items"] = (
            WishlistProductModel.objects.filter(user=self.request.user).values_list(
                "product__id", flat=True
            )
            if self.request.user.is_authenticated
            else []
        )
        context["categories"] = ProductCategoryModel.get_tree_ordered()
        return context


class ShopProductGridView(ShopProductListMixin, SiteMetadataMixin, ListView):
    title = "فروشگاه صندلی ماشین سنگین آروین"
    description = (
        "لیست محصولات فروشگاه آروین؛ صندلی راننده ماشین سنگین،نیمه سنگین و راهسازی،"
        "مقایسه کنید و آنلاین سفارش دهید با ارسال سریع به سراسر کشور."
    )

    def dispatch(self, request, *args, **kwargs):
        category_id = request.GET.get("category_id")
        if category_id:
            try:
                category = ProductCategoryModel.objects.get(pk=category_id)
            except (ProductCategoryModel.DoesNotExist, ValueError, TypeError):
                pass
            else:
                params = request.GET.copy()
                params.pop("category_id", None)
                target = category.get_absolute_url()
                query = params.urlencode()
                if query:
                    target = f"{target}?{query}"
                return HttpResponsePermanentRedirect(target)
        return super().dispatch(request, *args, **kwargs)

    def get_meta_title(self, context=None):
        q = self.request.GET.get("q")
        if q:
            return f"جستجو: {q} - {settings.SITE_NAME}"
        return super().get_meta_title(context)

    def get_meta_description(self, context=None):
        q = self.request.GET.get("q")
        if q:
            return normalize_meta_description(
                f"نتایج جستجو برای «{q}» در فروشگاه آروین؛ "
                f"محصولات مرتبط با لوازم و قطعات کامیون را پیدا کنید."
            )
        return super().get_meta_description(context)

    def get_queryset(self):
        return self.apply_common_filters(self.get_published_queryset())

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context = self.get_list_context_data(context)
        items = [
            *breadcrumb_home_shop(),
            {"name": "محصولات", "url": self.request.path},
        ]
        context["breadcrumb_items"] = items
        context["breadcrumb_json_ld"] = breadcrumb_json_ld(items)
        return context


class ShopProductCategoryView(ShopProductListMixin, SiteMetadataMixin, ListView):
    """Category landing: /shop/category/<slug>/"""

    def dispatch(self, request, *args, **kwargs):
        self.category = get_object_or_404(ProductCategoryModel, slug=kwargs.get("slug"))
        return super().dispatch(request, *args, **kwargs)

    def get_meta_title(self, context=None):
        return f"{self.category.title} - {settings.SITE_NAME}"

    def get_meta_description(self, context=None):
        return normalize_meta_description(
            f"خرید {self.category.title} از فروشگاه آروین؛ محصولات این دسته را "
            f"مشاهده کنید و آنلاین سفارش دهید با ارسال سریع و پشتیبانی تخصصی."
        )

    def get_queryset(self):
        category_ids = self.category.get_self_and_descendant_ids()
        queryset = self.get_published_queryset().filter(category__id__in=category_ids)
        return self.apply_common_filters(queryset).distinct()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context = self.get_list_context_data(context)
        context["active_category"] = self.category
        items = breadcrumb_for_category(self.category)
        context["breadcrumb_items"] = items
        context["breadcrumb_json_ld"] = breadcrumb_json_ld(items)
        return context


class ShopProductDetailView(ObjectMetadataMixin, DetailView):
    template_name = "shop/product-detail.html"
    queryset = ProductModel.objects.filter(
        status=ProductStatusType.publish.value
    ).prefetch_related("category", "tags", "product_images")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        product = self.object
        # The page lists every review, so count the loaded rows in Python.
        reviews = list(
            ReviewModel.objects.filter(
                product=product, status=ReviewStatusType.accepted.value
            ).select_related("user", "user__user_profile")
        )
        rates = Counter(review.rate for review in reviews)
        context["reviews"] = reviews
        context["reviews_count"] = {f"rate_{rate}": rates[rate] for rate in range(1, 6)}
        context["reviews_avg"] = {
            f"rate_{rate}": round(rates[rate] / len(reviews) * 100, 2) if reviews else 0
            for rate in range(1, 6)
        }
        context["is_wished"] = (
            self.request.user.is_authenticated
            and WishlistProductModel.objects.filter(
                user=self.request.user, product=product
            ).exists()
        )
        items = breadcrumb_for_product(product)
        context["breadcrumb_items"] = items
        context["breadcrumb_json_ld"] = breadcrumb_json_ld(items)
        return context


def product_detail_legacy_redirect(request, slug):
    """301 from legacy /shop/product/<slug>/detail/ to canonical product URL."""
    url = reverse("shop:product-detail", kwargs={"slug": slug})
    return redirect(url, permanent=True)


_WISHLIST_EXTRA_CLASS_RE = re.compile(r"[^a-zA-Z0-9_\-\s]")


class AddOrRemoveWishlistView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        product_id = request.POST.get("product_id")
        extra_class = _WISHLIST_EXTRA_CLASS_RE.sub(
            "", request.POST.get("extra_class", "")
        ).strip()
        is_wished = False
        message = ""
        if product_id:
            try:
                wishlist_item = WishlistProductModel.objects.get(
                    user=request.user, product__id=product_id
                )
                wishlist_item.delete()
                is_wished = False
                message = "محصول از لیست علایق حذف شد"
            except WishlistProductModel.DoesNotExist:
                WishlistProductModel.objects.create(
                    user=request.user, product_id=product_id
                )
                is_wished = True
                message = "محصول به لیست علایق اضافه شد"

        response = render(
            request,
            "shop/partials/wishlist-button.html",
            {
                "product_id": product_id,
                "is_wished": is_wished,
                "extra_class": extra_class,
            },
        )
        if message:
            response["HX-Trigger"] = json.dumps(
                {
                    "showToast": {
                        "text": message,
                        "className": "info",
                        "background": "blue",
                        "duration": 2500,
                    }
                }
            )
        return response
