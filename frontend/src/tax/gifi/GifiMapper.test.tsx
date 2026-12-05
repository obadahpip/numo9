import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { GATED } from "@/sales/credit-notes/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import { GifiMapper, commonType, visibleAccounts } from "./GifiMapper";
import { LUNCHES, ORG, SECTIONS, SUNDRY, allMapped, mappings } from "./fixtures";

/**
 * G-07-T09 — the GIFI mapper: two panes, the Unmapped badge (live from every map answer), the
 * unmapped filter on by default, bulk map from the tree, accept suggestions, refusals listed,
 * inherited / dated sources, the gated panel on a 402.
 */
afterEach(() => vi.unstubAllGlobals());

type Handler = (url: URL, init?: RequestInit) => { status?: number; body: unknown } | undefined;

function serve(handler?: Handler) {
  const calls: { url: URL; method: string; body: unknown }[] = [];
  let mapped = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw, init) => {
        const url = new URL(raw, "http://x");
        const method = init?.method ?? "GET";
        calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : null });
        const custom = handler?.(url, init);
        if (custom) return custom;
        if (url.pathname.endsWith("/codes")) return { body: { sections: SECTIONS } };
        if (url.pathname.endsWith("/mappings") && method === "POST") {
          mapped = true;
          const items = (JSON.parse(String(init!.body)) as { items: { account: string }[] }).items;
          return {
            body: {
              results: items.map((item) => ({ account: item.account, ok: true, gifi: "8523" })),
              unmapped_count: 0,
            },
          };
        }
        return { body: mapped ? allMapped() : mappings() };
      }),
    ),
  );
  return calls;
}

it("shows the unmapped badge, filters unmapped by default and the suggestion", async () => {
  serve();
  const { container } = renderWithIntl(<GifiMapper org={ORG} />);
  expect(await screen.findByRole("heading", { level: 1, name: "GIFI mapping" })).toBeVisible();
  expect(screen.getByTestId("gifi-unmapped")).toHaveTextContent("Unmapped: 2");
  expect(screen.getByRole("switch", { name: "Unmapped only" })).toBeChecked();
  expect(screen.queryByTestId("gifi-account-6010")).toBeNull();
  const row = screen.getByTestId("gifi-account-6995");
  expect(within(row).getByText("Blocks export")).toBeVisible();
  expect(screen.getByTestId("gifi-suggestion-6995")).toHaveTextContent(
    "Suggested: 8523 Meals and entertainment",
  );
  expect(screen.getByText(/1 account with a tax-book balance blocks the export/)).toBeVisible();
  expect(screen.getByText("Tax book", { exact: true })).toBeVisible();
  await expectNoAxeViolations(container);
});

it("bulk maps the selection from the tree and the badge updates live", async () => {
  const user = userEvent.setup();
  const calls = serve();
  renderWithIntl(<GifiMapper org={ORG} />);
  await user.click(
    await screen.findByRole("checkbox", { name: "Select 6995 Meals – team lunches" }),
  );
  await user.click(screen.getByRole("checkbox", { name: "Select 6996 Sundry" }));
  expect(screen.getByTestId("gifi-selected")).toHaveTextContent("2 accounts selected");
  await user.click(screen.getByRole("button", { name: "Map to 8523 Meals and entertainment" }));
  await waitFor(() => expect(screen.getByTestId("gifi-unmapped")).toHaveTextContent("Unmapped: 0"));
  const post = calls.find((c) => c.method === "POST")!;
  expect(post.body).toEqual({
    effective_from: null,
    items: [
      { account: LUNCHES.id, gifi: "8523" },
      { account: SUNDRY.id, gifi: "8523" },
    ],
  });
  expect(screen.getByTestId("gifi-notice")).toHaveTextContent("2 accounts mapped.");
  // The filter follows the count: nothing unmapped, every account shown.
  expect(await screen.findByTestId("gifi-account-6010")).toBeVisible();
});

it("accepts suggestions with a dated mapping and lists refusals", async () => {
  const user = userEvent.setup();
  let posted = false;
  const calls = serve((url, init) => {
    if (posted && url.pathname.endsWith("/mappings") && init?.method !== "POST") {
      return { body: mappings({ unmapped_count: 1, accounts: [SUNDRY] }) };
    }
    if (url.pathname.endsWith("/mappings") && init?.method === "POST") posted = true;
    return url.pathname.endsWith("/mappings") && init?.method === "POST"
      ? {
          body: {
            results: [
              { account: LUNCHES.id, ok: true, gifi: "8523" },
              {
                account: SUNDRY.id,
                ok: false,
                error: { code: "tax.gifi.range", detail: "9270 doesn't fit." },
              },
            ],
            unmapped_count: 1,
          },
        }
      : undefined;
  });
  renderWithIntl(<GifiMapper org={ORG} />);
  await user.click(await screen.findByRole("checkbox", { name: "Select all shown accounts" }));
  await user.type(screen.getByLabelText("New mappings apply from (optional)"), "2026-07-01");
  await user.click(screen.getByRole("button", { name: "Accept 2 suggestions" }));
  await waitFor(() => expect(screen.getByTestId("gifi-unmapped")).toHaveTextContent("Unmapped: 1"));
  const post = calls.find((c) => c.method === "POST")!;
  expect(post.body).toEqual({
    effective_from: "2026-07-01",
    items: [
      { account: LUNCHES.id, gifi: "8523" },
      { account: SUNDRY.id, gifi: "9270" },
    ],
  });
  expect(screen.getByTestId("gifi-notice")).toHaveTextContent("1 account mapped, 1 refused.");
  expect(screen.getByText("6996: 9270 doesn't fit.")).toBeVisible();
});

it("shows where a mapping comes from with the filter off", async () => {
  const user = userEvent.setup();
  serve();
  renderWithIntl(<GifiMapper org={ORG} />);
  await user.click(await screen.findByRole("switch", { name: "Unmapped only" }));
  const child = screen.getByTestId("gifi-account-6011");
  expect(within(child).getByText("Inherited from 6010")).toBeVisible();
  expect(within(child).getByText("8523")).toBeVisible();
});

it("shows the gated panel on a 402", async () => {
  serve(() => ({ status: 402, body: GATED }));
  renderWithIntl(<GifiMapper org={ORG} />);
  expect(await screen.findByRole("heading", { level: 1 })).toBeVisible();
  expect(screen.queryByText("GIFI mapping")).toBeNull();
});

it("helpers: visible accounts and the selection's common type", () => {
  const all = mappings().accounts;
  expect(visibleAccounts(all, true).map((a) => a.code)).toEqual(["6995", "6996"]);
  expect(visibleAccounts(all, false)).toHaveLength(4);
  expect(commonType(all, new Set([LUNCHES.id, SUNDRY.id]))).toBe("expense");
  expect(commonType(all, new Set())).toBeNull();
});
