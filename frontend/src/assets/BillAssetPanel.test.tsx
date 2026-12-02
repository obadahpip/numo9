import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { bill as billFixture } from "@/purchases/fixtures";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { renderWithIntl } from "@/test/intl";

import type { BillLinks } from "./api";
import { BillAssetPanel } from "./BillAssetPanel";
import { FURNITURE, ORG, assetRow, serveJson } from "./fixtures";

/**
 * I-01-T19 — "Create asset" on the bill: the button appears only on lines coded to a fixed-asset
 * account; a split count; disabled with the reason before approval; the created assets link back.
 */
afterEach(() => vi.unstubAllGlobals());

const TWO_LINES = billFixture({
  status: "awaiting_payment",
  number: "BILL-0007",
  lines: [
    { ...billFixture().lines[0]!, id: "l1", position: 0, description: "Tiles" },
    {
      ...billFixture().lines[0]!,
      id: "l2",
      position: 1,
      description: "Boardroom table",
      account: { id: "fa", code: "1620", name: "Furniture and fixtures" },
      net: "2400.00",
    },
  ],
});

function links(over: Partial<BillLinks> = {}): BillLinks {
  return {
    bill: TWO_LINES.id,
    posted: true,
    lines: [
      {
        line: "l1",
        position: 0,
        asset_account: false,
        asset_type: null,
        remaining: null,
        assets: [],
      },
      {
        line: "l2",
        position: 1,
        asset_account: true,
        asset_type: { id: FURNITURE, name: "Furniture and fixtures" },
        remaining: "2400.00",
        assets: [],
      },
    ],
    ...over,
  };
}

function serve(answer: () => BillLinks) {
  const posts: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw, init) => {
        if (raw.includes("/assets/from-bill-line")) {
          posts.push(JSON.parse(String(init?.body)));
          return { status: 201, body: { results: [assetRow({ status: "draft" })] } };
        }
        return { body: answer() };
      }),
    ),
  );
  return posts;
}

it("shows Create asset only on lines coded to fixed-asset accounts", async () => {
  let current = links();
  const posts = serve(() => current);
  renderWithIntl(<BillAssetPanel org={ORG} bill={TWO_LINES} />);
  const panel = await screen.findByRole("region", { name: "Fixed assets on this bill" });
  expect(within(panel).getAllByRole("button", { name: /Create asset/ })).toHaveLength(1);
  expect(within(panel).getByRole("button", { name: "Create asset from line 2" })).toBeEnabled();
  expect(within(panel).queryByText(/Tiles/)).toBeNull();
  expect(
    within(panel).getByText("$2,400.00 left to put in the register (net of tax claimed back)"),
  ).toBeVisible();
  await userEvent.clear(within(panel).getByLabelText("Number of assets from line 2"));
  await userEvent.type(within(panel).getByLabelText("Number of assets from line 2"), "2");
  current = links({
    lines: [
      links().lines[0]!,
      { ...links().lines[1]!, remaining: "0.00", assets: [assetRow({ status: "draft" })] },
    ],
  });
  await userEvent.click(within(panel).getByRole("button", { name: "Create asset from line 2" }));
  expect(posts).toEqual([{ bill_line: "l2", count: 2 }]);
  expect(await within(panel).findByText("1 asset created as drafts.")).toBeVisible();
  await waitFor(() =>
    expect(
      within(panel).getByRole("link", { name: "FA-0001 · Reception desk · Draft" }),
    ).toHaveAttribute("href", `/o/${ORG}/accounting/fixed-assets/${assetRow().id}`),
  );
  expect(within(panel).getByText("The line's cost is in the register.")).toBeVisible();
  await expectNoAxeViolations();
});

it("is disabled with the reason before approval, and absent without asset lines", async () => {
  serve(() =>
    links({ posted: false, lines: links().lines.map((l) => ({ ...l, remaining: null })) }),
  );
  const { unmount } = renderWithIntl(<BillAssetPanel org={ORG} bill={TWO_LINES} />);
  const panel = await screen.findByRole("region", { name: "Fixed assets on this bill" });
  expect(within(panel).getByRole("button", { name: "Create asset from line 2" })).toBeDisabled();
  expect(within(panel).getByText("Approve the bill to create its assets.")).toBeVisible();
  unmount();
  serve(() => links({ lines: [links().lines[0]!] }));
  renderWithIntl(<BillAssetPanel org={ORG} bill={TWO_LINES} />);
  await new Promise((resolve) => setTimeout(resolve, 50));
  expect(screen.queryByRole("region", { name: "Fixed assets on this bill" })).toBeNull();
});
