"""Shared ImageKit specs — reuse across shop, blog, banners, …"""

from imagekit.models import ImageSpecField
from imagekit.processors import ResizeToFill, ResizeToFit

from core.image_processors import FillToAspect


def product_card_image(source="image"):
    """List / home card — 3:4, 1080×1440; other shapes are padded, never cut."""
    return ImageSpecField(
        source=source,
        processors=[ResizeToFit(1080, 1440), FillToAspect(3, 4)],
        format="WEBP",
        options={"quality": 82},
    )


def product_card_image_mobile(source="image"):
    """Mobile home/grid cards — ~540×720 (3:4), enough for 2-col phones."""
    return ImageSpecField(
        source=source,
        processors=[ResizeToFit(540, 720), FillToAspect(3, 4)],
        format="WEBP",
        options={"quality": 78},
    )


def product_card_image_small(source="image"):
    """Small card — 360×480 (3:4) for narrow phone grids; padded, never cut."""
    return ImageSpecField(
        source=source,
        processors=[ResizeToFit(360, 480), FillToAspect(3, 4)],
        format="WEBP",
        options={"quality": 76},
    )


def product_detail_image(source="image"):
    """PDP main gallery — 3:4, 1080×1440; other shapes are padded, never cut."""
    return ImageSpecField(
        source=source,
        processors=[ResizeToFit(1080, 1440), FillToAspect(3, 4)],
        format="WEBP",
        options={"quality": 85},
    )


def blog_gallery_image(source="file"):
    """Blog extra images (keep aspect, max 800)."""
    return ImageSpecField(
        source=source,
        processors=[ResizeToFit(800, 800)],
        format="WEBP",
        options={"quality": 85},
    )


def product_thumb_image(source="image"):
    """Cart / order / wishlist thumbnail — 3:4, padded, never cut."""
    return ImageSpecField(
        source=source,
        processors=[ResizeToFit(90, 120), FillToAspect(3, 4)],
        format="WEBP",
        options={"quality": 78},
    )


def product_gallery_thumb_image(source="file"):
    """PDP gallery strip thumbs — portrait 3:4, no crop."""
    return ImageSpecField(
        source=source,
        processors=[ResizeToFit(90, 120)],
        format="WEBP",
        options={"quality": 78},
    )


def blog_card_image(source="image"):
    """Blog list / home / related card cover."""
    return ImageSpecField(
        source=source,
        processors=[ResizeToFill(640, 360)],
        format="WEBP",
        options={"quality": 82},
    )


def blog_hero_image(source="image"):
    """Blog detail hero (keep aspect, max width)."""
    return ImageSpecField(
        source=source,
        processors=[ResizeToFit(1200, 675)],
        format="WEBP",
        options={"quality": 85},
    )


# Every home banner is shown in one fixed 12:5 frame so the page never grows
# or shrinks when the slider moves to the next banner. Uploads of another
# shape are cropped from the centre to fit.
BANNER_SIZE = (1920, 800)
BANNER_MOBILE_SIZE = (824, 343)
# Laptops (1280-1536px wide) get this middle size instead of the full 1920.
BANNER_LAPTOP_SIZE = (1440, 600)


def site_logo_small_image(source="logo"):
    """Header/footer logo — shown at most ~54×60, so 120×133 covers 2× screens."""
    return ImageSpecField(
        source=source,
        processors=[ResizeToFit(120, 133)],
        format="WEBP",
        options={"quality": 90},
    )


def banner_display_image(source="image"):
    """Home banners: cropped to the fixed 1920x800 frame, compressed to WebP."""
    return ImageSpecField(
        source=source,
        processors=[ResizeToFill(*BANNER_SIZE)],
        format="WEBP",
        options={"quality": 72},
    )


def banner_display_image_laptop(source="image"):
    """Laptop banner — same 12:5 frame at 1440w, between mobile and full size."""
    return ImageSpecField(
        source=source,
        processors=[ResizeToFill(*BANNER_LAPTOP_SIZE)],
        format="WEBP",
        options={"quality": 72},
    )


def banner_display_image_mobile(source="image"):
    """Mobile LCP banner — same 12:5 frame at 824w for phone viewports."""
    return ImageSpecField(
        source=source,
        processors=[ResizeToFill(*BANNER_MOBILE_SIZE)],
        format="WEBP",
        options={"quality": 70},
    )
