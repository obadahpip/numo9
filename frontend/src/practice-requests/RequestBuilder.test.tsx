import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { ORG, ORGANISATIONS, PRACTICE, REQUEST, TEMPLATES, detail, json } from "./fixtures";
import { moved, RequestBuilder } from "./RequestBuilder";

/**
 * O-03-T09 — the request builder (wireframe o03-620). Acceptance ("matches Figma" — the frame):
 * template picker fills the items, items reorder by drag and by ↑ / ↓ (announced), own due dates,
 * preview as the client (mobile / desktop), save draft / send with the items in order; a client
 * without an owner is told to invite the owner first. Playwright not executed (see commit).
 */

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

function mockApi(answers: Record<string, () => Response>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    if (url.includes("/auth/csrf")) return json({ csrfToken: "t" });
    if (url.includes("document-request-templates"))
      return json({ templates: TEMPLATES, organisations: ORGANISATIONS });
    const answer = answers[`${method} ${url.replace(/\?.*$/, "")}`];
    return answer ? answer() : json({ detail: "unexpected" }, 500);
  });
}

afterEach(() => {
  vi.restoreAllMocks();
  push.mockClear();
});

it("moves items", () => {
  expect(moved(["a", "b", "c"], 0, 2)).toEqual(["b", "c", "a"]);
  expect(moved(["a", "b"], 0, -1)).toEqual(["a", "b"]);
});

it(
  "builds from a template, reorders, previews and sends the items in order",
  { timeout: 30_000 },
  async () => {
    const fetch = mockApi({
      "POST /api/v1/practice/document-requests": () => json(detail(), 201),
    });
    const user = userEvent.setup();
    const { container } = renderWithIntl(<RequestBuilder practice={PRACTICE} />);
    await screen.findByRole("heading", { level: 1, name: "New document request" });
    await user.selectOptions(screen.getByLabelText("Client"), ORG);
    await user.type(screen.getByLabelText("Tax year"), "2026");
    await user.selectOptions(screen.getByLabelText("Template"), "t-gst");
    expect(screen.getByLabelText("Title")).toHaveValue("GST/HST quarter 2026");
    const inputs = () =>
      screen
        .getAllByRole("textbox", { name: /^Item \d$/ })
        .map((i) => (i as HTMLInputElement).value);
    expect(inputs()).toEqual([
      "Bank and credit card statements for the quarter",
      "Sales invoices or a sales summary for the quarter",
      "Notes on unusual sales or purchases (exports, exempt sales)",
    ]);
    expect(screen.getByLabelText("Due date of item 1")).not.toHaveValue(""); // today + 5 days

    // Preview as the client: the same items, read-only, at phone width by default.
    const preview = screen.getByRole("complementary", { name: "Preview as the client" });
    expect(preview).toHaveAttribute("data-preview", "mobile");
    expect(within(preview).getAllByRole("heading", { level: 3 })).toHaveLength(3);
    await user.click(within(preview).getByRole("button", { name: "Desktop" }));
    expect(preview).toHaveAttribute("data-preview", "desktop");
    await expectNoAxeViolations(container);

    // Keyboard reorder, announced.
    await user.click(
      screen.getByRole("button", {
        name: "Move “Notes on unusual sales or purchases (exports, exempt sales)” up",
      }),
    );
    expect(screen.getByRole("status")).toHaveTextContent(
      "“Notes on unusual sales or purchases (exports, exempt sales)” moved to position 2.",
    );
    // Drag the first row onto the last.
    const rows = container.querySelectorAll("[data-item]");
    const handle = within(rows[0] as HTMLElement).getByRole("button", { name: /^Drag/ });
    fireEvent.dragStart(handle);
    fireEvent.dragOver(rows[2] as HTMLElement);
    fireEvent.drop(rows[2] as HTMLElement);
    expect(inputs()).toEqual([
      "Notes on unusual sales or purchases (exports, exempt sales)",
      "Sales invoices or a sales summary for the quarter",
      "Bank and credit card statements for the quarter",
    ]);
    await user.click(screen.getByRole("button", { name: "Add an item" }));
    await user.type(screen.getByRole("textbox", { name: "Item 4" }), "Payroll summary");
    await user.click(screen.getByRole("button", { name: "Send to client" }));
    await waitFor(() =>
      expect(push).toHaveBeenCalledWith(`/p/${PRACTICE}/document-requests/${REQUEST}`),
    );
    const sent = fetch.mock.calls.find(
      ([url, init]) => String(url).endsWith("/document-requests") && init?.method === "POST",
    );
    expect(sent).toBeDefined();
    const body = JSON.parse(String(sent?.[1]?.body));
    expect(body).toMatchObject({
      practice: PRACTICE,
      organisation: ORG,
      template: "t-gst",
      tax_year: 2026,
      send: true,
    });
    expect(body.items.map((i: { label: string }) => i.label)).toEqual([
      "Notes on unusual sales or purchases (exports, exempt sales)",
      "Sales invoices or a sales summary for the quarter",
      "Bank and credit card statements for the quarter",
      "Payroll summary",
    ]);
    expect(body.items[0]).toMatchObject({
      required: false,
      label_fr: expect.stringContaining("Notes"),
    });
  },
);

it(
  "saves a draft, and a client without an owner is told to invite one",
  { timeout: 30_000 },
  async () => {
    mockApi({
      "POST /api/v1/practice/document-requests": () =>
        json({ ...detail({ status: "draft", status_label: "Draft" }) }, 201),
      [`PATCH /api/v1/practice/document-requests/${REQUEST}`]: () =>
        json({ ...detail({ status: "draft" }) }),
      [`POST /api/v1/practice/document-requests/${REQUEST}/send`]: () =>
        json(
          {
            detail:
              "Érable Bakery Inc. has no owner to answer the request yet: invite the owner first.",
            code: "practice.request.no_owner",
            invite: "/o/e7ab1e00-1111-4222-8333-444455556666/settings/users",
          },
          409,
        ),
    });
    const user = userEvent.setup();
    renderWithIntl(<RequestBuilder practice={PRACTICE} />);
    await screen.findByRole("heading", { level: 1, name: "New document request" });
    expect(screen.getByRole("button", { name: "Save draft" })).toBeDisabled();
    await user.selectOptions(screen.getByLabelText("Client"), ORGANISATIONS[1]!.id);
    expect(
      screen.getByText(/Érable Bakery Inc. has no owner to answer the request yet/),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Add an item" }));
    await user.type(screen.getByRole("textbox", { name: "Item 1" }), "Bank statements");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    expect(await screen.findByText("Draft saved.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Send to client" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("invite the owner first");
    expect(within(alert).getByRole("link", { name: "Invite the owner" })).toHaveAttribute(
      "href",
      "/o/e7ab1e00-1111-4222-8333-444455556666/settings/users",
    );
    expect(push).not.toHaveBeenCalled();
  },
);
