from django.test import TestCase
from django.urls import reverse

from blog.models import Post


class BlogSearchOrderTests(TestCase):
    """Posts with the word in the title come before posts with it in the text."""

    def post(self, title, content, published=True):
        return Post.objects.create(
            title=title, slug=title, content=content, status=published
        )

    def titles(self, query):
        response = self.client.get(reverse("blog:search"), {"q": query})
        self.assertEqual(response.status_code, 200)
        return [p.title for p in response.context["posts"]]

    def test_title_matches_come_first(self):
        # Created oldest → newest, so plain date order would put body matches first.
        self.post("seat-guide", "how to choose a seat")
        self.post("old-news", "the seat story")
        self.post("cushion", "nothing here")
        self.post("new-news", "another seat note")

        self.assertEqual(
            self.titles("seat"), ["seat-guide", "new-news", "old-news"]
        )

    def test_newest_first_inside_each_group(self):
        self.post("seat-a", "x")
        self.post("seat-b", "x")
        self.post("note-a", "seat")
        self.post("note-b", "seat")

        self.assertEqual(
            self.titles("seat"), ["seat-b", "seat-a", "note-b", "note-a"]
        )

    def test_unpublished_posts_stay_hidden_and_spaces_are_ignored(self):
        self.post("seat-draft", "x", published=False)
        self.post("seat-live", "x")

        self.assertEqual(self.titles("  seat  "), ["seat-live"])
