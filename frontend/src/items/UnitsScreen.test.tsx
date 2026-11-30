import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { ORG, UNITS, serveJson, unitRow } from "./fixtures";
import { UnitsScreen } from "./UnitsScreen";

/**
 * H-02-T11 — the unit catalogue: grouped by dimension with in-use badges, dimension chips and
 * search, add a unit, and a refused delete (409) showing the server's explanation.
 */
afterEach(() => vi.unstubAllGlobals());

const IN_USE =
  "Box can't be deleted: 18 items and 41 document lines use it. Choose another unit on those items first; documents keep the unit they were entered in. You can still rename it.";

function serve() {
  const sent: { path: string; method: string; body: Record<string, unknown> }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw, init) => {
        const url = new URL(raw, "http://x");
        const method = init?.method ?? "GET";
        const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
        if (method !== "GET") sent.push({ path: url.pathname, method, body });
        if (method === "DELETE")
          return { status: 409, body: { code: "inventory.unit.in_use", detail: IN_USE } };
        if (method === "POST")
          return {
            status: 201,
            body: unitRow("plt", "Pallet", "count", { is_system: false }),
          };
        return { body: { results: UNITS, counts: {} } };
      }),
    ),
  );
  return sent;
}

test("units are grouped by dimension with in-use badges", async () => {
  serve();
  renderWithIntl(<UnitsScreen org={ORG} />);
  const count = await screen.findByRole("region", { name: "Count" });
  const box = within(count).getByText("box").closest("tr") as HTMLElement;
  expect(within(box).getByText("18 items")).toBeInTheDocument();
  expect(within(box).getByLabelText("Used by 18 items and 41 document lines")).toBeInTheDocument();
  expect(screen.getByRole("region", { name: "Mass" })).toBeInTheDocument();
  expect(screen.getAllByText("1 kg = 1000 g", { selector: "td" })).toHaveLength(2);
  expect(screen.getAllByRole("table")).toHaveLength(4);
});

test("chips and search filter the catalogue", async () => {
  serve();
  const user = userEvent.setup();
  renderWithIntl(<UnitsScreen org={ORG} />);
  await screen.findByRole("region", { name: "Count" });
  await user.click(screen.getByRole("button", { name: "Mass 2" }));
  expect(screen.queryByRole("region", { name: "Count" })).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "All 8" }));
  await user.type(screen.getByRole("searchbox", { name: "Search units" }), "hour");
  expect(screen.getAllByRole("table")).toHaveLength(1);
  expect(screen.getByRole("region", { name: "Time" })).toBeInTheDocument();
});

test("add a unit with its French name", async () => {
  const sent = serve();
  const user = userEvent.setup();
  renderWithIntl(<UnitsScreen org={ORG} />);
  await screen.findByRole("region", { name: "Count" });
  await user.click(screen.getByRole("button", { name: "Add unit" }));
  await user.type(screen.getByLabelText("Code"), "plt");
  await user.type(screen.getByLabelText("Name"), "Pallet");
  await user.type(screen.getByLabelText("French name"), "Palette");
  await user.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("plt saved."));
  expect(sent[0]).toMatchObject({
    method: "POST",
    body: { code: "plt", name_i18n: { "en-ca": "Pallet", "fr-ca": "Palette" }, dimension: "count" },
  });
});

test("a unit in use can't be deleted: the server says why", async () => {
  serve();
  const user = userEvent.setup();
  renderWithIntl(<UnitsScreen org={ORG} />);
  await screen.findByRole("region", { name: "Count" });
  await user.click(screen.getByRole("button", { name: "Delete box" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(IN_USE);
});

test("a default unit keeps its code when edited", async () => {
  serve();
  const user = userEvent.setup();
  renderWithIntl(<UnitsScreen org={ORG} />);
  await screen.findByRole("region", { name: "Count" });
  await user.click(screen.getByRole("button", { name: "Edit box" }));
  expect(screen.getByLabelText("Code")).toHaveAttribute("readonly");
  expect(screen.getByText("A default unit keeps its code; you can rename it.")).toBeInTheDocument();
});
