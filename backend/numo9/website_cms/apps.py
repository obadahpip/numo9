from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class WebsiteCmsConfig(AppConfig):
    """Website CMS (Q-03): pages with typed blocks, revisions, blog, FAQ and media library of the
    public Numo9 website — platform data edited in the Django admin, read through the public
    content API."""

    name = "numo9.website_cms"
    label = "website_cms"
    verbose_name = _("Website CMS")

    def ready(self) -> None:
        from numo9.audit.query import register_scope

        from . import cache, media, public, revalidation
        from .audit import CMS_AUDIT_TYPES

        cache.connect()  # public API answers go stale when content changes (Q-03-T07)
        revalidation.connect()  # the website drops its cached copy on publish (Q-03-T09)
        if media.url_entry not in public.MEDIA_URL_BUILDERS:
            public.MEDIA_URL_BUILDERS.append(media.url_entry)  # image addresses (Q-03-T10)
        register_scope("cms", CMS_AUDIT_TYPES)  # ?scope=cms in the audit viewer (Q-03-T11)
