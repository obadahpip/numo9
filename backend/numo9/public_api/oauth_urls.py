"""OAuth 2.0 endpoints of the public API (W-01-T06), mounted at ``/oauth/`` — outside ``/api/``
(they are django-oauth-toolkit's form views, not DRF) and outside ``/o/`` (the organisation
prefix of the tenant middleware)."""

from django.urls import path
from oauth2_provider import views as dot

from .oauth import AuthorizeView

app_name = "oauth"

urlpatterns = [
    path("authorize/", AuthorizeView.as_view(), name="authorize"),
    path("token/", dot.TokenView.as_view(), name="token"),
    path("revoke/", dot.RevokeTokenView.as_view(), name="revoke-token"),
    path("introspect/", dot.IntrospectTokenView.as_view(), name="introspect"),
]
