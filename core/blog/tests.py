from django.test import TestCase
from django.urls import reverse

from blog.models import Category, Post, Tag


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


class BlogDetailKeywordsTests(TestCase):
    """Keywords (tags) show after the post text, categories stay under the title."""

    def setUp(self):
        self.post = Post.objects.create(
            title="seat-guide", slug="seat-guide",
            content="<p>BODY-TEXT</p>", status=True,
        )
        self.post.category.add(Category.objects.create(name="CAT-NAME"))
        self.post.tags.add(Tag.objects.create(name="TAG-NAME"))

    def page(self):
        response = self.client.get(
            reverse("blog:blog_detail", args=[self.post.slug])
        )
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_tags_come_after_the_text(self):
        html = self.page()
        html = html[html.index("<article"):]  # skip meta tags in <head>
        self.assertLess(html.index("CAT-NAME"), html.index("BODY-TEXT"))
        self.assertLess(html.index("BODY-TEXT"), html.index("TAG-NAME"))

    def test_no_tag_box_without_tags(self):
        self.post.tags.clear()
        self.assertNotIn("blog-detail-article__tags", self.page())
