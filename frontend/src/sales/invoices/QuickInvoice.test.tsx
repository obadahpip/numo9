import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import { CUSTOMER, INVOICE_ID, invoiceHandler, ORG, REVENUE, serveJson } from "./fixtures";
import { QuickInvoice } from "./QuickInvoice";

/** Z-03 — a new invoice inside the Create corner: the editor in small, same defaults and figures. */
const push = vi.fn();
vi.mock("next/navigation", async (original) => ({
  ...(await original<typeof import("next/navigation")>()),
  useRouter: () => ({ push, prefetch: vi.fn() }),
}));

interface Call {
  url: string;
  method: string;
  body: unknown;
}

function setup(extra?: Parameters<typeof invoiceHandler>[1]) {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn(serveJson(invoiceHandler(calls, extra))));
  const onDone = vi.fn();
  const view = renderWithIntl(<QuickInvoice org={ORG} onDone={onDone} />);
  const posts = (end: string) =>
    calls.filter((call) => call.method === "POST" && call.url.endsWith(end));
  return { ...view, onDone, posts, user: userEvent.setup() };
}

async function fill(user: ReturnType<typeof userEvent.setup>) {
  await screen.findByRole("option", { name: "Maple Leaf Supply Ltd." });
  await user.selectOptions(screen.getByLabelText("Customer"), CUSTOMER);
  await user.type(screen.getByLabelText("Description"), "Exterior stain");
  await user.clear(screen.getByLabelText("Quantity"));
  await user.type(screen.getByLabelText("Quantity"), "12");
  await user.type(screen.getByLabelText("Unit price"), "42");
}

beforeEach(() => push.mockClear());
afterEach(() => vi.unstubAllGlobals());

it("adds up as you type, saves the draft with the editor's defaults and opens it", async () => {
  const { container, user, onDone, posts } = setup();
  expect(screen.getByRole("button", { name: "Save draft" })).toBeDisabled();
  await fill(user);
  await waitFor(() => expect(container).toHaveTextContent("$504.00"));
  await expectNoAxeViolations(container);
  await user.click(screen.getByRole("button", { name: "Save draft" }));
  await waitFor(() => expect(push).toHaveBeenCalledWith(`/o/${ORG}/sales/invoices/${INVOICE_ID}`));
  expect(onDone).toHaveBeenCalled();
  expect(posts("/approve")).toHaveLength(0);
  expect(posts("/invoices")[0]?.body).toMatchObject({
    customer: CUSTOMER,
    due_date: null,
    tax_mode: "exclusive",
    lines: [{ description: "Exterior stain", quantity: "12", unit_price: "42", account: REVENUE }],
  });
});

it("Approve posts the draft; refused, it says why and leads to the draft", async () => {
  const { user, posts } = setup((url, method) =>
    method === "POST" && url.endsWith("/approve")
      ? { status: 409, body: { code: "period_locked", detail: "June is locked." } }
      : undefined,
  );
  await fill(user);
  await user.click(screen.getByRole("button", { name: "Approve" }));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Saved as a draft, but not approved: June is locked.");
  expect(screen.getByRole("link", { name: "Open the draft" })).toHaveAttribute(
    "href",
    `/o/${ORG}/sales/invoices/${INVOICE_ID}`,
  );
  expect(posts("/invoices")).toHaveLength(1);
  // The draft exists: saving again would make a second one.
  expect(screen.queryByRole("button", { name: "Save draft" })).toBeNull();
  expect(push).not.toHaveBeenCalled();
});

it("shows the server's reason when the invoice isn't saved", async () => {
  const { user } = setup((url, method) =>
    method === "POST" && url.endsWith("/invoices")
      ? { status: 400, body: { due_date: ["The due date is before the invoice date."] } }
      : undefined,
  );
  await fill(user);
  await user.click(screen.getByRole("button", { name: "Save draft" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "The due date is before the invoice date.",
  );
  expect(screen.getByRole("button", { name: "Save draft" })).toBeEnabled();
});
