import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { IntlWrapper, renderWithIntl } from "@/test/intl";
import { render } from "@testing-library/react";

import frCA from "../../messages/fr-CA.json";
import { DEPARTMENTS, ORG, POSITIONS } from "./fixtures";
import { DepartmentTree } from "./DepartmentTree";
import { OrgChart } from "./OrgChart";
import type { ChartNode } from "./structureApi";

/**
 * M-02-T12 — accessibility: the org chart's list view is reachable by keyboard alone (Tab to the
 * List toggle, Enter, Tab to the first person) and both structure screens have no axe
 * violations; the org chart renders in French.
 */
afterEach(() => vi.unstubAllGlobals());

const NODES: ChartNode[] = [
  {
    id: "dana",
    name: "Dana Owen",
    title: "Owner",
    department: "OPS",
    department_name: "Operations",
    manager: null,
    secondary_managers: [],
    url: `/o/${ORG}/people/employees/dana`,
  },
  {
    id: "maya",
    name: "Maya Chen",
    title: "Operations manager",
    department: "OPS",
    department_name: "Operations",
    manager: "dana",
    secondary_managers: [],
    url: `/o/${ORG}/people/employees/maya`,
  },
];

function serve() {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        if (url.includes("/org-chart"))
          return { body: { date: "2026-12-05", nodes: NODES, tracking_options: [] } };
        if (url.includes("/positions")) return { body: { results: POSITIONS } };
        return { body: { results: DEPARTMENTS } };
      }),
    ),
  );
}

it("reaches the org chart's list view with the keyboard only", async () => {
  serve();
  renderWithIntl(<OrgChart org={ORG} />);
  await screen.findByRole("region", { name: /2 people/ });
  const toggle = screen.getByRole("button", { name: "List" });
  while (document.activeElement !== toggle) await userEvent.tab();
  await userEvent.keyboard("{Enter}");
  expect(toggle).toHaveAttribute("aria-pressed", "true");
  await userEvent.tab(); // past the view toggles
  while (
    !(document.activeElement instanceof HTMLAnchorElement) ||
    document.activeElement.closest("nav") === null
  )
    await userEvent.tab();
  expect(document.activeElement).toHaveTextContent("Dana Owen — Owner");
  await expectNoAxeViolations();
});

it("has no axe violations on the department tree", async () => {
  serve();
  renderWithIntl(<DepartmentTree org={ORG} />);
  await screen.findByRole("tree", { name: "Departments" });
  await expectNoAxeViolations();
});

it("renders the org chart in French", async () => {
  serve();
  render(
    <IntlWrapper locale="fr-CA" messages={frCA}>
      <OrgChart org={ORG} />
    </IntlWrapper>,
  );
  expect(await screen.findByRole("heading", { name: "Organigramme" })).toBeInTheDocument();
  expect(
    screen.getByRole("region", { name: "Organigramme au 2026-12-05 : 2 personnes" }),
  ).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Liste" })).toBeInTheDocument();
});
