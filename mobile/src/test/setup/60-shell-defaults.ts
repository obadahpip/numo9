// Y-02-T45 / T46: the shell now reads, on every signed-in screen, the organisation's entitlements
// (read-only / grace / demo banner, write guard) and the member's permissions (limited roles' tabs).
// A test that doesn't care answers them here with 404 — "unknown": no banner, every write allowed,
// tabs from the membership role (exactly what the app does while they load or fail). These
// handlers are added before each test, so any handler a test adds (server.use) wins.
import { apiUrl, http, HttpResponse, server } from "../msw";

const unknown = () =>
  HttpResponse.json({ detail: "Not found.", code: "not_found" }, { status: 404 });

beforeEach(() => {
  server.use(
    http.get(apiUrl("/api/v1/o/:org/entitlements"), unknown),
    http.get(apiUrl("/api/v1/o/:org/my-permissions"), unknown),
  );
});

