import { render, screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { IntlWrapper } from "@/test/intl";

import enCA from "../../messages/en-CA.json";
import frCA from "../../messages/fr-CA.json";
import { GIGI, ORG, workerPage, workerRow } from "./fixtures";
import { WorkerList } from "./WorkerList";

/**
 * M-01-T16 / M-02-T12 — en-CA / fr-CA for every M-01 and M-02 message: each people.* key exists in both catalogues
 * and is translated (the few words spelled the same in both languages excepted); the employee
 * list renders in Canadian French (NAS, statuses, provinces).
 */
afterEach(() => vi.unstubAllGlobals());

type Tree = { [key: string]: string | Tree };

function flat(tree: Tree, prefix = ""): Record<string, string> {
  return Object.entries(tree).reduce<Record<string, string>>((all, [key, value]) => {
    const id = prefix ? `${prefix}.${key}` : key;
    return typeof value === "string" ? { ...all, [id]: value } : { ...all, ...flat(value, id) };
  }, {});
}

const SAME_IN_BOTH = new Set([
  "people.list.province",
  "people.list.provinceFilter",
  "people.list.type",
  "people.list.sortName",
  "people.profile.historyProvince",
  "people.profile.period",
  "people.profile.province",
  "people.wizard.type",
  // M-02-T12
  "people.departments.code",
  "people.departments.gradeRange",
  "people.departments.region",
  "people.orgChart.card",
  "people.orgChart.listItem",
  "people.assignment.summary",
  // N-11-T09 / T10: icons + the title, "{name}, version {version}", "Classification"
  "people.classification.factorItem",
  "people.classification.setVersion",
  "people.classification.badge.column",
  // M-04-T11: "{name} · {date}"
  "people.onboarding.checklist.doneBy",
  // M-04-T12: "{form} {year}"
  "people.onboarding.td1.form",
  // M-04-T09: "{code} — {name}", "✓ 1 Last day…"
  "people.onboarding.offboarding.reasonOption",
  "people.onboarding.offboarding.stepItem",
]);

it("translates every M-01 message to Canadian French", () => {
  const en = flat(enCA as Tree);
  const fr = flat(frCA as Tree);
  const keys = Object.keys(en).filter(
    (k) =>
      k.startsWith("people.") ||
      ["routes.employees", "routes.departments", "routes.orgChart"].includes(k),
  );
  expect(keys.length).toBeGreaterThan(260);
  const untranslated = keys.filter(
    (k) => fr[k] === undefined || (fr[k] === en[k] && !SAME_IN_BOTH.has(k)),
  );
  expect(untranslated).toEqual([]);
});

it("renders the employee list in French", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) =>
        url.includes("/views") ? { body: [] } : { body: workerPage([workerRow(), GIGI]) },
      ),
    ),
  );
  render(
    <IntlWrapper locale="fr-CA" messages={frCA}>
      <WorkerList org={ORG} />
    </IntlWrapper>,
  );
  expect(await screen.findByRole("heading", { name: "Employés", level: 1 })).toBeInTheDocument();
  const grid = await screen.findByRole("grid", { name: "Travailleurs" });
  expect(within(grid).getByText("NAS")).toBeInTheDocument();
  expect(within(grid).getByText("En congé")).toBeInTheDocument();
  expect(within(grid).getByText("Dépôt direct")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Exporter en CSV" })).toBeInTheDocument();
});
