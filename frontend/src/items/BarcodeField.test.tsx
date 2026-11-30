import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { BarcodeField, cleanBarcode, nativeDetector, scanOnce } from "./BarcodeField";
import { CHAIR, ORG, page, row, serveJson } from "./fixtures";

/**
 * H-01-T18 — the barcode field: a scanned EAN-13 (mocked `BarcodeDetector` and camera) fills the
 * field with its leading zeros; the camera's failure explains what to do; typing a barcode that
 * another item has warns before saving; the item's own barcode doesn't.
 */
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function Harness({ exclude, scan }: { exclude?: string; scan?: typeof scanOnce }) {
  const [value, setValue] = useState("");
  return (
    <BarcodeField
      org={ORG}
      id="barcode"
      label="Barcode"
      value={value}
      onChange={setValue}
      exclude={exclude}
      scan={scan}
    />
  );
}

function serveItems() {
  vi.stubGlobal(
    "fetch",
    vi.fn(serveJson(() => ({ body: page([row({ barcode: "0012345678905" })]) }))),
  );
}

it("a scanned EAN-13 fills the field, leading zeros kept (mocked detector)", async () => {
  serveItems();
  const track = { stop: vi.fn() };
  const stream = { getTracks: () => [track] } as unknown as MediaStream;
  vi.stubGlobal("navigator", {
    ...navigator,
    mediaDevices: { getUserMedia: vi.fn().mockResolvedValue(stream) },
  });
  const formats: string[][] = [];
  class FakeDetector {
    constructor(options?: { formats?: string[] }) {
      formats.push(options?.formats ?? []);
    }
    calls = 0;
    detect() {
      this.calls += 1;
      // Nothing in the first frames, then the code.
      return Promise.resolve(this.calls < 3 ? [] : [{ rawValue: "0 012345 678905" }]);
    }
  }
  vi.stubGlobal("BarcodeDetector", FakeDetector);
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
  expect(nativeDetector()).toBe(FakeDetector);

  renderWithIntl(<Harness exclude={CHAIR} />);
  await userEvent.click(screen.getByRole("button", { name: "Scan" }));
  expect(await screen.findByRole("dialog", { name: "Scan a barcode" })).toBeInTheDocument();
  await waitFor(() => expect(screen.getByLabelText("Barcode")).toHaveValue("0012345678905"));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(formats[0]).toContain("ean_13");
  expect(track.stop).toHaveBeenCalled();
});

it("explains what to do when the camera can't start", async () => {
  serveItems();
  const scan = vi.fn().mockRejectedValue(new Error("NotAllowedError"));
  renderWithIntl(<Harness scan={scan} />);
  await userEvent.click(screen.getByRole("button", { name: "Scan" }));
  expect(
    await screen.findByText(
      "Numo9 can't use the camera here. Allow camera access in the browser, or type the barcode.",
    ),
  ).toBeInTheDocument();
});

it("warns while typing a barcode another item has", async () => {
  serveItems();
  renderWithIntl(<Harness />);
  await userEvent.type(screen.getByLabelText("Barcode"), "0012345678905");
  expect(
    await screen.findByText(/CH-100 Oak dining chair already has this barcode/),
  ).toBeInTheDocument();
});

it("doesn't warn about the item's own barcode", async () => {
  serveItems();
  renderWithIntl(<Harness exclude={CHAIR} />);
  await userEvent.type(screen.getByLabelText("Barcode"), "0012345678905");
  await new Promise((resolve) => setTimeout(resolve, 500));
  expect(screen.queryByText(/already has this barcode/)).not.toBeInTheDocument();
});

it("keeps a barcode as text without spaces", () => {
  expect(cleanBarcode(" 0012 3456 78905 ")).toBe("0012345678905");
});
