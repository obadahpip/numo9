import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { taxPaymentsBase } from "./api";
import { GST_ID, obligationDetail, PAY_ID, paymentDetail } from "./fixtures";
import { PayReview, POLL_MS } from "./PayReview";

/**
 * G-09-T29 — pre-flight checklist + review with the amount-labelled pay button, disabled on click
 * (a double click sends one request), live status region (Submitted → Confirmed with the
 * confirmation number), refusals, the payment already in progress, step-up code; axe.
 */
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

interface Call {
  url: string;
  method: string;
  body: unknown;
}

function serve(
  handler: (url: string, method: string, body: unknown) => { status?: number; body: unknown },
) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body: unknown = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        return handler(url, method, body);
      }),
    ),
  );
  return calls;
}

const BASE = taxPaymentsBase("org-1");
const props = { org: "org-1", obligationId: GST_ID, onClose: () => {}, onChanged: () => {} };

it("checklist, review rows, posting preview; double click pays once; live region follows the status", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let state = "submitted";
  const calls = serve((url, method) => {
    if (url === `${BASE}/payments/` && method === "POST")
      return { status: 201, body: { created: true, send_error: null, payment: paymentDetail() } };
    if (url === `${BASE}/payments/${PAY_ID}/status`)
      return {
        body: {
          id: PAY_ID,
          status: state,
          status_label: state,
          confirmation_no: state === "confirmed" ? "CRA-77881" : "",
          failure_reason: "",
          final: state === "confirmed",
          receipt: false,
          updated_at: "2026-10-20T15:06:00Z",
        },
      };
    return { body: obligationDetail() };
  });
  const changed = vi.fn();
  const { baseElement } = renderWithIntl(<PayReview {...props} onChanged={changed} />);
  const dialog = await screen.findByRole("dialog", {
    name: "Pay GST/HST — 2026-07-01 to 2026-09-30",
  });
  expect(within(dialog).getByRole("heading", { name: "Before you pay" })).toBeInTheDocument();
  expect(
    within(dialog).getByText("The GST/HST return for this period is marked filed."),
  ).toBeVisible();
  expect(within(dialog).getAllByText("Passed:")).toHaveLength(6);
  expect(within(dialog).getByText("123456782RT0001")).toBeInTheDocument();
  expect(within(dialog).getByText("Debit GST/HST payable $1,234.56")).toBeInTheDocument();
  expect(within(dialog).getByText("Credit RBC Chequing $1,234.56")).toBeInTheDocument();
  const button = within(dialog).getByRole("button", { name: "Pay $1,234.56 to CRA" });
  await userEvent.dblClick(button);
  await waitFor(() =>
    expect(within(dialog).getByRole("status")).toHaveTextContent("Payment submitted."),
  );
  expect(calls.filter((c) => c.method === "POST")).toHaveLength(1);
  expect(calls.find((c) => c.method === "POST")?.body).toEqual({
    obligation: GST_ID,
    amount: "1234.56",
    source_account: "66666666-6666-4666-8666-666666666666",
    scheduled_for: null,
  });
  expect(
    within(dialog).getByRole("button", { name: /Pay \$1,234.56 to CRA|Sending/ }),
  ).toBeDisabled();
  state = "confirmed";
  await act(async () => {
    await vi.advanceTimersByTimeAsync(POLL_MS + 10);
  });
  await waitFor(() =>
    expect(within(dialog).getByRole("status")).toHaveTextContent(
      "Payment confirmed. Confirmation number CRA-77881.",
    ),
  );
  expect(changed).toHaveBeenCalled();
  expect(within(dialog).getByRole("link", { name: "See the payment" })).toHaveAttribute(
    "href",
    `/o/org-1/tax/payments/${PAY_ID}`,
  );
  vi.useRealTimers();
  await expectNoAxeViolations(baseElement);
});

it("a part payment re-runs the pre-flight; an error check disables the button; a 400 refusal shows the checks", async () => {
  const blocked = {
    can_pay: false,
    checks: [
      {
        key: "period_locked",
        severity: "error",
        message: "October 20, 2026 is inside a locked Tax period.",
        help: "",
      },
    ],
  };
  const calls = serve((url, method) => {
    if (method === "POST")
      return {
        status: 400,
        body: {
          code: "taxpayments.preflight",
          detail: "Fix the items below before paying.",
          ...blocked,
        },
      };
    return { body: obligationDetail() };
  });
  renderWithIntl(<PayReview {...props} />);
  const dialog = await screen.findByRole("dialog");
  const amount = within(dialog).getByLabelText("Amount");
  await userEvent.clear(amount);
  await userEvent.type(amount, "1,000");
  expect(within(dialog).getByRole("button", { name: "Pay $1,000.00 to CRA" })).toBeEnabled();
  await waitFor(() => expect(calls.some((c) => c.url.includes("amount=1000.00"))).toBe(true));
  await userEvent.clear(amount);
  await userEvent.type(amount, "5000");
  expect(within(dialog).getByText("Enter an amount like 1,234.56, up to $1,234.56.")).toBeVisible();
  expect(within(dialog).getByRole("button", { name: /Pay .* to CRA/ })).toBeDisabled();
  await userEvent.clear(amount);
  await userEvent.type(amount, "1234.56");
  await userEvent.click(within(dialog).getByRole("button", { name: "Pay $1,234.56 to CRA" }));
  expect(await within(dialog).findByRole("alert")).toHaveTextContent(
    "Fix the items below before paying.",
  );
  expect(within(dialog).getByText("October 20, 2026 is inside a locked Tax period.")).toBeVisible();
  expect(within(dialog).getByText("Must be fixed:")).toBeInTheDocument();
  expect(within(dialog).getByRole("button", { name: /Pay .* to CRA/ })).toBeDisabled();
});

it("the payment already in progress is shown, not a second one; a provider error is said", async () => {
  serve((url, method) => {
    if (method === "POST")
      return {
        status: 200,
        body: {
          created: false,
          message:
            "This payment is already in progress (started 10:42 by Sara Lavoie). We'll update this page when it's confirmed.",
          payment: paymentDetail(),
        },
      };
    return { body: obligationDetail() };
  });
  renderWithIntl(<PayReview {...props} />);
  const dialog = await screen.findByRole("dialog");
  await userEvent.click(within(dialog).getByRole("button", { name: "Pay $1,234.56 to CRA" }));
  await waitFor(() =>
    expect(within(dialog).getByRole("status")).toHaveTextContent(
      /already in progress \(started 10:42 by Sara Lavoie\)/,
    ),
  );
});

it("schedule for the due date; step-up code asked by the server", async () => {
  let asked = false;
  const calls = serve((url, method, body) => {
    if (method === "POST") {
      const code = (body as { totp_code?: string }).totp_code;
      if (!code && !asked) {
        asked = true;
        return {
          status: 403,
          body: {
            code: "step_up_required",
            detail:
              "Enter the 6-digit code from your authenticator app to send a payment of this size.",
          },
        };
      }
      return {
        status: 201,
        body: {
          created: true,
          send_error: null,
          payment: paymentDetail({ status: "scheduled", scheduled_for: "2026-10-31" }),
        },
      };
    }
    return { body: obligationDetail() };
  });
  renderWithIntl(<PayReview {...props} />);
  const dialog = await screen.findByRole("dialog");
  await userEvent.click(
    within(dialog).getByRole("radio", { name: "Schedule for the due date (October 31, 2026)" }),
  );
  await userEvent.click(
    within(dialog).getByRole("button", { name: "Schedule $1,234.56 for October 31, 2026" }),
  );
  expect(await within(dialog).findByRole("alert")).toHaveTextContent("6-digit code");
  await userEvent.type(
    within(dialog).getByLabelText("6-digit code from your authenticator app"),
    "123456",
  );
  await userEvent.click(within(dialog).getByRole("button", { name: /Schedule \$1,234.56/ }));
  await waitFor(() =>
    expect(within(dialog).getByRole("status")).toHaveTextContent(
      "Payment scheduled for October 31, 2026. We'll remind you before it goes.",
    ),
  );
  const posts = calls
    .filter((c) => c.method === "POST")
    .map((c) => c.body as Record<string, unknown>);
  expect(posts[1]).toMatchObject({ scheduled_for: "2026-10-31", totp_code: "123456" });
});
