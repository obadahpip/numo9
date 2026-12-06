"""Routes of the public API, mounted at ``/api/public/v1/`` (namespace ``public_api``)."""

from django.urls import path, re_path

from . import views

app_name = "public_api"

urlpatterns = [
    path("", views.ApiRootView.as_view(), name="root"),
    path("credential", views.CredentialView.as_view(), name="credential"),
    # Last: every other path under the prefix answers the problem+json 404.
    re_path(r"^(?P<rest>.*)$", views.NotFoundView.as_view(), name="not-found"),
]
