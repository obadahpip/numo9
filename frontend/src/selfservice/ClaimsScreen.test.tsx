import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { CLAIM_ID, categoriesFixture, claimFixture } from "@/purchases/expenses/fixtures";
import { IntlWrapper, renderWithIntl } from "@/test/intl";
import { entryPage, options } from "@/timesheets/fixtures";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import frCA from "../../messages/fr-CA.json";
import { ClaimFormScreen, ClaimsScreen, TimesheetScreen } from "./ClaimsScreen";
import { me, meFr, ORG } from "./fixtures";

vi.mock("@/files/upload", async (actual) => ({
  ...(await actual<typeof import("@/files/upload")>()),
  sendToBucket: vi.fn(async () => 204),
}));

/**
 * M-06-T10 — claims and time in employee scope with the E-04 / J-02 components: your claims
 * (status chips, Edit on drafts and rejected ones only, Snap a receipt first); the E-04 claim form
 * reused: a claim submitted WITH A RECEIPT PHOTO (camera input → A-06 upload → the receipt on the
 * line → saved → submitted → back to your claims — the acceptance); the J-02 week grid without the
 * person picker even for someone who manages time; axe; French.
 */
afterEach(() => vi.unstubAllGlobals());

const ROWS = [
  { id: "c1", number: "EXP-0042", title: "Client visit Kingston", status: "submitted" },
  { id: "c2", number: "", title: "Parking", status: "draft" },
  { id: "c3", number: "EXP-0036", title: "Conference", status: "rejected" },
  { id: "c4", number: "EXP-0039", title: "Office supplies", status: "approved" },
].map((row) => ({
  ...row,
  status_label: row.status,
  claimant: { id: "u1", name: "Maya Chen" },
  total: "18.00",
  url: "",
}));

type Call = { url: string; method: string; body: unknown };

function serve(who = me()): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : null });
        if (url.endsWith(`/api/v1/o/${ORG}/me`)) return { body: who };
        if (url.endsWith("/me/claims"))
          return { body: { counts: { draft: 1, submitted: 1 }, results: ROWS } };
        if (url.endsWith("/expense-claims/categories")) return { body: categoriesFixture() };
        if (url.endsWith("/expense-claims/receipts") && method === "POST")
          return {
            status: 201,
            body: {
              document: { id: "doc-1", name: "receipt.jpg" },
              upload: { url: "https://bucket.example/", fields: { key: "k" } },
            },
          };
        if (url.endsWith("/receipts/doc-1/finalize"))
          return { body: { id: "doc-1", name: "receipt.jpg", duplicate: false } };
        if (url.endsWith("/expense-claims") && method === "POST")
          return { status: 201, body: claimFixture({ status: "draft", number: "" }) };
        if (url.endsWith(`/expense-claims/${CLAIM_ID}/submit`)) return { body: claimFixture() };
        if (url.includes("/time-entries/options")) return { body: options };
        if (url.includes("/time-entries"))
          return { body: entryPage([], { can_manage: true, can_view_all: true }) };
        return { status: 404, body: {} };
      }),
    ),
  );
  return calls;
}

describe("Self-service claims and time", () => {
  it("lists your claims with chips, Snap a receipt first, Edit only where allowed", async () => {
    serve();
    const { container } = renderWithIntl(<ClaimsScreen org={ORG} />);
    expect(await screen.findByText("EXP-0042 · Client visit Kingston")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Snap a receipt/ })).toHaveAttribute(
      "href",
      `/o/${ORG}/me/claims/new`,
    );
    const edits = screen.getAllByRole("link", { name: "Edit" }).map((a) => a.getAttribute("href"));
    expect(edits).toEqual([`/o/${ORG}/me/claims/c2/edit`, `/o/${ORG}/me/claims/c3/edit`]);
    const rejected = container.querySelector("[data-claim='rejected']") as HTMLElement;
    expect(within(rejected).getByText(/Rejected/)).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("submits a claim with a receipt photo through the E-04 form, back to your claims", async () => {
    const calls = serve();
    const navigate = vi.fn();
    const user = userEvent.setup();
    renderWithIntl(<ClaimFormScreen org={ORG} navigate={navigate} />);
    await user.type(await screen.findByLabelText("What is this claim for?"), "Client visit");
    await user.type(screen.getByLabelText("Merchant"), "Bistro 21");
    await user.type(screen.getByLabelText("Amount paid (tax included)"), "56.50");
    await user.click(screen.getByRole("button", { name: "Meals and entertainment" }));
    const camera = screen.getByLabelText("Take a photo or choose a file");
    expect(camera).toHaveAttribute("capture", "environment");
    const photo = new File(["jpeg"], "receipt.jpg", { type: "image/jpeg" });
    fireEvent.change(camera, { target: { files: [photo] } });
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/finalize"))).toBe(true));
    await user.click(screen.getByRole("button", { name: "Submit for approval" }));
    await waitFor(() => expect(navigate).toHaveBeenCalledWith(`/o/${ORG}/me/claims`));
    const created = calls.find((c) => c.method === "POST" && c.url.endsWith("/expense-claims"));
    expect(created?.body).toMatchObject({
      title: "Client visit",
      lines: [{ kind: "receipt", merchant: "Bistro 21", amount: "56.50", receipt: "doc-1" }],
    });
    expect(created?.body).not.toHaveProperty("claimant"); // always the signed-in person
    expect(calls.some((c) => c.url.endsWith(`/expense-claims/${CLAIM_ID}/submit`))).toBe(true);
  });

  it("shows your own week without the person picker", async () => {
    serve();
    renderWithIntl(<TimesheetScreen org={ORG} initialWeek="2026-11-23" />);
    expect(await screen.findByRole("heading", { name: "Timesheet" })).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText(/Loading/)).toBeNull());
    expect(screen.queryByLabelText("Person")).toBeNull();
  });

  it("reads in French", async () => {
    serve(meFr());
    renderWithIntl(
      <IntlWrapper locale="fr-CA" messages={frCA}>
        <ClaimsScreen org={ORG} />
      </IntlWrapper>,
    );
    expect(await screen.findByRole("link", { name: /Photographier un reçu/ })).toBeInTheDocument();
  });
});
