import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { paymentTerm } from "./fixtures";
import { PaymentTermsScreen } from "./PaymentTermsScreen";

/**
 * FN-04-T13 — the terms editor with its summary sentence: the list shows each term's sentence;
 * editing the late interest updates the English and French sentences as you type; Save sends
 * every field; a rate above 100 % a year (monthly × 12) is flagged and not sent; a server refusal
 * shows under its field; a new term is added to the list; axe clean.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(
  write: (method: string, body: Record<string, unknown>) => { status?: number; body: unknown },
) {
  const sent: { method: string; url: string; body: Record<string, unknown> }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        if (method === "GET") return { body: { results: [paymentTerm()] } };
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        sent.push({ method, url: String(url), body });
        return write(method, body);
      }),
    ),
  );
  return sent;
}

async function openEditor() {
  await userEvent.click(await screen.findByRole("button", { name: "Edit 2/10 net 30" }));
  return screen.findByRole("region", { name: "Edit payment term — 2/10 net 30" });
}

it("updates the summary in English and French as you type, then saves", async () => {
  const saved = paymentTerm({
    late_interest_pct: "1.500",
    late_interest_period: "month",
    late_interest_grace_days: 15,
    summary: {
      "en-ca":
        "2 % off if paid within 10 days, otherwise due in 30 days; 1.5 % per month interest after 15 days' grace",
      "fr-ca": "…",
    },
  });
  const sent = serve(() => ({ body: saved }));
  const { container } = renderWithIntl(<PaymentTermsScreen org="acme" />);
  expect(
    await screen.findByText("2 % off if paid within 10 days, otherwise due in 30 days"),
  ).toBeInTheDocument();
  const editor = await openEditor();
  const en = editor.querySelector("[data-summary-en]")!;
  const fr = editor.querySelector("[data-summary-fr]")!;
  await waitFor(() =>
    expect(fr).toHaveTextContent(
      "Escompte de 2 % si payé dans les 10 jours, sinon payable dans les 30 jours",
    ),
  );
  const rate = within(editor).getByLabelText("Rate (%)");
  await userEvent.clear(rate);
  await userEvent.type(rate, "1.5");
  await userEvent.selectOptions(within(editor).getByLabelText("Per"), "month");
  const grace = within(editor).getByLabelText("Grace period (days after the due date)");
  await userEvent.clear(grace);
  await userEvent.type(grace, "15");
  expect(en).toHaveTextContent(
    "2 % off if paid within 10 days, otherwise due in 30 days; 1.5 % per month interest after 15 days' grace",
  );
  expect(fr).toHaveTextContent("intérêts de 1,5 % par mois après un délai de grâce de 15 jours");
  await userEvent.click(within(editor).getByRole("radio", { name: "Compound" }));
  expect(en).toHaveTextContent("1.5 % per month interest, compounded after 15 days' grace");
  await userEvent.click(within(editor).getByRole("radio", { name: "Simple" }));
  await expectNoAxeViolations(container);
  await userEvent.click(within(editor).getByRole("button", { name: "Save term" }));
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent("Payment term 2/10 net 30 saved."),
  );
  expect(sent).toHaveLength(1);
  expect(sent[0]!.method).toBe("PATCH");
  expect(sent[0]!.url).toContain("/api/v1/o/acme/payment-terms/t-2-10");
  expect(sent[0]!.body).toMatchObject({
    name_i18n: { "en-ca": "2/10 net 30", "fr-ca": "2/10 net 30" },
    days: 30,
    discount_pct: "2.00",
    discount_days: 10,
    late_interest_pct: "1.5",
    late_interest_period: "month",
    late_interest_method: "simple",
    late_interest_grace_days: 15,
  });
  expect(screen.queryByRole("region", { name: /Edit payment term/ })).not.toBeInTheDocument();
  expect(screen.getByText(/1\.5 % per month interest after 15 days' grace/)).toBeInTheDocument();
});

it("flags a rate above 100 % a year and does not send it", async () => {
  const sent = serve(() => ({ body: paymentTerm() }));
  renderWithIntl(<PaymentTermsScreen org="acme" />);
  const editor = await openEditor();
  await userEvent.selectOptions(within(editor).getByLabelText("Per"), "month");
  const rate = within(editor).getByLabelText("Rate (%)");
  await userEvent.clear(rate);
  await userEvent.type(rate, "9");
  expect(
    within(editor).getByText(/Late interest is from 0 to 100 % a year .*108 % a year/),
  ).toBeInTheDocument();
  expect(rate).toHaveAttribute("aria-invalid", "true");
  await userEvent.click(within(editor).getByRole("button", { name: "Save term" }));
  expect(sent).toEqual([]);
});

it("shows a refusal under its field and adds a new term", async () => {
  let calls = 0;
  serve((method) => {
    calls += 1;
    if (calls === 1) {
      return {
        status: 400,
        body: {
          code: "contacts.payment_term.invalid",
          errors: { discount_days: ["The discount window must end before the payment is due."] },
        },
      };
    }
    expect(method).toBe("POST");
    return {
      status: 201,
      body: paymentTerm({ id: "t-new", name: "Net 45", summary: { "en-ca": "Due in 45 days" } }),
    };
  });
  renderWithIntl(<PaymentTermsScreen org="acme" />);
  const editor = await openEditor();
  const window = within(editor).getByLabelText("If paid within (days)");
  await userEvent.clear(window);
  await userEvent.type(window, "30");
  await userEvent.click(within(editor).getByRole("button", { name: "Save term" }));
  expect(
    await within(editor).findByText("The discount window must end before the payment is due."),
  ).toBeInTheDocument();
  expect(window).toHaveAttribute("aria-invalid", "true");
  expect(within(editor).getByRole("alert")).toHaveTextContent("couldn't be saved");
  await userEvent.click(within(editor).getByRole("button", { name: "Cancel" }));

  await userEvent.click(screen.getByRole("button", { name: "Add payment term" }));
  const created = await screen.findByRole("region", { name: "New payment term" });
  await userEvent.type(within(created).getByLabelText("Name (English)"), "Net 45");
  await userEvent.click(within(created).getByRole("button", { name: "Save term" }));
  expect(await screen.findByText("Due in 45 days")).toBeInTheDocument();
});
