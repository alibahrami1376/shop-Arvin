"""ImageKit processors shared by the product image specs."""

from PIL import Image, ImageDraw, ImageFilter

# Width of the image edge that is stretched into the empty space.
EDGE_PX = 3
# How far the photo fades into that filled space, so no seam shows.
FADE_PX = 8
# Strong blur, so small marks on the edge become a smooth colour.
BAND_BLUR = 40


class FillToAspect:
    """Pad an image to a fixed aspect ratio by extending its own edges.

    Nothing is cut off: the empty bands take the blurred colour of the
    photo's edge, which matches the plain backgrounds of product photos.
    """

    def __init__(self, width, height):
        self.ratio = width / height

    def process(self, img):
        width, height = img.size
        if abs(width / height - self.ratio) < 0.01:
            return img
        if width / height > self.ratio:
            return self._pad(img, width, round(width / self.ratio), vertical=True)
        return self._pad(img, round(height * self.ratio), height, vertical=False)

    def _pad(self, img, new_width, new_height, *, vertical):
        mode = "RGBA" if "A" in img.getbands() or "transparency" in img.info else "RGB"
        img = img.convert(mode)
        width, height = img.size
        x, y = (new_width - width) // 2, (new_height - height) // 2
        canvas = Image.new(mode, (new_width, new_height))

        if vertical:
            edges = (
                ((0, 0, width, EDGE_PX), (width, y), (0, 0)),
                (
                    (0, height - EDGE_PX, width, height),
                    (width, new_height - y - height),
                    (0, y + height),
                ),
            )
        else:
            edges = (
                ((0, 0, EDGE_PX, height), (x, height), (0, 0)),
                (
                    (width - EDGE_PX, 0, width, height),
                    (new_width - x - width, height),
                    (x + width, 0),
                ),
            )
        for box, size, position in edges:
            if size[0] > 0 and size[1] > 0:
                band = (
                    img.crop(box)
                    .resize(size)
                    .filter(ImageFilter.GaussianBlur(BAND_BLUR))
                )
                canvas.paste(band, position)

        # Under the photo, a blurred copy keeps the faded edge the same colour.
        canvas.paste(img.filter(ImageFilter.GaussianBlur(10)), (x, y))
        canvas.paste(img, (x, y), self._fade_mask(img.size, vertical))
        return canvas

    @staticmethod
    def _fade_mask(size, vertical):
        width, height = size
        mask = Image.new("L", size, 255)
        draw = ImageDraw.Draw(mask)
        for step in range(FADE_PX):
            value = round(255 * step / FADE_PX)
            if vertical:
                draw.line((0, step, width, step), fill=value)
                draw.line((0, height - 1 - step, width, height - 1 - step), fill=value)
            else:
                draw.line((step, 0, step, height), fill=value)
                draw.line((width - 1 - step, 0, width - 1 - step, height), fill=value)
        return mask
