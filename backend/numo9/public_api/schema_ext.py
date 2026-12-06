"""drf-spectacular extensions of the public API (W-01-T12): the security schemes of the public
document — ``bearer`` (API keys) and ``oauth2`` (OAuth 2.0 flows with the scope catalogue)."""

from __future__ import annotations

from typing import Any

from drf_spectacular.extensions import OpenApiAuthenticationExtension


class ApiKeyScheme(OpenApiAuthenticationExtension):  # type: ignore[no-untyped-call]
    target_class = "numo9.public_api.auth.ApiKeyAuthentication"
    name = "bearer"

    def get_security_definition(self, auto_schema: Any) -> dict[str, Any]:
        return {
            "type": "http",
            "scheme": "bearer",
            "description": "An API key (n9_live_… / n9_test_…) or an OAuth 2.0 access token",
        }


class OAuthScheme(OpenApiAuthenticationExtension):  # type: ignore[no-untyped-call]
    target_class = "numo9.public_api.oauth.OAuthTokenAuthentication"
    name = "oauth2"

    def get_security_definition(self, auto_schema: Any) -> dict[str, Any]:
        from .scopes import SCOPES

        scopes = {name: str(scope.description) for name, scope in SCOPES.items()}
        return {
            "type": "oauth2",
            "description": "OAuth 2.0: authorisation code with PKCE (S256) for apps acting for a "
            "person; client credentials for the organisation's own servers.",
            "flows": {
                "authorizationCode": {
                    "authorizationUrl": "/oauth/authorize/",
                    "tokenUrl": "/oauth/token/",
                    "refreshUrl": "/oauth/token/",
                    "scopes": scopes,
                },
                "clientCredentials": {"tokenUrl": "/oauth/token/", "scopes": scopes},
            },
        }
