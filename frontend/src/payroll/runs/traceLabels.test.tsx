import { screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { IntlWrapper, renderWithIntl } from "@/test/intl";

import frCA from "../../../messages/fr-CA.json";
import { explanation, LINE_MAYA } from "./explainFixtures";
import { ExplainDrawer } from "./ExplainDrawer";
import { RUN_ID } from "./fixtures";
import { LABELLED_VARIABLES, QUEBEC_VARIABLES, variableLabel } from "./traceLabels";

/**
 * N-04-T27 — trace labels: every variable of "Explain this deduction" named in words, in en-CA
 * and fr-CA (Quebec provincial tax with Revenu Québec's letters); the drawer in French.
 */
afterEach(() => vi.unstubAllGlobals());

const en = (d: { defaultMessage: string }) => d.defaultMessage;

it("labels variables by step and province", () => {
  const fm = en as never;
  expect(variableLabel(fm, "cpp", "PI")).toBe("Pensionable earnings of the pay");
  expect(variableLabel(fm, "federal", "K4")).toBe("Canada employment credit");
  expect(variableLabel(fm, "provincial", "V2", "ON")).toBe("Ontario Health Premium");
  // Y: dependants reduction elsewhere, the annual tax in Quebec.
  expect(variableLabel(fm, "provincial", "Y", "BC")).toBe("Tax reduction for dependants");
  expect(variableLabel(fm, "provincial", "Y", "QC")).toBe("Annual Quebec tax");
  expect(variableLabel(fm, "provincial", "I", "QC")).toBe("Annual taxable income (Quebec)");
  expect(variableLabel(fm, "inputs", "federal.per_period")).toBe("Per-pay amount after rounding");
  expect(variableLabel(fm, "cpp", "unknown_variable")).toBeNull();
});

it("every label has a real French translation", () => {
  const trace = (frCA as { payroll: { trace: Record<string, string> } }).payroll.trace;
  const ids = Object.keys(trace);
  expect(ids.length).toBe(LABELLED_VARIABLES.length + QUEBEC_VARIABLES.length + 1);
  expect(trace.pi).toBe("Gains ouvrant droit à pension de la paie");
  expect(trace.qcY).toBe("Impôt annuel du Québec");
});

it("the drawer reads in French", async () => {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: explanation() }))));
  renderWithIntl(
    <IntlWrapper locale="fr-CA" messages={frCA}>
      <ExplainDrawer
        org="org-1"
        runId={RUN_ID}
        target={{ lineId: LINE_MAYA, worker: "Maya Chen", focus: "pension" }}
        onClose={() => {}}
      />
    </IntlWrapper>,
  );
  const drawer = await screen.findByRole("dialog", {
    name: "Expliquer cette retenue — Maya Chen · RPC / RRQ",
  });
  const pi = await within(drawer).findByText("Gains ouvrant droit à pension de la paie");
  expect(pi.closest("tr")!.textContent!.replace(/\s/g, " ")).toContain("2 615,38");
  expect(within(drawer).getByText("Exemption de base de la paie")).toBeInTheDocument();
  expect(within(drawer).getByRole("heading", { name: "Étape par étape" })).toBeInTheDocument();
});
