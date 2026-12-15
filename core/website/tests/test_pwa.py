from django.test import TestCase
from django.urls import reverse


class PwaFilesTests(TestCase):
    def test_manifest_uses_same_site_paths(self):
        data = self.client.get(reverse("pwa-manifest")).json()

        self.assertEqual(data["start_url"], "/")
        self.assertEqual(data["scope"], "/")
        self.assertTrue(all(i["src"].startswith("/static/") for i in data["icons"]))

    def test_service_worker_has_no_http_links_and_copies_before_use(self):
        body = self.client.get(reverse("pwa-service-worker")).content.decode()

        self.assertNotIn("http://", body)
        self.assertIn("const copy = response.clone();", body)
        self.assertNotIn("cache.put(request, response.clone())", body)
