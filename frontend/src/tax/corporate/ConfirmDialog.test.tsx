import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import { CorporateTax } from "./CorporateTax";
import { ORG, YEAR, computation, confirmed, diff, preview, stale, version } from "./fixtures";

/**
 * G-08-T16 — version diff and the confirm dialog: the preview lines are the server's (= the
 * posted journal), the attestation is required, a refusal shows in the dialog, a confirmed
 * version names who confirmed it and links its journal; Versions lists them with the diff.
 */
afterEach(() => vi.unstubAllGlobals());

type Handler = (url: URL, init?: RequestInit) => { status?: number; body: unknown } | undefined;

function serve(handler: Handler, first: unknown) {
  const calls: { url: URL; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw, init) => {
        const url = new URL(raw, "http://x");
        const method = init?.method ?? "GET";
        calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : null });
        return handler(url, init) ?? { body: first };
      }),
    ),
  );
  return calls;
}

const CHANGED = diff({
  from: 1,
  to: 2,
  changes: [
    {
      key: "income.cca",
      step: "2",
      label: "Schedule 1 — Capital cost allowance",
      old: "-15000.00",
      new: "-13200.00",
      change: "1800.00",
    },
    {
      key: "federal.total",
      step: "5",
      label: "Federal tax",
      old: "15300.00",
      new: "15462.00",
      change: "162.00",
    },
  ],
  inputs: [{ key: "cca", old: {}, new: {} }],
});

it("the dialog previews the server's journal and needs the attestation", async () => {
  const user = userEvent.setup();
  const calls = serve(
    (url, init) => (init?.method === "POST" ? { status: 201, body: confirmed() } : undefined),
    computation(),
  );
  renderWithIntl(<CorporateTax org={ORG} year={YEAR} />);
  await user.click(await screen.findByRole("button", { name: "Confirm…" }));
  const dialog = await screen.findByRole("dialog", {
    name: "Confirm the 2026 corporate tax computation",
  });
  const table = within(dialog).getByTestId("corporate-journal-preview");
  const rows = within(table).getAllByRole("row");
  expect(rows[1]).toHaveTextContent(
    "7000 Income taxes – current101 Provision for income taxes$19,883.01",
  );
  expect(rows[2]).toHaveTextContent("2150 Income taxes payable—$19,883.01");
  expect(within(dialog).getByTestId("corporate-tax-book-unchanged")).toHaveTextContent(
    "Tax book unchanged",
  );
  const post = within(dialog).getByRole("button", { name: "Confirm and post $19,883.01" });
  expect(post).toBeDisabled();
  await user.click(
    within(dialog).getByRole("checkbox", { name: "I reviewed the computation and its inputs." }),
  );
  await expectNoAxeViolations(dialog);
  await user.click(post);
  expect(await screen.findByRole("status")).toHaveTextContent("Version 1 confirmed.");
  expect(screen.getByRole("link", { name: "View journal" })).toHaveAttribute(
    "href",
    `/o/${ORG}/accounting/journals/j-prov`,
  );
  expect(screen.getByTestId("corporate-label")).toHaveTextContent("Confirmed by L. Tremblay");
  const sent = calls.find((c) => c.method === "POST");
  expect(sent?.url.pathname).toBe(`/api/v1/o/${ORG}/tax/corporate/${YEAR}/confirm`);
  expect(sent?.body).toEqual({ version: 1, attested: true });
  expect(screen.queryByRole("button", { name: "Confirm…" })).not.toBeInTheDocument();
});

it("a refusal shows in the dialog; a stale version can't be confirmed", async () => {
  const user = userEvent.setup();
  serve(
    (url, init) =>
      init?.method === "POST"
        ? {
            status: 409,
            body: { code: "tax.corporate.locked", detail: "General ledger locked to 31 Dec 2026." },
          }
        : undefined,
    computation(),
  );
  renderWithIntl(<CorporateTax org={ORG} year={YEAR} />);
  await user.click(await screen.findByRole("button", { name: "Confirm…" }));
  const dialog = await screen.findByRole("dialog");
  await user.click(within(dialog).getByRole("checkbox"));
  await user.click(within(dialog).getByRole("button", { name: /Confirm and post/ }));
  expect(await within(dialog).findByRole("alert")).toHaveTextContent(
    "General ledger locked to 31 Dec 2026.",
  );
  vi.unstubAllGlobals();
  serve(() => undefined, stale());
  const second = renderWithIntl(<CorporateTax org={ORG} year={YEAR} />);
  const button = await within(second.container).findByRole("button", { name: "Confirm…" });
  expect(button).toBeDisabled();
  expect(
    within(second.container).getByText("Recompute before confirming: the books changed."),
  ).toBeInTheDocument();
});

it("a reconfirm posts the difference; zero posts nothing", async () => {
  const user = userEvent.setup();
  serve(
    () => undefined,
    computation({
      version: version({ number: 2 }),
      confirmed: version({ status: "confirmed" }),
      changes_since_confirmed: CHANGED,
      provision_preview: preview({
        version: 2,
        posts_nothing: true,
        amount: "0.00",
        lines: [],
        previous_total: "19883.01",
      }),
    }),
  );
  renderWithIntl(<CorporateTax org={ORG} year={YEAR} />);
  const changes = await screen.findByTestId("corporate-diff");
  expect(changes).toHaveTextContent("What changed — version 1 → version 2");
  expect(within(changes).getByRole("row", { name: /5 · Federal tax/ })).toHaveTextContent(
    "$162.00",
  );
  expect(changes).toHaveTextContent("Inputs changed: CCA claim");
  await user.click(screen.getByRole("button", { name: "Confirm…" }));
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).getByTestId("corporate-posts-nothing")).toBeInTheDocument();
  expect(within(dialog).getByRole("button", { name: "Confirm (nothing to post)" })).toBeDisabled();
});

it("Versions lists every version with the diff of the chosen one", async () => {
  const user = userEvent.setup();
  const calls = serve(
    (url) => {
      if (url.pathname.endsWith("/versions")) {
        return {
          body: {
            tax_year: YEAR,
            versions: [
              version({ number: 2, steps: undefined, inputs: undefined }),
              version({
                status: "confirmed",
                status_label: "Confirmed",
                confirmed_by: { name: "L. Tremblay" },
                steps: undefined,
                inputs: undefined,
              }),
            ],
          },
        };
      }
      if (url.pathname.endsWith("/diff")) return { body: CHANGED };
      return undefined;
    },
    computation({ version: version({ number: 2 }), confirmed: version({ status: "confirmed" }) }),
  );
  renderWithIntl(<CorporateTax org={ORG} year={YEAR} />);
  await user.click(await screen.findByRole("button", { name: "Versions" }));
  const panel = await screen.findByTestId("corporate-versions");
  expect(await within(panel).findByText("confirmed by L. Tremblay")).toBeInTheDocument();
  expect(await within(panel).findByTestId("corporate-diff")).toHaveTextContent("Federal tax");
  const asked = calls.find((c) => c.url.pathname.endsWith("/diff"));
  expect(asked?.url.search).toBe("?from=1&to=2");
});
