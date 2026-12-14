import json
from unittest.mock import patch

import sentry_sdk
from django.conf import settings
from django.test import Client, TestCase
from sentry_sdk.transport import Transport

from core.sentry import keep_only_url


class MemoryTransport(Transport):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.events = []

    def capture_envelope(self, envelope):
        self.events += [item.get_event() for item in envelope.items if item.get_event()]


class SentryPrivacyTests(TestCase):
    def test_crash_report_has_no_customer_data(self):
        # Built at run time, so quoted source lines cannot contain these values.
        markers = {name: f"{name}-{7 * 6}" for name in ("pass", "query", "cookie")}
        markers["header"] = f"header-{7 * 6}"

        options = {**settings.SENTRY_OPTIONS, "dsn": "https://x@localhost/1"}
        transport = MemoryTransport(options)
        client = Client(raise_request_exception=False)
        client.cookies["cart"] = markers["cookie"]

        def crash(view, request, *args, **kwargs):
            form = dict(request.POST)
            raise RuntimeError(f"crashed with {len(form)} field")

        with sentry_sdk.new_scope() as scope:
            scope.set_client(sentry_sdk.Client(**options, transport=transport))
            with patch("accounts.views.RegisterView.dispatch", crash):
                response = client.post(
                    f"/accounts/register/?secret={markers['query']}",
                    {"password1": markers["pass"]},
                    headers={"X-Bale-Webhook-Secret": markers["header"]},
                )
        self.assertEqual(response.status_code, 500)
        self.assertEqual(len(transport.events), 1)
        report = json.dumps(transport.events[0], default=str)
        self.assertIn("crashed with 1 field", report)
        for value in markers.values():
            self.assertNotIn(value, report)

    def test_only_url_and_method_are_kept(self):
        request = {"url": "https://x/a/", "method": "GET"}
        event = {
            "request": {**request, "query_string": "secret=1", "headers": {"A": "1"}}
        }
        self.assertEqual(keep_only_url(event, {})["request"], request)
        self.assertEqual(keep_only_url({"message": "m"}, {}), {"message": "m"})
