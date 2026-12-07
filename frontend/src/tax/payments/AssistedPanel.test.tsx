import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { taxPaymentsBase } from "./api";
import { AssistedPanel } from "./AssistedPanel";
import { BANK_ID, GST_ID, obligationDetail, PAY_ID, paymentDetail } from "./fixtures";

/**
 * G-09-T30 — assisted route panel: copy buttons, deep link in a new tab, "I've paid — record it"
 * (date, confirmation number, account) with the duplicate confirmation; axe.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(
  handler: (url: string, method: string, body: unknown) => { status?: number; body: unknown },
) {
  const posts: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body: unknown = init?.body ? JSON.parse(String(init.body)) : undefined;
        if (method === "POST") posts.push(body);
        return handler(url, method, body);
      }),
    ),
  );
  return posts;
}

it("copy buttons, the deep link opens a new tab, record → recorded with a link", async () => {
  const writeText = vi.fn(async () => {});
  Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
  const posts = serve((url) => {
    expect(url).toBe(`${taxPaymentsBase("org-1")}/obligations/${GST_ID}/record`);
    return {
      status: 201,
      body: paymentDetail({ status: "confirmed", route: "assisted", confirmation_no: "CRA-5521" }),
    };
  });
  const recorded = vi.fn();
  const { container } = renderWithIntl(
    <AssistedPanel
      org="org-1"
      detail={obligationDetail()}
      onRecorded={recorded}
      today="2026-10-25"
    />,
  );
  expect(
    screen.getByRole("heading", { name: "Pay on the CRA site and record it here" }),
  ).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Copy Program account" }));
  expect(writeText).toHaveBeenCalledWith("123456782RT0001");
  expect(screen.getByText("Program account copied.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Copy Business Number" }));
  expect(writeText).toHaveBeenLastCalledWith("123456782");
  const link = screen.getByRole("link", { name: "Pay on CRA My Payment (opens in a new tab)" });
  expect(link).toHaveAttribute("target", "_blank");
  expect(link).toHaveAttribute("rel", "noopener noreferrer");
  expect(link.getAttribute("href")).toMatch(/^https:\/\/www\.canada\.ca/);
  const form = screen.getByRole("form", { name: "I've paid — record it" });
  expect(within(form).getByLabelText("Payment date")).toHaveValue("2026-10-25");
  await userEvent.type(within(form).getByLabelText("Confirmation number"), "CRA-5521");
  await userEvent.click(within(form).getByRole("button", { name: "Record payment" }));
  await screen.findByText(/\$1,234.56 recorded, confirmation CRA-5521/);
  expect(posts).toEqual([
    {
      paid_on: "2026-10-25",
      confirmation_no: "CRA-5521",
      source_account: BANK_ID,
      amount: "1234.56",
      confirm_duplicate: false,
    },
  ]);
  expect(recorded).toHaveBeenCalled();
  expect(screen.getByRole("link", { name: "See the payment" })).toHaveAttribute(
    "href",
    `/o/org-1/tax/payments/${PAY_ID}`,
  );
  await expectNoAxeViolations(container);
});

it("duplicate: the server's question, confirm it is another payment, resend", async () => {
  let first = true;
  const posts = serve(() => {
    if (first) {
      first = false;
      return {
        status: 400,
        body: {
          obligation: [
            "Did you already record this payment? $1,234.56 was paid on 2026-10-22 (confirmation CRA-1). Confirm if this is another payment.",
          ],
        },
      };
    }
    return { status: 201, body: paymentDetail({ status: "confirmed", confirmation_no: "CRA-2" }) };
  });
  renderWithIntl(
    <AssistedPanel
      org="org-1"
      detail={obligationDetail()}
      onRecorded={() => {}}
      today="2026-10-25"
    />,
  );
  await userEvent.type(screen.getByLabelText("Confirmation number"), "CRA-2");
  await userEvent.click(screen.getByRole("button", { name: "Record payment" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Did you already record this payment?",
  );
  const submit = screen.getByRole("button", { name: "Record payment" });
  expect(submit).toBeDisabled();
  await userEvent.click(
    screen.getByRole("checkbox", { name: "This is another payment — record it" }),
  );
  await userEvent.click(submit);
  await waitFor(() => expect(posts).toHaveLength(2));
  expect(posts[1]).toMatchObject({ confirm_duplicate: true });
  await screen.findByText(/recorded, confirmation CRA-2/);
});
