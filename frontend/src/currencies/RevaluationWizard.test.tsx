import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { Revaluation, RevaluationPreview } from "./api";
import { RevaluationWizard } from "./RevaluationWizard";

/**
 * R-02-T10 — revaluation wizard: date → preview table (rows, total, reversal date) → one-click
 * post of the same rows; the result names the journal; nothing to revalue shows an empty state;
 * a refusal shows its reason; read-only people preview without posting.
 */
const ORG = "0b9c6a2e-9a5e-4c55-8d1b-3c0f0d2f7a10";

const PREVIEW: RevaluationPreview = {
  date: "2026-06-30",
  reverse_on: "2026-07-01",
  total: "-29.99",
  posted: null,
  rows: [
    {
      kind: "receivable",
      account: { id: "a1", code: "1100", name: "Accounts receivable" },
      contact: { id: "c1", name: "Lakeside Outfitters LLC" },
      currency: "USD",
      foreign_balance: "1130.00",
      carried: "1546.29",
      rate: "1.3500000000",
      revalued: "1525.50",
      adjustment: "-20.79",
    },
    {
      kind: "payable",
      account: { id: "a2", code: "2000", name: "Accounts payable" },
      contact: { id: "c2", name: "Acme Tiles Inc." },
      currency: "USD",
      foreign_balance: "-500.00",
      carried: "-684.20",
      rate: "1.3500000000",
      revalued: "-675.00",
      adjustment: "9.20",
    },
    {
      kind: "bank",
      account: { id: "a3", code: "1010", name: "TD US Dollar" },
      contact: null,
      currency: "USD",
      foreign_balance: "1000.00",
      carried: "1368.40",
      rate: "1.3500000000",
      revalued: "1350.00",
      adjustment: "-18.40",
    },
  ],
};

const POSTED: Revaluation = {
  id: "r1",
  date: "2026-06-30",
  reverse_on: "2026-07-01",
  total: "-29.99",
  status: "posted",
  reversed_on: null,
  journal: { id: "j1", number: "JE-000042", url: `/o/${ORG}/accounting/journals/j1` },
  rows: PREVIEW.rows,
};

afterEach(() => vi.unstubAllGlobals());

function serve(preview: RevaluationPreview, post: { status: number; body: unknown }) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  let posted = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : undefined });
        if (url.includes("/fx-revaluations/preview")) return { body: preview };
        if (url.endsWith("/fx-revaluations") && method === "POST") {
          posted = post.status === 201;
          return post;
        }
        if (url.endsWith("/fx-revaluations")) return { body: { results: posted ? [POSTED] : [] } };
        return { status: 404, body: {} };
      }),
    ),
  );
  return calls;
}

async function previewFor(user: ReturnType<typeof userEvent.setup>, date: string) {
  const field = screen.getByLabelText("Revaluation date");
  await user.clear(field);
  await user.type(field, date);
  await user.click(screen.getByRole("button", { name: "Preview" }));
}

it("previews the rows and posts exactly them", async () => {
  const user = userEvent.setup();
  const calls = serve(PREVIEW, { status: 201, body: POSTED });
  const { container } = renderWithIntl(<RevaluationWizard org={ORG} canPost />);
  await previewFor(user, "2026-06-30");
  const table = await screen.findByRole("table", { name: "Revaluation at 30 Jun 2026" });
  const receivable = within(table).getByRole("row", { name: /Lakeside Outfitters/ });
  expect(within(receivable).getByText("US$1,130.00")).toBeVisible();
  expect(within(receivable).getByText("$1,546.29")).toBeVisible();
  expect(within(receivable).getByText("Loss")).toBeVisible();
  const payable = within(table).getByRole("row", { name: /Acme Tiles/ });
  expect(within(payable).getByText("Gain")).toBeVisible();
  expect(within(table).getByText("-$29.99")).toBeVisible();
  expect(screen.getByText("The journal reverses itself on 1 Jul 2026.")).toBeVisible();
  await expectNoAxeViolations(container);
  expect(calls[1]!.url).toContain("/fx-revaluations/preview?date=2026-06-30");
  await user.click(screen.getByRole("button", { name: "Post revaluation" }));
  expect(
    await screen.findByText(
      "Posted journal JE-000042: net -$29.99. It reverses itself on 1 Jul 2026.",
    ),
  ).toBeVisible();
  expect(calls.find((c) => c.method === "POST")?.body).toEqual({ date: "2026-06-30" });
  expect(screen.getByRole("link", { name: "Open the journal" })).toHaveAttribute(
    "href",
    POSTED.journal.url,
  );
  const history = await screen.findByRole("table", { name: "Past revaluations by date" });
  expect(within(history).getByText("Reverses on 1 Jul 2026")).toBeVisible();
});

it("shows an empty state when nothing changed", async () => {
  const user = userEvent.setup();
  serve({ ...PREVIEW, rows: [], total: "0.00" }, { status: 400, body: {} });
  renderWithIntl(<RevaluationWizard org={ORG} canPost />);
  await previewFor(user, "2026-05-31");
  expect(await screen.findByText("Nothing to revalue on 30 Jun 2026")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Post revaluation" })).toBeNull();
});

it("shows the refusal's reason and keeps the preview", async () => {
  const user = userEvent.setup();
  serve(PREVIEW, {
    status: 409,
    body: {
      code: "currencies.revaluation.exists",
      detail: "The exchange revaluation of 2026-06-30 is already posted.",
    },
  });
  renderWithIntl(<RevaluationWizard org={ORG} canPost />);
  await previewFor(user, "2026-06-30");
  await user.click(await screen.findByRole("button", { name: "Post revaluation" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "The revaluation couldn't be computed or posted: The exchange revaluation of 2026-06-30 is already posted.",
  );
  expect(screen.getByRole("table", { name: "Revaluation at 30 Jun 2026" })).toBeVisible();
});

it("lets read-only people preview without posting", async () => {
  const user = userEvent.setup();
  serve(PREVIEW, { status: 201, body: POSTED });
  renderWithIntl(<RevaluationWizard org={ORG} canPost={false} />);
  await previewFor(user, "2026-06-30");
  await screen.findByRole("table", { name: "Revaluation at 30 Jun 2026" });
  expect(screen.queryByRole("button", { name: "Post revaluation" })).toBeNull();
});
