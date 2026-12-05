/**
 * Org chart layout (M-02-T10) — a small tidy-tree layout of our own instead of d3-hierarchy (no
 * new dependency; the chart only needs top-down trees): build the forest from each node's
 * manager, hide the children of collapsed nodes, give every visible leaf one column and centre
 * each parent over its children; roots sit side by side.
 *
 * A node with more than `COLLAPSE_OVER` (50) direct reports starts collapsed.
 */
import type { ChartNode } from "./structureApi";

export const COLLAPSE_OVER = 50;
export const CARD_W = 200;
export const CARD_H = 72;
export const GAP_X = 24;
export const GAP_Y = 56;

export interface Placed {
  node: ChartNode;
  x: number;
  y: number;
  depth: number;
  childCount: number;
  collapsed: boolean;
}

export interface Edge {
  from: string;
  to: string;
  dashed: boolean;
}

export interface Layout {
  placed: Placed[];
  edges: Edge[];
  width: number;
  height: number;
}

export function childrenOf(nodes: ChartNode[]): Map<string | null, ChartNode[]> {
  const ids = new Set(nodes.map((n) => n.id));
  const map = new Map<string | null, ChartNode[]>();
  for (const node of nodes) {
    const parent = node.manager && ids.has(node.manager) ? node.manager : null;
    map.set(parent, [...(map.get(parent) ?? []), node]);
  }
  for (const list of map.values()) list.sort((a, b) => a.name.localeCompare(b.name));
  return map;
}

/** Nodes that start collapsed: more than COLLAPSE_OVER direct reports. */
export function defaultCollapsed(nodes: ChartNode[]): Set<string> {
  const kids = childrenOf(nodes);
  return new Set(
    [...kids.entries()]
      .filter(([id, list]) => id !== null && list.length > COLLAPSE_OVER)
      .map(([id]) => id as string),
  );
}

/** The managers above a node (to expand them when search finds it). */
export function ancestorsOf(nodes: ChartNode[], id: string): string[] {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const out: string[] = [];
  let current = byId.get(id)?.manager ?? null;
  while (current && byId.has(current) && !out.includes(current)) {
    out.push(current);
    current = byId.get(current)?.manager ?? null;
  }
  return out;
}

export function layout(nodes: ChartNode[], collapsed: Set<string>): Layout {
  const kids = childrenOf(nodes);
  const placed: Placed[] = [];
  let column = 0;
  let deepest = 0;
  const visit = (node: ChartNode, depth: number, seen: Set<string>): number => {
    deepest = Math.max(deepest, depth);
    const children = seen.has(node.id) ? [] : (kids.get(node.id) ?? []);
    const open = !collapsed.has(node.id) && children.length > 0;
    const next = new Set(seen).add(node.id);
    let x: number;
    if (open) {
      const centres = children.map((child) => visit(child, depth + 1, next));
      x = (centres[0]! + centres[centres.length - 1]!) / 2;
    } else {
      x = column * (CARD_W + GAP_X);
      column += 1;
    }
    placed.push({
      node,
      x,
      y: depth * (CARD_H + GAP_Y),
      depth,
      childCount: children.length,
      collapsed: !open && children.length > 0,
    });
    return x;
  };
  for (const root of kids.get(null) ?? []) visit(root, 0, new Set());
  const at = new Set(placed.map((p) => p.node.id));
  const edges: Edge[] = [];
  for (const p of placed) {
    if (p.node.manager && at.has(p.node.manager))
      edges.push({ from: p.node.manager, to: p.node.id, dashed: false });
    for (const other of p.node.secondary_managers)
      if (at.has(other)) edges.push({ from: other, to: p.node.id, dashed: true });
  }
  return {
    placed,
    edges,
    width: Math.max(column, 1) * (CARD_W + GAP_X),
    height: (deepest + 1) * (CARD_H + GAP_Y),
  };
}

/** A synthetic organisation for tests and the perf check: `count` people, `fan` reports each. */
export function sampleNodes(count: number, fan = 6): ChartNode[] {
  return Array.from({ length: count }, (_, index) => ({
    id: `n${index}`,
    name: `Person ${String(index).padStart(3, "0")}`,
    title: index === 0 ? "CEO" : `Role ${index}`,
    department: `D${index % 7}`,
    department_name: `Department ${index % 7}`,
    manager: index === 0 ? null : `n${Math.floor((index - 1) / fan)}`,
    secondary_managers: [],
    url: `/o/x/people/employees/n${index}`,
  }));
}
