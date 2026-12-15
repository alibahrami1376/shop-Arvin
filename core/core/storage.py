"""Static file storage with content-hashed names (styles.3f2a1b9c0d4e.css).

A hashed name changes whenever the file changes, so the browser and nginx
can cache static files for a long time and still get every update.
"""

from django.contrib.staticfiles.storage import (
    ManifestStaticFilesStorage,
    StaticFilesStorage,
)
from django.core.exceptions import SuspiciousFileOperation


class SafeManifestStaticFilesStorage(ManifestStaticFilesStorage):
    """
    Like ManifestStaticFilesStorage, but never breaks a page.

    If collectstatic has not run yet, or a file is missing from the manifest,
    the plain (unhashed) URL is used instead of raising an error.
    """

    manifest_strict = False

    def url_converter(self, name, hashed_files, template=None):
        """Leave a CSS/JS reference as it is when the file it names is missing.

        Vendor files mention source maps and fonts we don't ship; without this,
        one such line stops the whole collectstatic run.
        """
        convert = super().url_converter(name, hashed_files, template)

        def safe_convert(matchobj):
            try:
                return convert(matchobj)
            except ValueError:
                return matchobj.group(0)

        return safe_convert

    def url(self, name, force=False):
        # Some templates write {% static '/svg/x.svg' %}; plain storage ignored
        # the leading slash, the hashed lookup would reject it as unsafe.
        name = (name or "").lstrip("/")
        try:
            return super().url(name, force)
        except (ValueError, SuspiciousFileOperation):
            return StaticFilesStorage.url(self, name)
