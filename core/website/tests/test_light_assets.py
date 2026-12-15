import io
import shutil
import tempfile

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.template.loader import render_to_string
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from core.storage import SafeManifestStaticFilesStorage
from website.models import SiteBrandingSettings


def _png(size):
    buf = io.BytesIO()
    Image.new("RGBA", size, (200, 30, 30, 255)).save(buf, "PNG")
    return SimpleUploadedFile("logo.png", buf.getvalue(), content_type="image/png")


class SmallLogoTests(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        self.enterContext(override_settings(MEDIA_ROOT=self.media))
        cache.clear()
        self.addCleanup(cache.clear)
        self.branding = SiteBrandingSettings.get_solo()
        self.branding.logo = _png((200, 222))
        self.branding.save()

    def _size(self, url):
        with Image.open(f"{self.media}/{url.removeprefix('/media/')}") as img:
            return img.format, img.size

    def test_small_logo_is_a_small_webp(self):
        fmt, (width, height) = self._size(self.branding.logo_small_url)
        self.assertEqual(fmt, "WEBP")
        self.assertLessEqual(width, 120)
        self.assertLessEqual(height, 133)

    def test_pages_get_the_small_logo_and_the_invoice_the_original(self):
        ctx = {"site_branding": self.branding, "site_logo_width": 200,
               "site_logo_height": 222}
        page = render_to_string("includes/partials/site-logo-img.html", ctx)
        invoice = render_to_string(
            "includes/partials/site-logo-img.html", {**ctx, "full": True}
        )
        self.assertIn(self.branding.logo_small_url, page)
        self.assertIn(f'src="{self.branding.logo.url}"', invoice)

    def test_without_logo_the_default_file_is_used(self):
        self.branding.logo = None
        self.assertTrue(self.branding.logo_small_url.endswith("img/ghasetak.png"))


class SafeManifestStorageTests(SimpleTestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)

    def test_without_manifest_the_plain_name_is_used(self):
        storage = SafeManifestStaticFilesStorage(location=self.root, base_url="/s/")
        self.assertEqual(storage.url("css/missing.css"), "/s/css/missing.css")

    def test_leading_slash_is_ignored(self):
        storage = SafeManifestStaticFilesStorage(location=self.root, base_url="/s/")
        self.assertEqual(storage.url("/svg/x.svg"), "/s/svg/x.svg")

    def test_missing_css_reference_is_left_as_it_is(self):
        from django.core.files.base import ContentFile

        storage = SafeManifestStaticFilesStorage(location=self.root, base_url="/s/")
        storage.save("img/ok.png", ContentFile(b"png"))
        storage.save(
            "css/site.css",
            ContentFile(b'a{background:url("../img/gone.png")}'
                        b'b{background:url("../img/ok.png")}'),
        )
        paths = {p: (storage, p) for p in ("img/ok.png", "css/site.css")}
        results = list(storage.post_process(paths))

        self.assertFalse([r for r in results if isinstance(r[2], Exception)])
        hashed = storage.stored_name("css/site.css")
        css = storage.open(hashed).read().decode()
        self.assertIn('url("../img/gone.png")', css)
        self.assertRegex(css, r'url\("\.\./img/ok\.[0-9a-f]{12}\.png"\)')


class ServiceWorkerHashedNamesTests(SimpleTestCase):
    def test_precache_uses_the_static_storage_names(self):
        from django.templatetags.static import static

        body = self.client.get(reverse("pwa-service-worker")).content.decode()
        self.assertIn(f'"{static("css/styles.css")}"', body)
        self.assertIn('"/manifest.webmanifest"', body)
