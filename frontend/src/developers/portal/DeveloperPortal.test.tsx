import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { DeveloperPortal } from "./DeveloperPortal";

/**
 * W-01-T32 — the developer portal: quick starts in curl / Python / JavaScript, the
 * authentication and webhooks guides (signature verification snippets), the reference rendered
 * from the served OpenAPI document (operations by tag and the webhook events), changelog and
 * deprecation policy; navigation marks the current page.
 */
const DOC = {
  openapi: "3.1.0",
  paths: {
    "/api/public/v1/invoices": {
      get: {
        operationId: "invoices_list",
        summary: "Invoices",
        description: "Invoices. Keyset-paginated.",
        tags: ["Invoices"],
        parameters: [{ name: "cursor" }, { name: "limit" }],
        responses: { "200": {}, "401": {} },
      },
    },
  },
  webhooks: {
    "invoice.revised": { post: { description: "A posted invoice was changed." } },
  },
};

afterEach(() => vi.unstubAllGlobals());

describe("DeveloperPortal (W-01-T32)", () => {
  it("quick start with curl, Python and JavaScript tabs", async () => {
    const user = userEvent.setup();
    const { container } = renderWithIntl(<DeveloperPortal page="overview" />);
    expect(
      screen.getByRole("heading", { level: 1, name: "Build on your books" }),
    ).toBeInTheDocument();
    expect(container.querySelector("[data-code]")?.textContent).toContain(
      "curl https://app.numo9.ca/api/public/v1/organisation",
    );
    await user.click(screen.getByRole("tab", { name: "Python" }));
    expect(screen.getByText(/next_cursor/, { selector: "code" })).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "JavaScript" }));
    expect(screen.getByText(/Idempotency-Key/, { selector: "code" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Developer documentation" });
    expect(within(nav).getByRole("link", { name: "Quick start" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    await expectNoAxeViolations(container);
  });

  it("webhooks guide with verification snippets", async () => {
    const user = userEvent.setup();
    renderWithIntl(<DeveloperPortal page="webhooks" />);
    expect(screen.getByText(/compare_digest/, { selector: "code" })).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "JavaScript" }));
    expect(screen.getByText(/timingSafeEqual/, { selector: "code" })).toBeInTheDocument();
    expect(screen.getByText("tax_payment.confirmed")).toBeInTheDocument();
  });

  it("reference rendered from the OpenAPI document", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        async () =>
          new Response(JSON.stringify(DOC), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
      ),
    );
    const { container } = renderWithIntl(<DeveloperPortal page="reference" />);
    expect(await screen.findByRole("heading", { name: "Invoices" })).toBeInTheDocument();
    expect(container.querySelector('[data-operation="invoices_list"]')?.textContent).toContain(
      "/api/public/v1/invoices",
    );
    expect(screen.getByText("Parameters: cursor, limit")).toBeInTheDocument();
    expect(container.querySelector('[data-webhook="invoice.revised"]')).not.toBeNull();
  });

  it("reference failure offers a retry", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("{}", { status: 500 })),
    );
    renderWithIntl(<DeveloperPortal page="reference" />);
    expect(await screen.findByText("The reference couldn't be loaded")).toBeInTheDocument();
  });

  it("authentication and changelog pages", () => {
    const { unmount } = renderWithIntl(<DeveloperPortal page="authentication" />);
    expect(
      screen.getByText(/code_challenge_method=S256/, { selector: "code" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/product_not_in_package/, { selector: "code" })).toBeInTheDocument();
    unmount();
    renderWithIntl(<DeveloperPortal page="changelog" />);
    expect(screen.getByText(/Sunset:/, { selector: "code" })).toBeInTheDocument();
    expect(screen.getByText(/12 months/)).toBeInTheDocument();
  });
});
