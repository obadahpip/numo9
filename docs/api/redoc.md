# Public API v1 — interactive reference

The complete OpenAPI 3.1 document of the public API, rendered with Redoc: every operation with
its parameters, request and response schemas, error examples and the webhook payloads. The same
document is served by every Numo9 installation at `GET /api/public/v1/openapi.json` and can be
downloaded here: [openapi-public-v1.json](openapi-public-v1.json). Scopes, feature keys, rate
limits and idempotency rules are summarised in the [reference](reference.md).

!!! note "Generated, never edited"
    The document is generated from the code (`python manage.py public_api_schema --out
    docs/api/openapi-public-v1.json`); `tests/test_public_api_openapi.py` fails when the
    committed copy differs from the code, and the contract tests (`tests/test_public_api_contract*.py`)
    run against it.

<div id="redoc-container"></div>
<script src="https://cdn.jsdelivr.net/npm/redoc@2.5.4/bundles/redoc.standalone.js"
        integrity="sha384-w447zOpYfw/1Tv/5AK9NfHTlQIqE3RVR6KY62jCyy9zNDgO64cMwGGP1Fj0zJVf5" crossorigin="anonymous"></script>
<script>
  Redoc.init("../openapi-public-v1.json", {
    hideDownloadButton: false,
    expandResponses: "200,201",
    scrollYOffset: 64,
    theme: { colors: { primary: { main: "#111111" } }, typography: { fontFamily: "Roboto, sans-serif" } }
  }, document.getElementById("redoc-container"));
</script>
