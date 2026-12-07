import { fireEvent, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";

import { resetMyOrganisations } from "@/org/myOrganisations";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { json, ORG, ORGS, session } from "./fixtures";
import { PortalFrame } from "./PortalFrame";

/**
 * O-05-T16 — "view as client": practice staff who open a client's portal get the offer on the
 * not-found page; once started the read-only notice (practice, audited) with Exit is shown.
 * Writes blocked and audit entries: backend tests/test_portal_view_as.py.
 */

vi.mock("next/navigation", () => ({
  usePathname: () => `/portal/${ORG}/home`,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

const SESSION = `/api/v1/o/${ORG}/portal/session`;
const VIEW_AS = `/api/v1/o/${ORG}/portal/view-as`;
const VIEWING = session({
  person: { id: "s", name: "Sam Patel", role: null, role_label: null },
  view_as: { practice: "Lakeview CPA", read_only: true },
});

afterEach(() => {
  vi.restoreAllMocks();
  resetMyOrganisations();
});

it("offers the client view to the organisation's accountant, then shows the notice", async () => {
  let started = false;
  const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    if (url.includes("/auth/csrf")) return json({ csrfToken: "tok" });
    if (url === SESSION) return started ? json(VIEWING) : json({ detail: "Not found." }, 404);
    if (url === "/api/v1/me/organisations") {
      return json([
        {
          id: ORG,
          name: "Maple & Pine Supply Co.",
          status: "active",
          time_zone: "America/Toronto",
          membership: null,
          via_practices: [
            {
              practice_id: "lk",
              practice_name: "Lakeview CPA",
              practice_role: "accountant",
              assignment_role: "full_service",
              assigned_staff: true,
            },
          ],
        },
      ]);
    }
    if (url === VIEW_AS && method === "POST") {
      started = true;
      return json(VIEWING);
    }
    if (url === "/api/v1/me/portal-organisations") return json(ORGS);
    return json({}, 500);
  });
  const { container } = renderWithIntl(
    <PortalFrame org={ORG}>
      <h1>Client home</h1>
    </PortalFrame>,
  );
  await screen.findByRole("heading", { name: "We can't find that portal" });
  fireEvent.click(await screen.findByRole("button", { name: "View as the client" }));
  await screen.findByRole("heading", { name: "Client home" });
  expect(
    screen.getByText(
      "Viewing as the client — read-only (Lakeview CPA). Changes are blocked and this view is recorded in the audit log.",
    ),
  ).toBeVisible();
  expect(screen.queryByRole("link", { name: "Open the full app" })).toBeNull();
  expect(spy).toHaveBeenCalledWith(VIEW_AS, expect.objectContaining({ method: "POST" }));
  await expectNoAxeViolations(container);
});

it("Exit ends the client view", async () => {
  const assign = vi.fn();
  vi.stubGlobal("location", { ...window.location, assign });
  const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.includes("/auth/csrf")) return json({ csrfToken: "tok" });
    if (url === SESSION) return json(VIEWING);
    if (url === VIEW_AS && init?.method === "DELETE") return new Response(null, { status: 204 });
    if (url === "/api/v1/me/portal-organisations") return json([]);
    return json({}, 500);
  });
  renderWithIntl(
    <PortalFrame org={ORG}>
      <h1>Client home</h1>
    </PortalFrame>,
  );
  fireEvent.click(await screen.findByRole("button", { name: "Exit the client view" }));
  await waitFor(() => expect(assign).toHaveBeenCalledWith(`/o/${ORG}/home`));
  expect(spy).toHaveBeenCalledWith(VIEW_AS, expect.objectContaining({ method: "DELETE" }));
  vi.unstubAllGlobals();
});
