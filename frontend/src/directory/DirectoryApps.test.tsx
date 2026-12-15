import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import type { DirectoryPage, DirectoryRow } from "./api";
import { DirectoryScreen } from "./DirectoryScreen";

/**
 * W-02-T24 — the directory's "Numo9 apps" filter and column: choosing "Numo9 Commerce" asks the
 * server for `app=commerce`; the column shows each organisation's apps by name.
 */
const PRACTICE = "6ca1b880-64f7-4053-80e3-0c3618895553";
const SHOP: DirectoryRow = {
  id: "11111111-1111-4111-8111-111111111111",
  name: "Spruce Shop",
  status: "paid",
  apps: ["commerce", "bank"],
};
const BOOKS: DirectoryRow = {
  id: "22222222-2222-4222-8222-222222222222",
  name: "Birch Books",
  status: "paid",
  apps: [],
};

function page(results: DirectoryRow[]): DirectoryPage {
  return {
    practice: { id: PRACTICE, name: "Abuodeh CPA" },
    count: results.length,
    total: 2,
    page: 1,
    page_size: 2000,
    pages: 1,
    columns: [],
    results,
    facets: {
      app: [
        { value: "bank", label: "Numo9 Bank", count: 1 },
        { value: "commerce", label: "Numo9 Commerce", count: 1 },
      ],
    },
  };
}

const json = (body: unknown) =>
  new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });

afterEach(() => vi.restoreAllMocks());

it("filters organisations with Commerce installed and shows the apps column", async () => {
  const lists: URL[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = new URL(String(input), "http://numo9.test");
    if (url.pathname === "/api/v1/practice/orgs") {
      lists.push(url);
      return json(
        page(url.searchParams.getAll("app").includes("commerce") ? [SHOP] : [SHOP, BOOKS]),
      );
    }
    if (url.pathname === "/api/v1/practice/views") return json([]);
    return json({ csrfToken: "t" });
  });
  const user = userEvent.setup();
  renderWithIntl(<DirectoryScreen practice={PRACTICE} navigate={vi.fn()} openTab={vi.fn()} />);
  await screen.findByText("Spruce Shop");
  await user.keyboard("f");
  const panel = await screen.findByRole("complementary", { name: "Filters" });
  const group = within(panel).getByRole("group", { name: "Numo9 apps installed" });
  await user.click(
    within(group).getByRole("checkbox", { name: /^Numo9 Commerce ?, 1 organisation$/ }),
  );
  await waitFor(() => expect(lists.at(-1)!.searchParams.getAll("app")).toEqual(["commerce"]));
  await waitFor(() => expect(screen.queryByText("Birch Books")).toBeNull());
  expect(
    screen.getByRole("button", { name: "Remove filter Numo9 apps installed: Numo9 Commerce" }),
  ).toBeInTheDocument();
});
