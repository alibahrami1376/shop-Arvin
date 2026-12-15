import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.template.loader import render_to_string
from django.test import TestCase, override_settings
from PIL import Image

from core.imagekit_specs import BANNER_MOBILE_SIZE, BANNER_SIZE
from website.models import HomeBanner


def _upload(size):
    buf = io.BytesIO()
    Image.new("RGB", size, "white").save(buf, "PNG")
    return SimpleUploadedFile("b.png", buf.getvalue(), content_type="image/png")


def _spec_size(spec):
    spec.generate()
    with Image.open(spec.storage.open(spec.name)) as img:
        return img.size


class FixedBannerFrameTests(TestCase):
    """Every banner comes out in the same 12:5 frame, whatever was uploaded."""

    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media)
        self.override.enable()

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media, ignore_errors=True)

    def _banner(self, size):
        return HomeBanner.objects.create(title="t", image=_upload(size))

    def test_frame_is_12_by_5(self):
        self.assertEqual(BANNER_SIZE, (1920, 800))
        self.assertEqual(BANNER_MOBILE_SIZE, (824, 343))

    def test_any_upload_shape_gives_the_same_size(self):
        for size in [(1920, 800), (1200, 900), (600, 1200), (3000, 500), (400, 300)]:
            with self.subTest(size=size):
                banner = self._banner(size)
                self.assertEqual(_spec_size(banner.image_display), BANNER_SIZE)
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
