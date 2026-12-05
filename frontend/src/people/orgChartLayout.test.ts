import {
  CARD_W,
  COLLAPSE_OVER,
  GAP_X,
  ancestorsOf,
  defaultCollapsed,
  layout,
  sampleNodes,
} from "./orgChartLayout";
import type { ChartNode } from "./structureApi";

/** M-02-T10 — the org chart layout: tidy tree, collapse over 50, dashed secondary lines, speed. */
const node = (id: string, manager: string | null, extra: Partial<ChartNode> = {}): ChartNode => ({
  id,
  name: id,
  title: "",
  department: "",
  department_name: "",
  manager,
  secondary_managers: [],
  url: `/x/${id}`,
  ...extra,
});

it("centres parents over children and places roots side by side", () => {
  const nodes = [node("ceo", null), node("a", "ceo"), node("b", "ceo"), node("solo", null)];
  const { placed, edges } = layout(nodes, new Set());
  const at = Object.fromEntries(placed.map((p) => [p.node.id, p]));
  const step = CARD_W + GAP_X;
  expect([at.a!.x, at.b!.x, at.ceo!.x, at.solo!.x]).toEqual([0, step, step / 2, 2 * step]);
  expect(at.a!.depth).toBe(1);
  expect(edges).toEqual([
    { from: "ceo", to: "a", dashed: false },
    { from: "ceo", to: "b", dashed: false },
  ]);
});

it("draws secondary managers dashed and survives a manager loop in the data", () => {
  const nodes = [
    node("ceo", null),
    node("a", "ceo"),
    node("b", "ceo", { secondary_managers: ["a"] }),
  ];
  expect(layout(nodes, new Set()).edges).toContainEqual({ from: "a", to: "b", dashed: true });
  const loop = [node("x", "y"), node("y", "x")];
  expect(layout(loop, new Set()).placed).toHaveLength(0); // no root: nothing to hang it on
});

it("collapses a node with more than 50 direct reports and finds ancestors", () => {
  const nodes = [
    node("boss", null),
    ...Array.from({ length: COLLAPSE_OVER + 1 }, (_, i) => node(`r${i}`, "boss")),
  ];
  const collapsed = defaultCollapsed(nodes);
  expect([...collapsed]).toEqual(["boss"]);
  const shown = layout(nodes, collapsed);
  expect(shown.placed).toHaveLength(1);
  expect(shown.placed[0]).toMatchObject({ collapsed: true, childCount: 51 });
  expect(layout(nodes, new Set()).placed).toHaveLength(52);
  expect(ancestorsOf(sampleNodes(50), "n49")).toEqual(["n8", "n1", "n0"]);
});

it("lays out 500 people quickly", () => {
  const started = performance.now();
  const result = layout(sampleNodes(500), new Set());
  expect(result.placed).toHaveLength(500);
  expect(performance.now() - started).toBeLessThan(200);
});
