import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { renderWithIntl } from "@/test/intl";

import { ORG } from "./fixtures";
import { OrgChart } from "./OrgChart";
import { sampleNodes } from "./orgChartLayout";
import type { ChartNode } from "./structureApi";

/**
 * M-02-T10 — the org chart: cards and lines (dashed secondary manager), zoom buttons and keys,
 * search highlighting and expanding a collapsed manager, collapse over 50, a 500-person chart
 * renders quickly, the date goes to the server, card opens the profile; the list view.
 */
afterEach(() => vi.unstubAllGlobals());

const node = (
  id: string,
  name: string,
  manager: string | null,
  extra: Partial<ChartNode> = {},
) => ({
  id,
  name,
  title: `${name} title`,
  department: "OPS",
  department_name: "Operations",
  manager,
  secondary_managers: [],
  url: `/o/${ORG}/people/employees/${id}`,
  ...extra,
});

const SMALL: ChartNode[] = [
  node("dana", "Dana Owen", null),
  node("maya", "Maya Chen", "dana"),
  node("gigi", "Gigi Okafor", "maya", {
    secondary_managers: ["dana"],
    department_name: "Warehouse",
  }),
];

function serve(nodes: ChartNode[]) {
  const urls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        return { body: { date: "2026-12-05", nodes, tracking_options: [] } };
      }),
    ),
  );
  return urls;
}

it("draws cards with solid and dashed lines and opens a profile", async () => {
  serve(SMALL);
  const navigate = vi.fn();
  const { container } = renderWithIntl(<OrgChart org={ORG} navigate={navigate} />);
  const region = await screen.findByRole("region", {
    name: "Org chart as of 2026-12-05: 3 people",
  });
  expect(within(region).getAllByRole("button", { name: /title$/ })).toHaveLength(3);
  expect(container.querySelectorAll('[data-edge="primary"]')).toHaveLength(2);
  expect(container.querySelectorAll('[data-edge="secondary"]')).toHaveLength(1);
  await expectNoAxeViolations();
  await userEvent.click(screen.getByRole("button", { name: "Maya Chen, Maya Chen title" }));
  expect(navigate).toHaveBeenCalledWith(`/o/${ORG}/people/employees/maya`);
});

it("zooms with buttons and keys", async () => {
  serve(SMALL);
  const { container } = renderWithIntl(<OrgChart org={ORG} />);
  await screen.findByRole("region");
  const layer = () => container.querySelector("[data-zoom]")!.getAttribute("data-zoom");
  await userEvent.click(screen.getByRole("button", { name: "Zoom in" }));
  expect(layer()).toBe("1.2");
  await userEvent.click(screen.getByRole("button", { name: "Zoom out" }));
  expect(layer()).toBe("1");
  fireEvent.keyDown(screen.getByRole("region"), { key: "-" });
  expect(Number(layer())).toBeLessThan(1);
});

it("searches, expands a collapsed manager and highlights the match", async () => {
  const big = [
    node("boss", "Boss Person", null),
    ...Array.from({ length: 55 }, (_, i) => node(`r${i}`, `Report ${i}`, "boss")),
  ];
  serve(big);
  renderWithIntl(<OrgChart org={ORG} />);
  const expand = await screen.findByRole("button", { name: "Show 55 reports" });
  expect(expand).toHaveAttribute("aria-expanded", "false");
  expect(screen.queryByRole("button", { name: /^Report 42,/ })).not.toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Find a person or position"), "Report 42");
  const card = await screen.findByRole("button", { name: "Report 42, Report 42 title" });
  expect(card).toHaveAttribute("aria-current", "true");
  expect(screen.getByText("1 match")).toBeInTheDocument();
});

it("renders 500 people quickly", async () => {
  serve(sampleNodes(500));
  const started = performance.now();
  renderWithIntl(<OrgChart org={ORG} />);
  await screen.findByRole("region", { name: /500 people/ });
  expect(document.querySelectorAll("[data-card]")).toHaveLength(500);
  expect(performance.now() - started).toBeLessThan(2000);
});

it("asks the server for the chosen date and offers the list view", async () => {
  const urls = serve(SMALL);
  renderWithIntl(<OrgChart org={ORG} />);
  await screen.findByRole("region");
  fireEvent.change(screen.getByLabelText("As of"), { target: { value: "2026-03-15" } });
  await waitFor(() => expect(urls.at(-1)).toContain("org-chart?date=2026-03-15"));
  await userEvent.click(await screen.findByRole("button", { name: "List" }));
  const list = screen.getByRole("navigation", { name: "List" });
  const dana = within(list).getByRole("link", { name: "Dana Owen — Dana Owen title" });
  expect(dana.closest("li")?.querySelector(":scope ul a")?.textContent).toBe(
    "Maya Chen — Maya Chen title",
  );
  await expectNoAxeViolations();
});
