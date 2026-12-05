import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { addDays, ApplyStep } from "./ApplyStep";
import type { ScenarioSummary } from "./pricingApi";
import { scenario } from "./pricingFixtures";
import { ScenarioCompare } from "./ScenarioCompare";
import { ScenarioListPage } from "./ScenarioPage";

/** H-12-T13 — compare up to 3 scenarios (selection capped at 3 with the reason, best Δ CM named,
 * baselines-differ note) and the apply step (explicit price list and date, preview old → new,
 * warnings repeated, apply with the result and the audit link); axe. */
const ORG = "acme";
const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

const summary = (id: string, name: string, delta: string, over: Partial<ScenarioSummary> = {}) => {
  const full: Partial<ReturnType<typeof scenario>> = scenario({ id, name });
  delete full.lines;
  delete full.disclaimer;
  const rest = full as ScenarioSummary;
  return {
    ...rest,
    totals: { ...rest.totals, delta_cm: delta, warnings: delta.startsWith("-") ? 1 : 0 },
    ...over,
  };
};
const LIST = [
  summary("a", "Winter markdown", "-12.88"),
  summary("b", "Lamps clearance", "-178.51"),
  summary("c", "Price rise", "+96.00"),
  summary("d", "Old test", "0.00", { status: "discarded" }),
];

function serve(calls: { url: string; init?: RequestInit }[]) {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        calls.push({ url, init });
        if (url.includes("/price-scenarios/compare"))
          return {
            body: {
              scenarios: [
                LIST[0],
                LIST[2],
                { ...LIST[1], baseline: { from: "2026-09-01", to: "2026-10-31" } },
              ],
              best: "c",
              disclaimer: "Projections are estimates … not forecasts.",
            },
          };
        if (url.endsWith("/price-scenarios")) return { body: { results: LIST } };
        if (url.endsWith("/price-lists"))
          return {
            body: {
              results: [
                { id: "pl-retail", name: "Retail", currency: "CAD", is_default: true },
                { id: "pl-whole", name: "Wholesale", currency: "CAD", is_default: false },
              ],
            },
          };
        if (url.endsWith("/apply")) {
          const body = JSON.parse(String(init!.body));
          const applied = !body.preview;
          return {
            body: {
              applied,
              counts: { changed: 1, new: 1, skipped: 0, failed: 0 },
              rows: [
                { item: { id: "i-chair", code: "CH-100", name: "Oak dining chair" },
                  outcome: applied ? "changed" : "will_change", old_price: "120.00",
                  new_price: "107.99", from: body.effective_from, old_ends: "2027-01-03",
                  until: null, reason: "", warnings: [] },
                { item: { id: "i-lamp", code: "LMP-30", name: "Brass floor lamp" },
                  outcome: applied ? "new" : "will_add", old_price: null, new_price: "64.99",
                  from: body.effective_from, old_ends: null, until: null, reason: "",
                  warnings: ["below_landed_cost"] },
              ],
              ...(applied ? { audit_batch: "batch-1" } : {}),
            },
          }; // prettier-ignore
        }
        return { body: scenario({ status: "applied" }) };
      }),
    ),
  );
}

describe("compare (H-12-T13)", () => {
  it("caps the selection at 3 with the reason and opens the compare view", async () => {
    serve([]);
    const user = userEvent.setup();
    const { container } = renderWithIntl(<ScenarioListPage org={ORG} preselected={["a"]} />);
    await screen.findByTestId("scenario-list");
    expect(screen.getByRole("checkbox", { name: "Compare Winter markdown" })).toBeChecked();
    expect(screen.getByRole("button", { name: "Compare (1)" })).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: "Compare Lamps clearance" }));
    await user.click(screen.getByRole("checkbox", { name: "Compare Price rise" }));
    expect(screen.getByRole("checkbox", { name: "Compare Old test" })).toBeDisabled();
    expect(screen.getByText(/at most 3 scenarios/)).toBeInTheDocument();
    await expectNoAxeViolations(container);
    await user.click(screen.getByRole("button", { name: "Compare (3)" }));
    expect(push).toHaveBeenCalledWith(`/o/${ORG}/inventory/pricing/scenarios/compare?ids=a,b,c`);
  });

  it("shows the scenarios beside the baseline with the best one named", async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    serve(calls);
    const { container } = renderWithIntl(<ScenarioCompare org={ORG} ids={["a", "c", "b"]} />);
    const table = await screen.findByTestId("compare-table");
    expect(calls[0]!.url).toContain("/price-scenarios/compare?ids=a%2Cc%2Cb");
    const best = table.querySelector("th[data-column='c']") as HTMLElement;
    expect(within(best).getByText("Highest contribution margin")).toBeInTheDocument();
    const delta = table.querySelector("tr[data-row='delta-cm']") as HTMLElement;
    expect(within(delta).getByText("+$96.00")).toBeInTheDocument();
    expect(within(delta).getByText("−$178.51")).toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent("different baseline periods");
    expect(screen.getByRole("link", { name: "Apply Price rise…" })).toHaveAttribute(
      "href",
      `/o/${ORG}/inventory/pricing/scenarios/c?apply=1`,
    );
    expect(screen.getByTestId("disclaimer")).toHaveTextContent("not forecasts");
    await expectNoAxeViolations(container);
  });
});

describe("ApplyStep (H-12-T13)", () => {
  it("previews old → new without writing, then applies with the audit link", async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    serve(calls);
    const onApplied = vi.fn();
    const user = userEvent.setup();
    renderWithIntl(
      <ApplyStep org={ORG} scenario={scenario()} onApplied={onApplied} today="2027-01-03" />,
    );
    expect(addDays("2027-01-03", 1)).toBe("2027-01-04");
    expect(addDays("2027-03-01", -1)).toBe("2027-02-28");
    await user.click(screen.getByRole("button", { name: "Apply…" }));
    const dialog = await screen.findByRole("dialog", { name: "Apply scenario to a price list" });
    expect(within(dialog).getByTestId("old-end")).toHaveTextContent("Old prices end 2027-01-03.");
    expect(within(dialog).getByRole("button", { name: "Nothing to apply" })).toBeDisabled();
    await user.click(within(dialog).getByRole("button", { name: "Preview" }));
    const preview = await within(dialog).findByTestId("apply-preview");
    const chair = preview.querySelector("tr[data-apply='CH-100']") as HTMLElement;
    expect(within(chair).getByText("$120.00")).toBeInTheDocument();
    expect(within(chair).getByText("$107.99")).toBeInTheDocument();
    expect(within(chair).getByText("will change")).toBeInTheDocument();
    const lamp = preview.querySelector("tr[data-apply='LMP-30']") as HTMLElement;
    expect(within(lamp).getByText("— (no price in this list)")).toBeInTheDocument();
    expect(within(dialog).getByRole("note")).toHaveTextContent("1 line has guard-rail warnings");
    const previewCall = calls.find((c) => c.url.endsWith("/apply"))!;
    expect(JSON.parse(String(previewCall.init!.body))).toEqual({
      price_list: "pl-retail",
      effective_from: "2027-01-04",
      preview: true,
    });
    await expectNoAxeViolations(dialog);
    await user.click(within(dialog).getByRole("button", { name: "Apply 2 prices" }));
    expect(await within(dialog).findByTestId("apply-done")).toHaveTextContent(
      "Applied to Retail from 2027-01-04: 1 changed, 1 added, 0 skipped, 0 failed.",
    );
    expect(within(dialog).getByRole("link", { name: "Open the audit log" })).toHaveAttribute(
      "href",
      `/o/${ORG}/settings/audit-log?batch=batch-1`,
    );
    const applyCall = calls.filter((c) => c.url.endsWith("/apply")).at(-1)!;
    expect(JSON.parse(String(applyCall.init!.body)).preview).toBe(false);
    expect(onApplied).toHaveBeenCalled();
  });
});

describe("ApplyStep background job (H-12-T15)", () => {
  it("follows a large apply's job to its per-row result", async () => {
    let polls = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url) => {
          if (url.endsWith("/price-lists"))
            return {
              body: {
                results: [{ id: "pl-retail", name: "Retail", currency: "CAD", is_default: true }],
              },
            };
          if (url.endsWith("/apply"))
            return {
              status: 202,
              body: { applied: false, counts: null, rows: [],
                job: { id: "job-1", status: "queued", done: false, progress: { done: 0, total: null } } },
            }; // prettier-ignore
          if (url.includes("/apply/job-1")) {
            polls += 1;
            const done = polls > 1;
            return {
              body: {
                applied: done, audit_batch: done ? "batch-9" : null,
                counts: done ? { changed: 999, new: 0, skipped: 1, failed: 0 } : null,
                rows: [],
                job: { id: "job-1", status: done ? "succeeded" : "running", done,
                  progress: { done: done ? 1000 : 450, total: 1000 } },
              },
            }; // prettier-ignore
          }
          return { body: scenario({ status: "applied" }) };
        }),
      ),
    );
    const user = userEvent.setup();
    renderWithIntl(
      <ApplyStep
        org={ORG}
        scenario={scenario()}
        onApplied={vi.fn()}
        today="2027-01-03"
        pollMs={1}
      />,
    );
    await user.click(screen.getByRole("button", { name: "Apply…" }));
    const dialog = await screen.findByRole("dialog", { name: "Apply scenario to a price list" });
    // A preview first (the mock answers 202 for every apply call: the job path).
    await user.click(within(dialog).getByRole("button", { name: "Preview" }));
    expect(await within(dialog).findByTestId("apply-done")).toHaveTextContent(
      "999 changed, 0 added, 1 skipped, 0 failed",
    );
    expect(polls).toBe(2);
    expect(within(dialog).getByRole("link", { name: "Open the audit log" })).toHaveAttribute(
      "href",
      `/o/${ORG}/settings/audit-log?batch=batch-9`,
    );
  });
});
