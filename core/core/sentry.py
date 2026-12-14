"""Keep customer data and secrets out of Sentry error reports."""


def keep_only_url(event, hint):
    """Drop query strings and headers: they can hold tokens and webhook secrets."""
    request = event.get("request")
    if request:
        event["request"] = {
            key: request[key] for key in ("url", "method") if key in request
        }
    return event
