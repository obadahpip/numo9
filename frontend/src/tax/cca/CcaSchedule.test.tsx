import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { GATED } from "@/sales/credit-notes/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import { CcaSchedule } from "./CcaSchedule";
import { CONFLICT, LOCKED, ORG, YEAR, posted, schedule, unclaimed } from "./fixtures";

/**
 * I-03-T20 — the CCA schedule: grid with the editable Claim and the 0 / Optimal / Max buttons,
 * totals and the impact panel following every keystroke; save with the version (conflict →
 * Reload); post with the confirmation (accounting book unchanged, lock refusal from the API);
 * a posted year read-only with Reopen; the gated panel on a 402; tax-book label.
 */
afterEach(() => vi.unstubAllGlobals());

type Handler = (url: URL, init?: RequestInit) => { status?: number; body: unknown } | undefined;

function serve(handler?: Handler, first: unknown = unclaimed()) {
  const calls: { url: URL; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw, init) => {
        const url = new URL(raw, "http://x");
        const method = init?.method ?? "GET";
        calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : null });
        return handler?.(url, init) ?? { body: first };
      }),
    ),
  );
  return calls;
}

it("editing a claim updates totals and the impact panel live", async () => {
  const user = userEvent.setup();
  serve();
  const { container } = renderWithIntl(<CcaSchedule org={ORG} year={YEAR} />);
  expect(
    await screen.findByRole("heading", { level: 1, name: /CCA schedule — tax year ending/ }),
  ).toBeInTheDocument();
  expect(screen.getByText("Tax book")).toBeInTheDocument();
  expect(screen.getByTestId("cca-ni-after")).toHaveTextContent("$500.00");
  const claim = screen.getByLabelText("Claim for Class 8");
  await user.clear(claim);
  await user.type(claim, "1,000");
  expect(screen.getByTestId("cca-claimed")).toHaveTextContent("($1,000.00)");
  expect(screen.getByTestId("cca-ni-after")).toHaveTextContent("($500.00)");
  expect(screen.getByTestId("cca-carry-forward")).toHaveTextContent("$500.00");
  expect(screen.getByTestId("cca-total-claim")).toHaveTextContent("$1,000.00");
  await user.click(screen.getByRole("button", { name: "Max claim for Class 10" }));
  expect(screen.getByTestId("cca-ni-after")).toHaveTextContent("($1,300.00)");
  await user.click(screen.getByRole("button", { name: "0 — no claim for Class 8" }));
  expect(screen.getByTestId("cca-ni-after")).toHaveTextContent("($300.00)");
  await user.click(screen.getByRole("button", { name: "Apply optimal to all classes" }));
  expect(screen.getByTestId("cca-ni-after")).toHaveTextContent("$0.00");
  expect(screen.getByLabelText("Claim for Class 8")).toHaveValue("500.00");
  await user.clear(claim);
  await user.type(claim, "1001");
  expect(screen.getByText("Claim between 0.00 and $1,000.00.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Save claims" })).toBeDisabled();
  await expectNoAxeViolations(container);
});

it("row Optimal takes what the other rows leave", async () => {
  const user = userEvent.setup();
  serve();
  renderWithIntl(<CcaSchedule org={ORG} year={YEAR} />);
  await user.click(await screen.findByRole("button", { name: "Optimal claim for Class 8" }));
  expect(screen.getByLabelText("Claim for Class 8")).toHaveValue("500.00");
  await user.click(screen.getByRole("button", { name: "Optimal claim for Class 10" }));
  expect(screen.getByLabelText("Claim for Class 10")).toHaveValue("0.00");
});

it("saves with the version; a conflict shows the message and Reload", async () => {
  const user = userEvent.setup();
  let saves = 0;
  const calls = serve((url, init) => {
    if (init?.method === "PATCH") {
      saves += 1;
      return saves === 1 ? { body: schedule({ version: 2 }) } : { status: 409, body: CONFLICT };
    }
    return undefined;
  });
  renderWithIntl(<CcaSchedule org={ORG} year={YEAR} />);
  const claim = await screen.findByLabelText("Claim for Class 8");
  await user.clear(claim);
  await user.type(claim, "1000");
  await user.click(screen.getByRole("button", { name: "Save claims" }));
  expect(await screen.findByText("Claims saved (version 2).")).toBeInTheDocument();
  const patch = calls.find((c) => c.method === "PATCH");
  expect(patch?.body).toEqual({ version: 1, claims: { "8": "1000.00" } });
  await user.clear(screen.getByLabelText("Claim for Class 8"));
  await user.type(screen.getByLabelText("Claim for Class 8"), "900");
  await user.click(screen.getByRole("button", { name: "Save claims" }));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Someone else saved this CCA claim");
  expect(within(alert).getByRole("button", { name: "Reload" })).toBeInTheDocument();
});

it("posts after confirming; the lock refusal is the API's message", async () => {
  const user = userEvent.setup();
  let locked = true;
  serve((url) => {
    if (url.pathname.endsWith("/post")) {
      if (locked) return { status: 409, body: LOCKED };
      return { status: 201, body: posted() };
    }
    return undefined;
  }, schedule());
  renderWithIntl(<CcaSchedule org={ORG} year={YEAR} />);
  await user.click(await screen.findByRole("button", { name: "Post claim… $1,800.00" }));
  const dialog = await screen.findByRole("dialog", { name: "Post the CCA claim to the tax book" });
  expect(within(dialog).getByTestId("cca-accounting-unchanged")).toHaveTextContent(
    "Accounting book unchanged",
  );
  await user.click(within(dialog).getByRole("button", { name: "Post claim $1,800.00" }));
  expect(await within(dialog).findByRole("alert")).toHaveTextContent(
    "Sales tax locked to 31 Dec 2026",
  );
  locked = false;
  await user.click(within(dialog).getByRole("button", { name: "Post claim $1,800.00" }));
  expect(await screen.findByText(/Posted JNL-0507/)).toBeInTheDocument();
  expect(screen.getByTestId("cca-status")).toHaveTextContent("Posted");
  expect(screen.getByLabelText("Claim for Class 8")).toHaveAttribute("readonly");
  expect(screen.getByRole("button", { name: "Reopen…" })).toBeInTheDocument();
});

it("reopens a posted year with a reason", async () => {
  const user = userEvent.setup();
  const calls = serve((url) => {
    if (url.pathname.endsWith("/reopen")) {
      return {
        body: schedule({
          status: "reopened",
          version: 3,
          journal: posted().journal,
          reversal_journal: { id: "j-508", number: "JNL-0508", date: "2026-12-31" },
        }),
      };
    }
    return undefined;
  }, posted());
  renderWithIntl(<CcaSchedule org={ORG} year={YEAR} />);
  await user.click(await screen.findByRole("button", { name: "Reopen…" }));
  const dialog = await screen.findByRole("dialog", { name: "Reopen the CCA claim" });
  const confirm = within(dialog).getByRole("button", { name: "Reopen and reverse" });
  expect(confirm).toBeDisabled();
  await user.type(within(dialog).getByLabelText("Reason"), "Client keeps UCC for next year");
  await user.click(confirm);
  expect(await screen.findByText("Reopened: JNL-0507 reversed by JNL-0508.")).toBeInTheDocument();
  expect(calls.find((c) => c.url.pathname.endsWith("/reopen"))?.body).toEqual({
    reason: "Client keeps UCC for next year",
  });
  expect(screen.getByTestId("cca-status")).toHaveTextContent("Reopened");
});

it("shows the gated panel on a 402 and the not-found line on a 404", async () => {
  serve(() => ({ status: 402, body: GATED }));
  const { unmount } = renderWithIntl(<CcaSchedule org={ORG} year={YEAR} />);
  await waitFor(() => expect(screen.queryByText(/Loading the CCA schedule/)).toBeNull());
  expect(screen.queryByTestId("cca-grid")).toBeNull();
  unmount();
  serve(() => ({ status: 404, body: { detail: "nope" } }));
  renderWithIntl(<CcaSchedule org={ORG} year={2030} />);
  expect(
    await screen.findByText("There is no CCA schedule for the tax year 2030."),
  ).toBeInTheDocument();
});

it("loss toggle: every claim to its maximum, the consequence sentence, off restores, saved", async () => {
  const user = userEvent.setup();
  const calls = serve((url, init) =>
    init?.method === "PATCH"
      ? { body: schedule({ version: 2, claim_max_even_if_loss: true }) }
      : undefined,
  );
  renderWithIntl(<CcaSchedule org={ORG} year={YEAR} />);
  const sentence = await screen.findByTestId("cca-consequence");
  expect(sentence).toHaveTextContent("No loss: 1,800.00 of CCA stays in the pools for next year.");
  await user.clear(screen.getByLabelText("Claim for Class 8"));
  await user.type(screen.getByLabelText("Claim for Class 8"), "300");
  const toggle = screen.getByRole("switch", {
    name: "Claim maximum even if it creates or increases a loss",
  });
  await user.click(toggle);
  expect(toggle).toBeChecked();
  expect(sentence).toHaveTextContent("Creates a non-capital loss of 1,300.00 carried forward.");
  expect(screen.getByTestId("cca-loss-created")).toHaveTextContent("$1,300.00");
  expect(screen.getByLabelText("Claim for Class 8")).toHaveValue("1000.00");
  expect(screen.getByLabelText("Claim for Class 10")).toHaveValue("800.00");
  await user.click(toggle);
  expect(screen.getByLabelText("Claim for Class 8")).toHaveValue("300");
  expect(sentence).toHaveTextContent("No loss: 1,500.00 of CCA stays in the pools");
  await user.click(toggle);
  await user.click(screen.getByRole("button", { name: "Save claims" }));
  await screen.findByText("Claims saved (version 2).");
  expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({
    version: 1,
    claims: { "8": "1000.00", "10": "800.00" },
    claim_max_even_if_loss: true,
  });
});

it("a loss year: the sentence says the loss increases", async () => {
  const base = schedule();
  serve(undefined, schedule({ impact: { ...base.impact, ni_before_cca: "-200.00" } }));
  renderWithIntl(<CcaSchedule org={ORG} year={YEAR} />);
  expect(await screen.findByTestId("cca-consequence")).toHaveTextContent(
    "Increases the non-capital loss by 1,800.00 (to 2,000.00).",
  );
  expect(screen.getByTestId("cca-loss-increased")).toHaveTextContent("$1,800.00");
});

it("links the Schedule 8 exports of the year (I-03-T22)", async () => {
  serve();
  renderWithIntl(<CcaSchedule org={ORG} year={YEAR} />);
  const pdf = await screen.findByRole("link", { name: "Export PDF" });
  expect(pdf).toHaveAttribute(
    "href",
    `/api/v1/o/${ORG}/reports/cca-schedule/export?tax_year=2026&file=pdf`,
  );
  expect(screen.getByRole("link", { name: "Export XLSX" })).toHaveAttribute(
    "href",
    `/api/v1/o/${ORG}/reports/cca-schedule/export?tax_year=2026&file=xlsx`,
  );
});
