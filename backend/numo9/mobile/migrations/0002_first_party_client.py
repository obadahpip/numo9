"""The native app's first-party OAuth client (Y-01-T14): ``numo9-mobile``, a public client (no
secret) of django-oauth-toolkit with the password grant (its own sign-in screen) and refresh
tokens; see ``numo9.mobile.oauth``. The client id is ``settings.NUMO9_MOBILE_OAUTH_CLIENT_ID``.
"""

from typing import Any

from django.conf import settings
from django.db import migrations

NAME = "Numo9 mobile app"


def create_client(apps: Any, schema_editor: Any) -> None:
    Application = apps.get_model("oauth2_provider", "Application")
    client_id = getattr(settings, "NUMO9_MOBILE_OAUTH_CLIENT_ID", "numo9-mobile")
    Application.objects.get_or_create(
        client_id=client_id,
        defaults={
            "name": NAME,
            "client_type": "public",
            "authorization_grant_type": "password",
            "client_secret": "",
            "hash_client_secret": False,
            "redirect_uris": "",
            "skip_authorization": True,
            "algorithm": "",
        },
    )


def remove_client(apps: Any, schema_editor: Any) -> None:
    Application = apps.get_model("oauth2_provider", "Application")
    client_id = getattr(settings, "NUMO9_MOBILE_OAUTH_CLIENT_ID", "numo9-mobile")
    Application.objects.filter(client_id=client_id, name=NAME).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("mobile", "0001_mobile_device"),
        ("oauth2_provider", "0022_refreshtoken_token_family_index"),
    ]

    operations = [migrations.RunPython(create_client, remove_client)]
