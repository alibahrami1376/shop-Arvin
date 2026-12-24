from accounts.models import User
from core.caching import get_home_newest_products
from django.core.cache import cache
from django.test import TestCase
from shop.models import ProductCategoryModel, ProductModel, ProductStatusType


class HomeNewestProductsTests(TestCase):
    """The home "newest" strip skips seat bases, judged by category, not by name."""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_customer(
            email="newest@example.com", password="x-Pass-123"
        )
        cls.seats = ProductCategoryModel.objects.create(title="بادی", slug="badi")
        cls.bases = ProductCategoryModel.objects.create(
            title="پایه صندلی کامیونت", slug="base-kamiyonet"
        )

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def product(self, title, category):
        product = ProductModel.objects.create(
            user=self.user,
            title=title,
            slug=title.replace(" ", "-"),
            description="x",
            status=ProductStatusType.publish.value,
        )
        product.category.add(category)
        return product

    def test_bases_are_skipped_and_seats_fill_the_strip(self):
        seats = [self.product(f"صندلی {n}", self.seats) for n in range(5)]
        for n in range(4):
            self.product(f"پایه {n}", self.bases)

        self.assertEqual(get_home_newest_products(), seats[:0:-1])

    def test_seat_with_the_word_base_in_its_name_stays(self):
        seat = self.product("صندلی بدون پایه", self.seats)

        self.assertEqual(get_home_newest_products(), [seat])
