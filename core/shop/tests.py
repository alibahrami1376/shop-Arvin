from django.test import TestCase
from django.urls import reverse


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
