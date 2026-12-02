import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { vi } from "vitest";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { renderWithIntl } from "@/test/intl";

import type { CCAClass } from "./api";
import { CCAClassPicker, classFilter, inForce } from "./CCAClassPicker";
import { CLASSES, ORG, ccaClass, serveJson } from "./fixtures";

/**
 * I-01-T18 — the CCA class picker: search by number or description, the rate badge and the
 * rule, and the effective-date filter — an expired class is not offered for a later in-service
 * date, even when the server's list has it.
 */
afterEach(() => vi.unstubAllGlobals());

function serve() {
  const asked: URL[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw) => {
        const url = new URL(raw, "http://x");
        asked.push(url);
        return { body: { results: CLASSES } }; // every version, expired ones too
      }),
    ),
  );
  return asked;
}

function Harness({ on, onPick }: { on: string; onPick?: (c: CCAClass | null) => void }) {
  const [value, setValue] = useState("");
  return (
    <CCAClassPicker
      org={ORG}
      label="CCA class"
      value={value}
      on={on}
      onChange={(chosen) => {
        setValue(chosen?.class_no ?? "");
        onPick?.(chosen);
      }}
    />
  );
}

it("does not offer an expired class on a later in-service date", async () => {
  const asked = serve();
  renderWithIntl(<Harness on="2026-07-01" />);
  const box = screen.getByRole("combobox", { name: "CCA class" });
  await waitFor(() => expect(asked.at(-1)?.searchParams.get("on")).toBe("2026-07-01"));
  await userEvent.click(box);
  const list = await screen.findByRole("listbox");
  const names = within(list)
    .getAllByRole("option")
    .map((o) => o.textContent ?? "");
  expect(names.some((n) => n.startsWith("Class 8 — furniture"))).toBe(true);
  expect(names.some((n) => n.includes("Class 53"))).toBe(false);
  expect(screen.getByText("Classes in force on 1 Jul 2026.")).toBeInTheDocument();
});

it("offers the class while it was in force", async () => {
  serve();
  renderWithIntl(<Harness on="2025-06-30" />);
  await userEvent.click(screen.getByRole("combobox", { name: "CCA class" }));
  const list = await screen.findByRole("listbox");
  expect(within(list).getByRole("option", { name: /Class 53/ })).toBeInTheDocument();
});

it("searches by number or description and shows the rate badge and rule", async () => {
  serve();
  const onPick = vi.fn();
  renderWithIntl(<Harness on="2026-07-01" onPick={onPick} />);
  const box = screen.getByRole("combobox", { name: "CCA class" });
  await userEvent.type(box, "50");
  const list = await screen.findByRole("listbox");
  const [only] = within(list).getAllByRole("option");
  expect(within(list).getAllByRole("option")).toHaveLength(1);
  expect(only).toHaveTextContent("Class 50 — computer hardware and systems software");
  expect(only).toHaveTextContent("55 %");
  expect(only).toHaveTextContent("55 % declining balance");
  await userEvent.clear(box);
  await userEvent.type(box, "vehicles");
  expect(within(await screen.findByRole("listbox")).getAllByRole("option")).toHaveLength(1);
  await userEvent.keyboard("{Enter}");
  expect(onPick).toHaveBeenLastCalledWith(expect.objectContaining({ class_no: "10" }));
  expect(
    screen.getByText("Class 10 — automotive equipment, vehicles · 30 % declining balance"),
  ).toBeInTheDocument();
  await expectNoAxeViolations();
});

it("matches class numbers exactly and checks dates as data", () => {
  const option = (classNo: string, label = `Class ${classNo}`) => ({
    value: classNo,
    label,
    keywords: classNo,
  });
  expect(classFilter(option("8"), "8")).toBe(true);
  expect(classFilter(option("1", "Class 1 — buildings acquired after 1987"), "8")).toBe(false);
  expect(classFilter(option("10.1"), "10")).toBe(true);
  expect(classFilter(option("10"), "10.1")).toBe(false);
  expect(classFilter(option("8"), "class 8")).toBe(true);
  const ended = ccaClass({ effective_from: "2016-01-01", effective_to: "2025-12-31" });
  expect(inForce(ended, "2025-12-31")).toBe(true);
  expect(inForce(ended, "2026-01-01")).toBe(false);
  expect(inForce(ccaClass(), "2026-01-01")).toBe(true);
});
