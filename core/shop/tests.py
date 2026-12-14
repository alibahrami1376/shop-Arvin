from unittest.mock import Mock

from accounts.models import User
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from review.models import ReviewModel, ReviewStatusType

from shop.image_urls import safe_imagekit_url
from shop.models import ProductCategoryModel, ProductModel, ProductStatusType


class ProductGridHtmxTests(TestCase):
    """The grid serves a full page and an HTMX fragment from the same URL."""

    full_template = "shop/product-grid.html"
    fragment_template = "shop/partials/product-grid-fragment.html"

    def setUp(self):
        self.url = reverse("shop:product-grid")

    def test_normal_request_returns_full_page(self):
        response = self.client.get(self.url)

        self.assertTemplateUsed(response, self.full_template)
        self.assertContains(response, "<html")

    def test_htmx_request_returns_fragment(self):
        response = self.client.get(self.url, headers={"HX-Request": "true"})

        self.assertTemplateUsed(response, self.fragment_template)
        self.assertNotContains(response, "<html")

    def test_htmx_history_restore_returns_full_page(self):
        response = self.client.get(
            self.url,
            headers={"HX-Request": "true", "HX-History-Restore-Request": "true"},
        )

        self.assertTemplateUsed(response, self.full_template)
        self.assertContains(response, "<html")

    def test_vary_separates_fragment_from_full_page(self):
        for headers in ({}, {"HX-Request": "true"}):
            with self.subTest(headers=headers):
                response = self.client.get(self.url, headers=headers)
                vary = {v.strip().lower() for v in response["Vary"].split(",")}

                self.assertLessEqual(
                    {
                        "cookie",
                        "user-agent",
                        "hx-request",
                        "hx-target",
                        "hx-history-restore-request",
                    },
                    vary,
                )


class PageSpeedTests(TestCase):
    """Pages must not cost more queries, or disk checks, as the shop grows."""

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = self.create_user("seller@example.com")
        self.root = ProductCategoryModel.objects.create(title="b-root", slug="root")
        self.child = ProductCategoryModel.objects.create(
            title="a-child", slug="child", parent=self.root
        )
        self.grandchild = ProductCategoryModel.objects.create(
            title="grandchild", slug="grandchild", parent=self.child
        )
        self.product = self.create_product(0)

    def create_user(self, email):
        return User.objects.create(email=email)

    def create_product(self, number):
        product = ProductModel.objects.create(
            user=self.user,
            title=f"product {number}",
            slug=f"product-{number}",
            description="text",
            stock=5,
            status=ProductStatusType.publish.value,
            price=1000,
        )
        product.category.add(self.grandchild)
        return product

    def create_review(self, number, rate):
        return ReviewModel.objects.create(
            user=self.create_user(f"buyer{number}@example.com"),
            product=self.product,
            rate=rate,
            description="text",
            status=ReviewStatusType.accepted.value,
        )

    def count_queries(self, url):
        self.client.get(url)  # fill the shared caches first
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(self.client.get(url).status_code, 200)
        return len(queries)

    def test_list_queries_do_not_grow_with_products_or_categories(self):
        urls = (reverse("shop:product-grid"), self.root.get_absolute_url())
        before = [self.count_queries(url) for url in urls]
        for number in range(1, 8):
            self.create_product(number)
            ProductCategoryModel.objects.create(
                title=f"c{number}", slug=f"c{number}", parent=self.root
            )

        self.assertEqual([self.count_queries(url) for url in urls], before)

    def test_product_page_queries_do_not_grow_with_similar_products(self):
        self.create_product(1)
        url = self.product.get_absolute_url()
        before = self.count_queries(url)
        for number in range(2, 5):
            self.create_product(number)

        self.assertEqual(self.count_queries(url), before)

    def test_category_tree_is_ordered_and_uses_one_query(self):
        with self.assertNumQueries(1):
            tree = ProductCategoryModel.get_tree_ordered()
            titles = [category.get_indented_title() for category in tree]

        self.assertEqual(titles, ["b-root", "— a-child", "— — grandchild"])

    def test_category_page_includes_products_of_every_level_below(self):
        with self.assertNumQueries(1):
            ids = self.root.get_self_and_descendant_ids()

        self.assertEqual(ids, [self.root.pk, self.child.pk, self.grandchild.pk])

    def test_review_summary(self):
        for number, rate in enumerate((5, 5, 2)):
            self.create_review(number, rate)

        context = self.client.get(self.product.get_absolute_url()).context

        self.assertEqual(len(context["reviews"]), 3)
        self.assertEqual(context["reviews_count"]["rate_5"], 2)
        self.assertEqual(context["reviews_avg"]["rate_5"], 66.67)
        self.assertEqual(context["reviews_avg"]["rate_1"], 0)

    def test_visiting_does_not_store_a_session(self):
        for url in ("/", self.product.get_absolute_url()):
            self.client.get(url)

        self.assertFalse(Session.objects.exists())

    def test_cart_still_survives_between_visits(self):
        self.client.post(
            reverse("cart:session-add-product"), {"product_id": self.product.pk}
        )

        response = self.client.get(reverse("cart:cart-summary"))

        self.assertEqual(response.context["total_quantity"], 1)


class ImageUrlCacheTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.instance = Mock()
        self.instance._meta.label_lower = "shop.productmodel"
        self.instance.image.name = "product/a.jpg"
        self.instance.image_card.name = "CACHE/a.webp"
        self.instance.image_card.url = "/media/CACHE/a.webp"

    def test_found_image_is_checked_once(self):
        for _ in range(3):
            url = safe_imagekit_url(self.instance, "image_card")

        self.assertEqual(url, "/media/CACHE/a.webp")
        self.instance.image.storage.exists.assert_called_once()

    def test_missing_image_is_checked_again(self):
        exists = self.instance.image.storage.exists
        exists.return_value = False
        self.assertIn("img1", safe_imagekit_url(self.instance, "image_card"))

        exists.return_value = True
        url = safe_imagekit_url(self.instance, "image_card")

        self.assertEqual(url, "/media/CACHE/a.webp")

    def test_replaced_image_gets_its_new_url(self):
        safe_imagekit_url(self.instance, "image_card")
        self.instance.image.name = "product/b.jpg"
        self.instance.image_card.url = "/media/CACHE/b.webp"

        url = safe_imagekit_url(self.instance, "image_card")

        self.assertEqual(url, "/media/CACHE/b.webp")
