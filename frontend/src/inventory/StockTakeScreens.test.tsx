import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { StockTake, StockTakeLine } from "./reorderApi";
import { findLine, signed, step, StockTakeList, StockTakeScreen } from "./StockTakeScreens";

/**
 * H-07-T14 — stock-take screens: the list and "New stock take"; counting (blind: no system
 * quantities; the find field adds one to the scanned line; −/+ steppers; "Save counts" and
 * "Submit count" post the counts); the variance review with approve blocked for the counter
 * (segregation of duties) and allowed otherwise; the camera scanner adds a scanned line.
 */
afterEach(() => vi.unstubAllGlobals());
beforeAll(() => {
  // Radix Select in jsdom: pointer capture and scrolling are not implemented.
  Element.prototype.hasPointerCapture = () => false;
  Element.prototype.releasePointerCapture = () => undefined;
  Element.prototype.scrollIntoView = () => undefined;
});

const ORG = "acme";
const ID = "44444444-4444-4444-8444-444444444444";
const MAIN = { id: "main", code: "MAIN", name: "Main Warehouse" };
const line = (over: Partial<StockTakeLine>): StockTakeLine => ({
  id: "l1",
  position: 0,
  item: {
    id: "i1",
    code: "CH-100",
    name: "Oak dining chair",
    sku: "SKU-CH",
    base_unit: "ea",
    barcode: "0628233456789",
    tracking_mode: "none",
  },
  batch: null,
  serial: null,
  snapshot_qty: null,
  counted_qty: null,
  counted_by: null,
  counted_at: null,
  moved_qty: null,
  expected_qty: null,
  variance: null,
  ...over,
});
const stain = line({
  id: "l2",
  position: 1,
  item: {
    id: "i2",
    code: "PT-500",
    name: "Wood stain",
    sku: null,
    base_unit: "ea",
    barcode: "",
    tracking_mode: "batch",
  },
  batch: { id: "b1", number: "L-2311" },
});
const TAKE: StockTake = {
  id: ID,
  number: "ST-0004",
  status: "counting",
  location: MAIN,
  blind: true,
  started_at: "2026-12-01T09:02:00Z",
  submitted_at: null,
  approved_at: null,
  created_at: "2026-12-01T09:00:00Z",
  notes: "",
  version: 2,
  started_by: "Sam Reyes",
  submitted_by: null,
  approved_by: null,
  cancelled_at: null,
  adjustment: null,
  show_system: false,
  can_approve: false,
  summary: { lines: 2, counted: 0, variances: null },
  lines: [line({}), stain],
};

function serve(handler: (url: string, method: string, body: unknown) => unknown) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        const answer = handler(url, method, body);
        return (answer as { status?: number; body: unknown }) ?? { body: TAKE };
      }),
    ),
  );
  return calls;
}

test("helpers: find by code, SKU, barcode, batch; steppers; signs", () => {
  const lines = [line({}), stain];
  expect(findLine(lines, "ch-100")?.id).toBe("l1");
  expect(findLine(lines, "SKU-CH")?.id).toBe("l1");
  expect(findLine(lines, "0628233456789")?.id).toBe("l1");
  expect(findLine(lines, "L-2311")?.id).toBe("l2");
  expect(findLine(lines, "nope")).toBeUndefined();
  expect([step("", 1), step("2", -1), step("0", -1), step("1.5", 1)]).toEqual([
    "1",
    "1",
    "0",
    "2.5",
  ]);
  expect([signed("2"), signed("-1"), signed("0"), signed(null)]).toEqual(["+2", "-1", "0", ""]);
});

test("list: empty state and new stock take", async () => {
  const user = userEvent.setup();
  const navigate = vi.fn();
  const calls = serve((url, method) => {
    if (url.includes("/locations"))
      return { body: { results: [{ ...MAIN, status: "active" }], counts: {} } };
    if (method === "POST") return { status: 201, body: { ...TAKE, status: "draft", number: "" } };
    return { body: { count: 0, counts: {}, results: [] } };
  });
  renderWithIntl(<StockTakeList org={ORG} navigate={navigate} />);
  expect(await screen.findByText("No stock takes yet")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "New stock take" }));
  const dialog = await screen.findByRole("dialog", { name: "New stock take" });
  await user.click(within(dialog).getByRole("combobox", { name: "Location" }));
  await user.click(await screen.findByRole("option", { name: "MAIN · Main Warehouse" }));
  await user.click(within(dialog).getByRole("button", { name: "Create" }));
  await waitFor(() =>
    expect(navigate).toHaveBeenCalledWith(`/o/${ORG}/inventory/stock-takes/${ID}`),
  );
  expect(calls.find((c) => c.method === "POST")!.body).toEqual({ location: "main", blind: true });
});

test("counting: blind, find field adds one, steppers, save and submit", async () => {
  const user = userEvent.setup();
  const calls = serve((url, method) => {
    if (url.endsWith("/submit"))
      return {
        body: {
          ...TAKE,
          status: "submitted",
          show_system: true,
          lines: [
            line({
              snapshot_qty: "14",
              moved_qty: "-2",
              expected_qty: "12",
              counted_qty: "2",
              variance: "-10",
            }),
            {
              ...stain,
              snapshot_qty: "8",
              moved_qty: "0",
              expected_qty: "8",
              counted_qty: "8",
              variance: "0",
            },
          ],
        },
      };
    if (method === "POST") return { body: TAKE };
    return { body: TAKE };
  });
  renderWithIntl(<StockTakeScreen org={ORG} id={ID} />);
  expect(await screen.findByText("ST-0004 · Main Warehouse")).toBeInTheDocument();
  expect(screen.getByText("Blind count")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Print count sheet (PDF)" })).toHaveAttribute(
    "href",
    `/api/v1/o/${ORG}/inventory/stock-takes/${ID}/sheet`,
  );
  expect(screen.queryByText(/^System /)).toBeNull();
  const find = screen.getByLabelText("Scan or type item, SKU, barcode, batch or serial");
  await user.type(find, "0628233456789{Enter}");
  await user.type(find, "CH-100{Enter}");
  const chair = screen.getByLabelText("Counted CH-100 Oak dining chair");
  expect(chair).toHaveValue("2");
  expect(chair).toHaveFocus();
  expect(screen.getByRole("status")).toHaveTextContent("CH-100 Oak dining chair: 2");
  await user.type(find, "XX-1{Enter}");
  expect(screen.getByRole("status")).toHaveTextContent("XX-1 isn't on this count.");
  await user.click(
    screen.getByRole("button", { name: "One more PT-500 Wood stain · batch L-2311" }),
  );
  await user.click(
    screen.getByRole("button", { name: "One less PT-500 Wood stain · batch L-2311" }),
  );
  const stainField = screen.getByLabelText("Counted PT-500 Wood stain · batch L-2311");
  expect(stainField).toHaveValue("0");
  await user.clear(stainField);
  await user.type(stainField, "8");
  expect(screen.getByText("2 of 2 counted")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Submit count" }));
  await waitFor(() => expect(screen.getByText("Variance")).toBeInTheDocument());
  const count = calls.find((c) => c.url.endsWith("/count"))!;
  expect(count.body).toEqual({
    lines: [
      { id: "l1", counted_qty: "2" },
      { id: "l2", counted_qty: "8" },
    ],
  });
  expect(calls.find((c) => c.url.endsWith("/submit"))!.body).toEqual({ zero_uncounted: false });
  const review = screen.getByText("Variance").closest("table")!;
  expect(within(review).getByText("-10")).toHaveAttribute("data-variance", "-10");
  expect(screen.getByText(/someone else has to approve it/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Approve — post count adjustment" })).toBeDisabled();
});

test("review: another person approves; the adjustment link", async () => {
  const user = userEvent.setup();
  const submitted = {
    ...TAKE,
    status: "submitted" as const,
    show_system: true,
    can_approve: true,
    lines: [
      line({
        snapshot_qty: "14",
        moved_qty: "0",
        expected_qty: "14",
        counted_qty: "13",
        variance: "-1",
      }),
    ],
  };
  serve((url) =>
    url.endsWith("/approve")
      ? {
          body: {
            ...submitted,
            status: "approved",
            adjustment: { id: "adj1", number: "ADJ-0012" },
          },
        }
      : { body: submitted },
  );
  renderWithIntl(<StockTakeScreen org={ORG} id={ID} />);
  await user.click(await screen.findByRole("button", { name: "Approve — post count adjustment" }));
  expect(await screen.findByRole("link", { name: "Count adjustment ADJ-0012" })).toHaveAttribute(
    "href",
    `/o/${ORG}/inventory/adjustments/adj1`,
  );
});

test("camera scan adds one to the scanned line", async () => {
  const user = userEvent.setup();
  serve(() => ({ body: TAKE }));
  let served = false;
  const scan = vi.fn(async () => {
    if (served) return new Promise<string | null>(() => undefined);
    served = true;
    return "L-2311";
  });
  renderWithIntl(<StockTakeScreen org={ORG} id={ID} scan={scan} />);
  await user.click(await screen.findByRole("button", { name: "Scan with camera" }));
  await waitFor(() =>
    expect(screen.getByLabelText("Counted PT-500 Wood stain · batch L-2311")).toHaveValue("1"),
  );
});
