import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { ExpiryChip, daysUntil } from "./ExpiryChip";
import type { TrackingValue } from "./trackingApi";
import {
  TrackingCell,
  TrackingDialog,
  cleanTracking,
  lineQty,
  mergeSerials,
  parseSerials,
  rangeSerials,
  trackingTotal,
} from "./TrackingPicker";

/**
 * H-06-T11 — the batch / serial picker: paste many, the range generator, scan (camera reader
 * replaced), duplicates dropped and named, the count against the line quantity, FEFO suggestion
 * from the API with expiry chips, and the cell's summary.
 */
afterEach(() => vi.unstubAllGlobals());

const SAW = { id: "saw", code: "SAW-9", name: "Mitre saw", tracking_mode: "serial" as const };
const STAIN = { id: "stain", code: "PT-500", name: "Wood stain", tracking_mode: "batch" as const };

describe("helpers", () => {
  it("parses pasted serials on any separator and generates ranges", () => {
    expect(parseSerials("SN-1\nSN-2, SN-3;SN-4\tSN-5  SN-6\r\n")).toEqual([
      "SN-1",
      "SN-2",
      "SN-3",
      "SN-4",
      "SN-5",
      "SN-6",
    ]);
    const range = rangeSerials("SN-", 1, 100, 3);
    expect(range).toHaveLength(100);
    expect([range?.[0], range?.[99]]).toEqual(["SN-001", "SN-100"]);
    expect(rangeSerials("A", 5, 4, 0)).toBeNull();
    expect(rangeSerials("A", 1, 20000, 0)).toBeNull();
    expect(mergeSerials(["A", "B"], ["B", "C", "C"])).toEqual({
      serials: ["A", "B", "C"],
      duplicates: ["B", "C"],
    });
  });

  it("totals, quantities and the cleaned value sent to the server", () => {
    expect(trackingTotal({ serials: ["A", "B"] })).toBe(2);
    expect(
      trackingTotal({
        batches: [
          { number: "L", qty: "2.5" },
          { number: "M", qty: "1" },
        ],
      }),
    ).toBe(3.5);
    expect(lineQty("−3")).toBe(-3);
    expect(
      cleanTracking({
        batches: [
          { number: " L-1 ", qty: "2", mfg_date: "", expiry_date: "2027-01-01" },
          { number: "", qty: "" },
        ],
      }),
    ).toEqual({
      batches: [{ number: "L-1", qty: "2", expiry_date: "2027-01-01" }],
    });
    expect(cleanTracking({ batches: [{ number: "", qty: "" }] })).toBeNull();
    expect(daysUntil("2026-12-20", "2026-12-02")).toBe(18);
  });
});

describe("TrackingCell", () => {
  it("shows the count until it matches the quantity", () => {
    const open = vi.fn();
    const { rerender } = renderWithIntl(
      <TrackingCell
        id="c"
        label="Line 1"
        item={SAW}
        quantity="3"
        value={{ serials: ["A"] }}
        onOpen={open}
      />,
    );
    const button = screen.getByRole("button", { name: /Pick serials \(1 of 3\).*Ctrl\+B/ });
    expect(button).toHaveAttribute("data-tracking-cell", "incomplete");
    fireEvent.click(button);
    expect(open).toHaveBeenCalled();
    rerender(
      <TrackingCell
        id="c"
        label="Line 1"
        item={SAW}
        quantity="2"
        value={{ serials: ["A", "B"] }}
        onOpen={open}
      />,
    );
    expect(screen.getByRole("button")).toHaveTextContent("2 serials");
  });
});

function serialDialog(
  onDone: (v: TrackingValue | null) => void,
  scan?: () => Promise<string | null>,
) {
  return renderWithIntl(
    <TrackingDialog
      org="acme"
      open
      item={SAW}
      quantity={100}
      location="main"
      date="2026-12-02"
      value={undefined}
      onClose={() => undefined}
      onDone={onDone}
      scan={scan}
    />,
  );
}

describe("TrackingDialog — serials", () => {
  it("takes 100 pasted serials, drops duplicates and sends them", async () => {
    const done = vi.fn();
    serialDialog(done);
    const box = screen.getByLabelText(/Paste many/);
    const numbers = Array.from({ length: 100 }, (_, i) => `SN-${String(i + 1).padStart(3, "0")}`);
    fireEvent.change(box, { target: { value: [...numbers, "SN-001"].join("\n") } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(screen.getByRole("status")).toHaveTextContent("100 of 100");
    expect(screen.getByText(/Already in the list, not added again: SN-001/)).toBeInTheDocument();
    expect(
      within(screen.getByRole("list", { name: "Chosen serial numbers" })).getAllByRole("listitem"),
    ).toHaveLength(100);
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(done).toHaveBeenCalledWith({ serials: numbers });
  });

  it("generates a range and removes a chip", async () => {
    const user = userEvent.setup();
    const done = vi.fn();
    serialDialog(done);
    const to = screen.getByLabelText("To");
    await user.type(to, "100");
    await user.click(screen.getByRole("button", { name: "Add range" }));
    expect(screen.getByRole("status")).toHaveTextContent("100 of 100");
    await user.click(screen.getByRole("button", { name: "Remove SN-050" }));
    expect(screen.getByRole("status")).toHaveTextContent("99 of 100");
    await user.clear(to);
    await user.type(to, "0");
    await user.click(screen.getByRole("button", { name: "Add range" }));
    expect(screen.getByRole("alert")).toHaveTextContent(/at most 10000/);
  });

  it("adds a serial per scan", async () => {
    const reads = ["SN-900", "SN-901"];
    const scan = vi.fn(
      () =>
        new Promise<string | null>((resolve) =>
          setTimeout(() => resolve(reads.shift() ?? null), 5),
        ),
    );
    serialDialog(() => undefined, scan);
    fireEvent.click(screen.getByRole("button", { name: "Scan" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("2 of 100"));
    expect(screen.getByText("SN-901")).toBeInTheDocument();
  });
});

describe("TrackingDialog — batches", () => {
  it("fills the first-expiry-first-out suggestion with expiry chips", async () => {
    const calls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url) => {
          calls.push(url);
          return {
            body: {
              item: "stain",
              location: { id: "main", code: "MAIN", name: "Main" },
              qty: "30",
              date: "2026-12-02",
              rows: [
                {
                  batch: { id: "b1", number: "L-2311", mfg_date: null, expiry_date: "2026-12-20" },
                  available: "20",
                  take: "20",
                  expiry_state: "soon",
                },
                {
                  batch: { id: "b2", number: "L-2402", mfg_date: null, expiry_date: "2027-03-01" },
                  available: "70",
                  take: "10",
                  expiry_state: "ok",
                },
              ],
              expired: [
                {
                  batch: { id: "b0", number: "L-2310", mfg_date: null, expiry_date: "2026-11-30" },
                  available: "6",
                  take: "0",
                  expiry_state: "expired",
                },
              ],
              shortfall: "0",
              expired_policy: "warn",
            },
          };
        }),
      ),
    );
    const done = vi.fn();
    renderWithIntl(
      <TrackingDialog
        org="acme"
        open
        item={STAIN}
        quantity={-30}
        location="main"
        date="2026-12-02"
        value={undefined}
        onClose={() => undefined}
        onDone={done}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Suggest (first expiry first)" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("30 of 30"));
    expect(calls[0]).toContain(
      "/inventory/batches/suggest?item=stain&location=main&qty=30&date=2026-12-02",
    );
    expect(screen.getByText("2026-12-20 · 18 days").closest("[data-expiry]")).toHaveAttribute(
      "data-expiry",
      "soon",
    );
    expect(screen.getByText(/Expired, skipped by the suggestion: L-2310/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(done).toHaveBeenCalledWith({
      batches: [
        { number: "L-2311", qty: "20" },
        { number: "L-2402", qty: "10" },
      ],
    });
  });

  it("asks a receipt for the batch number and dates", async () => {
    const user = userEvent.setup();
    const done = vi.fn();
    renderWithIntl(
      <TrackingDialog
        org="acme"
        open
        item={STAIN}
        quantity={5}
        location="main"
        date="2026-12-02"
        value={undefined}
        onClose={() => undefined}
        onDone={done}
      />,
    );
    expect(screen.queryByRole("button", { name: /Suggest/ })).not.toBeInTheDocument();
    await user.type(screen.getByRole("textbox", { name: "Batch, row 1" }), "L-9");
    fireEvent.change(screen.getByLabelText("Expiry, row 1"), { target: { value: "2027-06-01" } });
    await user.type(screen.getByRole("textbox", { name: "Quantity, row 1" }), "5");
    await user.click(screen.getByRole("button", { name: "Done" }));
    expect(done).toHaveBeenCalledWith({
      batches: [{ number: "L-9", qty: "5", expiry_date: "2027-06-01" }],
    });
  });
});

describe("ExpiryChip", () => {
  it("is red when expired, amber with the days when soon", () => {
    renderWithIntl(
      <>
        <ExpiryChip date="2026-11-30" state="expired" today="2026-12-02" />
        <ExpiryChip date="2026-12-20" state="soon" today="2026-12-02" />
        <ExpiryChip date={null} state="ok" today="2026-12-02" />
      </>,
    );
    expect(screen.getByText("Expired 2026-11-30").closest("[data-expiry]")).toHaveAttribute(
      "data-expiry",
      "expired",
    );
    expect(screen.getByText("2026-12-20 · 18 days").closest("[data-expiry]")).toHaveAttribute(
      "data-expiry",
      "soon",
    );
    expect(screen.getByText("No expiry")).toBeInTheDocument();
  });
});
