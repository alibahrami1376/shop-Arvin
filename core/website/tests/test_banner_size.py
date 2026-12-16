import io
import re
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.template.loader import render_to_string
from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings
from PIL import Image

from core.imagekit_specs import BANNER_LAPTOP_SIZE, BANNER_MOBILE_SIZE, BANNER_SIZE
from website.models import HomeBanner


def _upload(size):
    buf = io.BytesIO()
    Image.new("RGB", size, "white").save(buf, "PNG")
    return SimpleUploadedFile("b.png", buf.getvalue(), content_type="image/png")


def _spec_size(spec):
    spec.generate()
    with Image.open(spec.storage.open(spec.name)) as img:
        return img.size


class _TempMediaTestCase(TestCase):
    def setUp(self):
        # ImageKit remembers generated files in the cache; each test has its
        # own MEDIA_ROOT, so forget files an earlier test made.
        cache.clear()
        self.media = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media)
        self.override.enable()

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media, ignore_errors=True)

    def _banner(self, size):
        return HomeBanner.objects.create(title="t", image=_upload(size))


class FixedBannerFrameTests(_TempMediaTestCase):
    """Every banner comes out in the same 12:5 frame, whatever was uploaded."""

    def test_frame_is_12_by_5(self):
        self.assertEqual(BANNER_SIZE, (1920, 800))
        self.assertEqual(BANNER_LAPTOP_SIZE, (1440, 600))
        self.assertEqual(BANNER_MOBILE_SIZE, (824, 343))

    def test_any_upload_shape_gives_the_same_size(self):
        for size in [(1920, 800), (1200, 900), (600, 1200), (3000, 500), (400, 300)]:
            with self.subTest(size=size):
                banner = self._banner(size)
                self.assertEqual(_spec_size(banner.image_display), BANNER_SIZE)
                self.assertEqual(
                    _spec_size(banner.image_display_laptop), BANNER_LAPTOP_SIZE
                )
                self.assertEqual(
                    _spec_size(banner.image_display_mobile), BANNER_MOBILE_SIZE
                )

    def test_slide_img_tag_declares_the_frame(self):
        banner = self._banner((1920, 800))
        for mobile, (w, h) in [(True, BANNER_MOBILE_SIZE), (False, BANNER_SIZE)]:
            html = render_to_string(
                "website/partials/home-banner-slide.html",
                {"banner": banner, "is_mobile_site": mobile, "is_first": True},
            )
            self.assertIn(f'width="{w}"', html)
            self.assertIn(f'height="{h}"', html)


class BannerSlideLoadingTests(_TempMediaTestCase):
    """Only the first banner downloads with the page; the rest wait."""

    def _slide(self, banner, mobile, first):
        return render_to_string(
            "website/partials/home-banner-slide.html",
            {"banner": banner, "is_mobile_site": mobile, "is_first": first},
        )

    def test_first_banner_loads_right_away(self):
        html = self._slide(self._banner((1920, 800)), mobile=False, first=True)
        self.assertRegex(html, r'\ssrc="')
        self.assertRegex(html, r'\ssrcset="')
        self.assertNotIn("data-banner-src", html)
        self.assertIn('fetchpriority="high"', html)

    def test_later_banners_wait_for_the_slider(self):
        html = self._slide(self._banner((1920, 800)), mobile=False, first=False)
        self.assertNotRegex(html, r'\ssrc="')
        self.assertNotRegex(html, r'\ssrcset="')
        self.assertIn('data-banner-src="', html)
        self.assertIn('data-banner-srcset="', html)

    def test_desktop_offers_laptop_and_full_sizes(self):
        html = self._slide(self._banner((1920, 800)), mobile=False, first=True)
        srcset = re.search(r'\ssrcset="([^"]*)"', html).group(1)
        self.assertIn(" 824w", srcset)
        self.assertIn(" 1440w", srcset)
        self.assertIn(" 1920w", srcset)
        self.assertIn('sizes="100vw"', html)

    def test_mobile_never_gets_the_full_desktop_size(self):
        html = self._slide(self._banner((1920, 800)), mobile=True, first=True)
        srcset = re.search(r'\ssrcset="([^"]*)"', html).group(1)
        self.assertIn(" 1440w", srcset)
        self.assertNotIn(" 1920w", srcset)


class HeaderFontTests(TestCase):
    def test_header_reuses_the_site_bold_font(self):
        css = (settings.BASE_DIR / "static/css/styles.css").read_text(encoding="utf-8")
        face = re.search(r"font-family: 'VazirHeader';(.*?)\}", css, re.S).group(1)
        self.assertIn("fonts/vazir/Vazir-Bold-FD.woff2", face)
        self.assertNotIn("vazir-font-v16", css)
