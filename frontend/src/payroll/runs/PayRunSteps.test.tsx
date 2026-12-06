import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { eftSummary } from "../eft/fixtures";
import { approvedRun, postedRun, RUN_ID, submittedRun } from "./fixtures";
import { PayRunWizardScreen } from "./PayRunWizardScreen";
import { runUrl, stepOf } from "./runApi";

/**
 * N-02-T18 — wizard steps 4–5: the limit indicator (within, over → sent to the next approver,
 * preparer blocked), the typed confirmation, the result card with the journal link and the
 * not-yet-available register / EFT / stubs, Post off after posting, refusals as worded by the
 * API, the summary rail and the stepper.
 */
afterEach(() => vi.unstubAllGlobals());

interface Call {
  url: string;
  method: string;
  body: unknown;
}

function serve(handler: (url: string, method: string) => { status?: number; body: unknown }) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : undefined });
        return handler(url, method);
      }),
    ),
  );
  return calls;
}

const BASE = runUrl("org-1", RUN_ID);

it("over the limit: names the next approver, sends the run on and shows it", async () => {
  let routed = false;
  const calls = serve((url, method) => {
    if (method === "POST" && url === `${BASE}/approve`) {
      routed = true;
      return {
        status: 403,
        body: {
          code: "approval.limit_exceeded",
          detail: "You can approve pay runs up to $20,000.00 …",
          limit: "20000.00",
          amount: "24850.12",
          approvers: [{ id: "u-omar", name: "Omar Haddad", limit: "50000.00" }],
          routed: true,
        },
      };
    }
    return {
      body: submittedRun(
        routed
          ? {
              history: [
                ...submittedRun().history,
                {
                  action: "routed",
                  label: "Sent to the next approver",
                  by: "Sam Patel",
                  at: "2026-12-07T16:00:00+00:00",
                  amount: "24850.12",
                  limit: "20000.00",
                  approvers: [],
                  reason: "",
                },
              ],
            }
          : {},
      ),
    };
  });
  const { container } = renderWithIntl(<PayRunWizardScreen org="org-1" id={RUN_ID} />);
  expect(
    await screen.findByRole("heading", {
      name: "Pay run 2026-25 · November 22, 2026 – December 5, 2026",
    }),
  ).toBeInTheDocument();
  expect(screen.getByText(/Step 4 of 5: Approve/)).toBeInTheDocument();
  const step = screen.getByRole("navigation", { name: "Pay run steps" });
  expect(within(step).getByText("Review (done)")).toBeInTheDocument();
  expect(step.querySelector('[aria-current="step"]')).toHaveTextContent("Approve");
  expect(
    screen.getByText(
      "You can approve pay runs up to $20,000.00. This run ($24,850.12) will be sent to Omar Haddad for approval.",
      { exact: false },
    ),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("meter", { name: "Approval amount compared with your limit" }),
  ).toHaveAttribute("aria-valuenow", "100");
  // summary rail
  const rail = container.querySelector("[data-summary-rail]") as HTMLElement;
  expect(within(rail).getByText("$22,940.00")).toBeInTheDocument();
  expect(within(rail).getByText("$17,195.16")).toBeInTheDocument();
  expect(within(rail).getAllByText("$24,850.12")).toHaveLength(2); // cash needed, approval amount
  await expectNoAxeViolations(container);

  await userEvent.click(screen.getByRole("button", { name: "Send to Omar Haddad" }));
  expect(
    await screen.findByText("Sent to Omar Haddad for approval. They have been notified."),
  ).toBeInTheDocument();
  await waitFor(() =>
    expect(screen.getByText(/Sent to the next approver by Sam Patel/)).toBeVisible(),
  );
  expect(calls.filter((c) => c.method === "POST").map((c) => c.url)).toEqual([`${BASE}/approve`]);
});

it("within the limit approves; the preparer and people without the permission can't", async () => {
  serve((url, method) =>
    method === "POST"
      ? { body: approvedRun() }
      : {
          body: submittedRun({
            approval: { ...submittedRun().approval, limit: "50000.00", within_limit: true },
          }),
        },
  );
  renderWithIntl(<PayRunWizardScreen org="org-1" id={RUN_ID} />);
  expect(
    await screen.findByText(
      "Within your limit: you can approve pay runs up to $50,000.00. This run is $24,850.12.",
      { exact: false },
    ),
  ).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Approve run" }));
  expect(await screen.findByText(/Step 5 of 5: Post & pay/)).toBeInTheDocument();
});

it("blocks the preparer with the reason", async () => {
  serve(() => ({
    body: submittedRun({
      approval: {
        ...submittedRun().approval,
        limit: "30000.00",
        within_limit: true,
        is_preparer: true,
      },
    }),
  }));
  renderWithIntl(<PayRunWizardScreen org="org-1" id={RUN_ID} />);
  const button = await screen.findByRole("button", { name: "Approve run" });
  expect(button).toBeDisabled();
  expect(button).toHaveAccessibleDescription(
    "You created or submitted this pay run, so someone else has to approve it.",
  );
});

it("posts after the typed confirmation, once, and shows the result card", async () => {
  let posted = false;
  const calls = serve((url, method) => {
    if (method === "POST" && url === `${BASE}/post`) {
      posted = true;
      return { body: postedRun() };
    }
    if (url.includes("/eft-file")) return { body: eftSummary() };
    return { body: posted ? postedRun() : approvedRun() };
  });
  const { container } = renderWithIntl(<PayRunWizardScreen org="org-1" id={RUN_ID} />);
  await userEvent.click(await screen.findByRole("button", { name: "Post run…" }));
  const dialog = await screen.findByRole("dialog", { name: "Post pay run 2026-25?" });
  expect(dialog).toHaveTextContent("$24,850.12");
  expect(dialog).toHaveTextContent("November 22, 2026 – December 5, 2026");
  const confirm = within(dialog).getByRole("button", { name: "Post $24,850.12" });
  expect(confirm).toBeDisabled();
  const field = within(dialog).getByLabelText("Type the run number to confirm: 2026-25");
  await userEvent.type(field, "2026-2");
  expect(confirm).toBeDisabled();
  await userEvent.type(field, "5");
  expect(confirm).toBeEnabled();
  await userEvent.click(confirm);
  const card = await waitFor(() => {
    const found = container.querySelector("[data-result-card]");
    expect(found).not.toBeNull();
    return found as HTMLElement;
  });
  expect(within(card).getByRole("link", { name: "Payroll journal 1482" })).toHaveAttribute(
    "href",
    "/o/org-1/accounting/journals/j-1482",
  );
  // N-05-T09: the payroll register and the pay stubs are links once posted.
  expect(within(card).getByRole("link", { name: /Payroll register/ })).toHaveAttribute(
    "href",
    "/o/org-1/payroll/register?run=2026-25",
  );
  expect(within(card).getByRole("link", { name: /Pay stubs/ })).toHaveAttribute(
    "href",
    `/o/org-1/payroll/runs/${RUN_ID}/stubs`,
  );
  // N-06-T10: the direct-deposit file panel replaces the disabled link.
  expect(
    await within(card).findByRole("heading", { name: "Download direct-deposit file" }),
  ).toBeInTheDocument();
  expect(within(card).queryByText(/comes with N-06/)).toBeNull();
  expect(within(card).queryByText(/comes with N-05/)).toBeNull();
  expect(within(card).getByRole("button", { name: "Post run…" })).toBeDisabled();
  const postCalls = calls.filter((c) => c.method === "POST");
  expect(postCalls).toHaveLength(1);
  expect(postCalls[0]?.body).toMatchObject({ confirmation: "2026-25" });
  expect(String((postCalls[0]?.body as { idempotency_key: string }).idempotency_key)).toMatch(
    /^post-/,
  );
  await expectNoAxeViolations(container);
});

it("shows a refusal as the API words it", async () => {
  serve((url, method) =>
    method === "POST"
      ? {
          status: 409,
          body: {
            code: "lock.violation",
            detail:
              "This pay run can't be posted because the Payroll lock date is 2026-12-11. Ask an adviser to move the lock date or change the pay date.",
          },
        }
      : { body: approvedRun() },
  );
  renderWithIntl(<PayRunWizardScreen org="org-1" id={RUN_ID} />);
  await userEvent.click(await screen.findByRole("button", { name: "Post run…" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.type(within(dialog).getByRole("textbox"), "2026-25");
  await userEvent.click(within(dialog).getByRole("button", { name: "Post $24,850.12" }));
  expect(await within(dialog).findByRole("alert")).toHaveTextContent(
    "Payroll lock date is 2026-12-11",
  );
});

it("maps statuses to steps", () => {
  expect(
    ["draft", "calculated", "submitted", "approved", "posted"].map((s) => stepOf(s as never)),
  ).toEqual([1, 3, 4, 5, 5]);
});
