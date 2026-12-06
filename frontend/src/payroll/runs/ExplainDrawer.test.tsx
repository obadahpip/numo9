import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { isExplainShortcut, explainUrl } from "./explainApi";
import { explanation, explanationAtMaximum, LINE_MAYA } from "./explainFixtures";
import { ExplainDrawer, formatTraceValue, type ExplainTarget } from "./ExplainDrawer";
import { RUN_ID } from "./fixtures";

/**
 * N-04-T25 — the "Explain this deduction" drawer: every variable with its value, formula and the
 * tables (edition) used, the step of the ⓘ open first, maxima and warnings in words, the states
 * (not calculated, never calculated, stale, unavailable), the `E` shortcut rule, accessibility.
 */
afterEach(() => vi.unstubAllGlobals());

const URL = explainUrl("org-1", RUN_ID, LINE_MAYA);

function serve(body: unknown, status = 200) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        calls.push(url);
        return { status, body };
      }),
    ),
  );
  return calls;
}

const TAX: ExplainTarget = { lineId: LINE_MAYA, worker: "Maya Chen", focus: "tax" };

function open(target: ExplainTarget | null = TAX, onClose = vi.fn()) {
  renderWithIntl(<ExplainDrawer org="org-1" runId={RUN_ID} target={target} onClose={onClose} />);
  return onClose;
}

it("shows every variable with its value, formula, working and the edition; the tax steps open first", async () => {
  const calls = serve(explanation());
  open();
  const drawer = await screen.findByRole("dialog", {
    name: "Explain this deduction — Maya Chen · Income tax",
  });
  await within(drawer).findByText("T4127 July 2026");
  expect(calls).toContain(URL);
  // Details: edition, pay date, province, P.
  const details = drawer.querySelector('dl[aria-label="Calculation details"]')!;
  expect(details.textContent).toContain("December 11, 2026");
  expect(details.textContent).toContain("Pay periods a year (P)26");
  // Amounts in words, employee and employer.
  expect(drawer.querySelector('[data-explain-item="federal_tax"]')!.textContent).toBe(
    "Federal income tax$264.93",
  );
  expect(drawer.querySelector('[data-explain-item="ei_employer"]')!.textContent).toBe(
    "Employer EI$59.68",
  );
  // Steps in calculation order; the ⓘ's steps (federal, provincial) open, the others closed.
  const steps = [...drawer.querySelectorAll<HTMLDetailsElement>("[data-explain-step]")];
  expect(steps.map((s) => s.dataset.explainStep)).toEqual(["cpp", "ei", "federal", "provincial"]);
  expect(steps.map((s) => s.open)).toEqual([false, false, true, true]);
  expect(steps[2]!.querySelector("summary")!.textContent).toBe("Federal income tax — $264.93");
  expect(steps[3]!.querySelector("summary")!.textContent).toBe(
    "Provincial income tax (ON) — $117.17",
  );
  // A variable row: name, value in the locale, formula, working.
  const exemption = steps[0]!.querySelector('[data-explain-variable="exemption"]')!;
  expect(exemption.textContent).toContain("134.61");
  expect(exemption.textContent).toContain("3,500.00 ÷ 26");
  const rate = steps[2]!.querySelector('[data-explain-variable="R"]')!;
  expect(within(rate as HTMLElement).getByRole("cell", { name: "0.145" })).toBeInTheDocument();
  const a = steps[2]!.querySelector('[data-explain-variable="A"]')!;
  expect(a.textContent).toContain("66,135.84");
  expect(a.textContent).toContain(
    "A (annual taxable income) = P × (I − F − F2 − F5A − U1) − HD − F1",
  );
  // Notes and warnings in words.
  expect(steps[3]!.querySelector('[data-explain-note="people.td1.missing"]')!.textContent).toBe(
    "No TD1 on file: the basic personal amount was used (claim code 1).",
  );
  expect(within(drawer).getByRole("heading", { name: "To review" })).toBeInTheDocument();
  // Every step's table is captioned for screen readers.
  expect(
    within(drawer).getByRole("table", { name: "CPP contribution: variables, values and formulas" }),
  ).toBeInTheDocument();
  await expectNoAxeViolations(document.body);
});

it("opens all steps on request; a pension ⓘ opens the CPP step", async () => {
  serve(explanation());
  open({ ...TAX, focus: "pension" });
  const drawer = await screen.findByRole("dialog");
  await within(drawer).findByText("T4127 July 2026");
  const steps = () => [...drawer.querySelectorAll<HTMLDetailsElement>("[data-explain-step]")];
  expect(steps().map((s) => s.open)).toEqual([true, false, false, false]);
  await userEvent.click(within(drawer).getByRole("button", { name: "Open all steps" }));
  expect(steps().every((s) => s.open)).toBe(true);
});

it("names a maximum reached on this run with the §3.5 sentence", async () => {
  serve(explanationAtMaximum());
  open({ ...TAX, focus: "pension" });
  const drawer = await screen.findByRole("dialog");
  const row = await waitFor(() => {
    const found = drawer.querySelector('[data-explain-max="cpp"]');
    expect(found).not.toBeNull();
    return found!;
  });
  expect(row.textContent).toContain("CPP max reached");
  expect(row.textContent).toContain(
    "Maya Chen reached the 2026 CPP maximum (4,230.45) on this run. No CPP is deducted for the rest of 2026.",
  );
});

it("says when the line wasn't calculated, the run never was, or changed since", async () => {
  serve(
    explanation({
      status: "not_calculated",
      reason: "payroll.calc.no_edition",
      message: "No payroll tables are in force for Dec 11, 2026.",
      steps: [],
      items: [],
    }),
  );
  open();
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "No payroll tables are in force for Dec 11, 2026.",
  );
});

it("never calculated and stale", async () => {
  serve(explanation({ status: "never_calculated", steps: [], items: [] }));
  const { unmount } = renderWithIntl(
    <ExplainDrawer org="org-1" runId={RUN_ID} target={TAX} onClose={() => {}} />,
  );
  expect(await screen.findByText(/This run hasn't been calculated yet/)).toBeInTheDocument();
  unmount();
  serve(explanation({ run: { ...explanation().run, stale: true } }));
  open();
  expect(
    await screen.findByText(
      "This run changed after it was calculated. Recalculate to refresh this explanation.",
    ),
  ).toBeInTheDocument();
});

it("an error is said, and Esc closes the drawer", async () => {
  serve({ detail: "boom" }, 500);
  const onClose = open();
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "The calculation can't be shown right now.",
  );
  await userEvent.keyboard("{Escape}");
  expect(onClose).toHaveBeenCalled();
});

it("closed: nothing is fetched", () => {
  const calls = serve(explanation());
  open(null);
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(calls).toEqual([]);
});

it("E opens the drawer only as a plain key outside fields", () => {
  const div = document.createElement("div");
  const input = document.createElement("input");
  const base = { ctrlKey: false, metaKey: false, altKey: false };
  expect(isExplainShortcut({ ...base, key: "e", target: div })).toBe(true);
  expect(isExplainShortcut({ ...base, key: "E", target: div })).toBe(true);
  expect(isExplainShortcut({ ...base, key: "e", target: input })).toBe(false);
  expect(isExplainShortcut({ ...base, key: "e", ctrlKey: true, target: div })).toBe(false);
  expect(isExplainShortcut({ ...base, key: "x", target: div })).toBe(false);
});

it("formats values in the locale, keeping a rate's precision", () => {
  const fm = ((d: { defaultMessage: string }) => d.defaultMessage) as never;
  const value = (v: string | number | boolean | null, type: string) =>
    formatTraceValue(fm, "fr-CA", {
      step: "cpp",
      variable: "x",
      value: v,
      type: type as never,
      formula: "",
      edition: "",
      working: "",
      note: "",
    }).replace(/\s/g, " ");
  expect(value("0.0595", "decimal")).toBe("0,0595");
  expect(value("4230.45", "decimal")).toBe("4 230,45");
  expect(value("2246.775000", "decimal")).toBe("2 246,775");
  expect(value(26, "int")).toBe("26");
  expect(value(null, "null")).toBe("—");
  expect(value(true, "bool")).toBe("Yes");
});
