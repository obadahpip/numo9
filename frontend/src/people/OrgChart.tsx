"use client";

/**
 * Org chart (M-02-T10, wireframe m02-305), `/o/:org/people/org-chart`: the reporting tree as of a
 * date (today by default) from `GET …/people/org-chart?date=` — one card per person with a primary
 * position (name, title, department), solid lines to the manager and dashed lines to secondary
 * managers. Layout: `orgChartLayout` (own tidy tree; a node with more than 50 reports starts
 * collapsed — "Show n reports").
 *
 * - **Zoom / pan**: − / + / Fit buttons, the wheel (Ctrl or plain) and dragging the background;
 *   `+` / `-` / `0` keys while the chart has focus;
 * - **Search**: highlights matching people (name, title, department), expands the collapsed
 *   managers above the first match and scrolls it into the middle; the count is announced;
 * - **List** view (M-02-T12): the same tree as nested lists of links — the accessible alternative;
 * - click / Enter on a card opens the profile.
 */
import { Button } from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import { ocm } from "./messages";
import {
  CARD_H,
  CARD_W,
  ancestorsOf,
  childrenOf,
  defaultCollapsed,
  layout,
} from "./orgChartLayout";
import { structureApi, type ChartNode } from "./structureApi";

const MIN_ZOOM = 0.2;
const MAX_ZOOM = 2;

function matches(node: ChartNode, query: string): boolean {
  const q = query.trim().toLowerCase();
  return (
    q !== "" &&
    `${node.name} ${node.title} ${node.department} ${node.department_name}`
      .toLowerCase()
      .includes(q)
  );
}

export interface OrgChartProps {
  org: string;
  navigate?: (href: string) => void;
}

export function OrgChart({
  org,
  navigate = (href) => window.location.assign(href),
}: OrgChartProps) {
  const fm = useFormatMessage();
  const [date, setDate] = useState("");
  const [nodes, setNodes] = useState<ChartNode[]>([]);
  const [shownDate, setShownDate] = useState("");
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [attempt, setAttempt] = useState(0);
  const [view, setView] = useState<"chart" | "list">("chart");
  const [query, setQuery] = useState("");
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 24, y: 24 });
  const viewport = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null);

  useEffect(() => {
    let cancelled = false;
    setState("loading");
    void structureApi.orgChart(org, date || undefined).then((result) => {
      if (cancelled) return;
      if (result.status === 200) {
        setNodes(result.body.nodes);
        setShownDate(result.body.date);
        setCollapsed(defaultCollapsed(result.body.nodes));
        setState("ready");
      } else setState("error");
    });
    return () => {
      cancelled = true;
    };
  }, [org, date, attempt]);

  const found = useMemo(() => nodes.filter((n) => matches(n, query)), [nodes, query]);
  const drawn = useMemo(() => layout(nodes, collapsed), [nodes, collapsed]);
  const position = useMemo(() => new Map(drawn.placed.map((p) => [p.node.id, p])), [drawn.placed]);

  const centreOn = useCallback(
    (id: string) => {
      const target = position.get(id);
      const box = viewport.current;
      if (!target || !box) return;
      const width = box.clientWidth || 800;
      const height = box.clientHeight || 600;
      setPan({
        x: width / 2 - (target.x + CARD_W / 2) * zoom,
        y: height / 2 - (target.y + CARD_H / 2) * zoom,
      });
    },
    [position, zoom],
  );

  // Search: open the managers above the first match, then centre it.
  useEffect(() => {
    const first = found[0];
    if (!first) return;
    const above = ancestorsOf(nodes, first.id);
    if (above.some((id) => collapsed.has(id))) {
      setCollapsed((current) => new Set([...current].filter((id) => !above.includes(id))));
      return;
    }
    centreOn(first.id);
  }, [found, nodes, collapsed, centreOn]);

  const fit = () => {
    const box = viewport.current;
    const width = box?.clientWidth || 800;
    const height = box?.clientHeight || 600;
    const next = Math.min(
      MAX_ZOOM,
      Math.max(MIN_ZOOM, Math.min(width / (drawn.width + 48), height / (drawn.height + 48))),
    );
    setZoom(next);
    setPan({ x: 24, y: 24 });
  };
  const zoomBy = (factor: number) =>
    setZoom((z) => Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, Number((z * factor).toFixed(3)))));

  const toggle = (id: string) =>
    setCollapsed((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const kids = useMemo(() => childrenOf(nodes), [nodes]);
  const listOf = (parent: string | null, seen: Set<string>): ReactNode => {
    const list = (kids.get(parent) ?? []).filter((n) => !seen.has(n.id));
    if (!list.length) return null;
    return (
      <ul className={parent ? "ms-6 border-s border-border ps-3" : ""}>
        {list.map((n) => (
          <li key={n.id} className="py-1">
            <Link
              href={n.url}
              className={`underline ${matches(n, query) ? "bg-tone-note font-semibold text-tone-ink" : ""}`}
            >
              {fm(ocm.listItem, { name: n.name, title: n.title || fm(ocm.noTitle) })}
            </Link>
            {listOf(n.id, new Set(seen).add(n.id))}
          </li>
        ))}
      </ul>
    );
  };

  const toolbar = (
    <div className="flex flex-wrap items-end gap-3">
      <label className="grid gap-1 text-sm font-medium">
        {fm(ocm.search)}
        <input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          className="min-h-11 w-72 rounded-md border border-border-strong bg-surface px-3 font-normal"
        />
      </label>
      <label className="grid gap-1 text-sm font-medium">
        {fm(ocm.date)}
        <input
          type="date"
          value={date || shownDate}
          onChange={(event) => setDate(event.target.value)}
          className="min-h-11 rounded-md border border-border-strong bg-surface px-3 font-normal"
        />
      </label>
      <div role="group" aria-label={fm(ocm.views)} className="ms-auto flex">
        {(["chart", "list"] as const).map((key) => (
          <button
            key={key}
            type="button"
            aria-pressed={view === key}
            onClick={() => setView(key)}
            className={`min-h-11 border border-border px-4 text-sm first:rounded-s-md last:rounded-e-md ${
              view === key ? "bg-tone-note font-semibold text-tone-ink" : "bg-surface"
            }`}
          >
            {fm(key === "chart" ? ocm.chart : ocm.list)}
          </button>
        ))}
      </div>
      {view === "chart" ? (
        <div className="flex gap-1">
          <Button
            size="sm"
            variant="secondary"
            onClick={() => zoomBy(1 / 1.2)}
            aria-label={fm(ocm.zoomOut)}
          >
            <span aria-hidden="true" className="before:content-['−']" />
          </Button>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => zoomBy(1.2)}
            aria-label={fm(ocm.zoomIn)}
          >
            <span aria-hidden="true" className="before:content-['+']" />
          </Button>
          <Button size="sm" variant="secondary" onClick={fit}>
            {fm(ocm.fit)}
          </Button>
        </div>
      ) : null}
    </div>
  );

  let body: ReactNode;
  if (state === "loading") body = <p role="status">{fm(ocm.title)}</p>;
  else if (state === "error")
    body = (
      <div role="alert" className="flex flex-col gap-2">
        <p>{fm(ocm.failed)}</p>
        <div>
          <Button size="sm" onClick={() => setAttempt((n) => n + 1)}>
            {fm(ocm.retry)}
          </Button>
        </div>
      </div>
    );
  else if (!nodes.length)
    body = (
      <p className="n9-none" data-size="page">
        {fm(ocm.empty)}
      </p>
    );
  else if (view === "list")
    body = (
      <nav aria-label={fm(ocm.list)} data-org-list="">
        {listOf(null, new Set())}
      </nav>
    );
  else
    body = (
      <div
        ref={viewport}
        role="region"
        aria-label={fm(ocm.canvas, { date: shownDate, count: nodes.length })}
        tabIndex={0}
        className="relative h-[600px] overflow-hidden rounded-md border border-border bg-surface-muted"
        data-org-chart=""
        onKeyDown={(event) => {
          if (event.target !== event.currentTarget) return;
          if (event.key === "+" || event.key === "=") zoomBy(1.2);
          else if (event.key === "-") zoomBy(1 / 1.2);
          else if (event.key === "0") fit();
        }}
        onWheel={(event) => zoomBy(event.deltaY < 0 ? 1.1 : 1 / 1.1)}
        onPointerDown={(event) => {
          if ((event.target as HTMLElement).closest("a,button")) return;
          drag.current = { x: event.clientX, y: event.clientY, panX: pan.x, panY: pan.y };
        }}
        onPointerMove={(event) => {
          const start = drag.current;
          if (!start) return;
          setPan({
            x: start.panX + event.clientX - start.x,
            y: start.panY + event.clientY - start.y,
          });
        }}
        onPointerUp={() => {
          drag.current = null;
        }}
        onPointerLeave={() => {
          drag.current = null;
        }}
      >
        <div
          className="absolute start-0 top-0 origin-top-left"
          style={{ transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})` }}
          data-zoom={zoom}
        >
          <svg
            aria-hidden="true"
            width={drawn.width}
            height={drawn.height}
            className="absolute start-0 top-0 overflow-visible"
          >
            {drawn.edges.map((edge) => {
              const from = position.get(edge.from);
              const to = position.get(edge.to);
              if (!from || !to) return null;
              const x1 = from.x + CARD_W / 2;
              const y1 = from.y + CARD_H;
              const x2 = to.x + CARD_W / 2;
              const y2 = to.y;
              const mid = (y1 + y2) / 2;
              return (
                <path
                  key={`${edge.from}-${edge.to}-${edge.dashed}`}
                  d={`M${x1},${y1} V${mid} H${x2} V${y2}`}
                  fill="none"
                  stroke="currentColor"
                  strokeDasharray={edge.dashed ? "6 4" : undefined}
                  className="text-border-strong"
                  data-edge={edge.dashed ? "secondary" : "primary"}
                />
              );
            })}
          </svg>
          {drawn.placed.map((p) => {
            const hit = matches(p.node, query);
            return (
              <div
                key={p.node.id}
                className="absolute"
                style={{ left: p.x, top: p.y, width: CARD_W, height: CARD_H }}
              >
                <button
                  type="button"
                  onClick={() => navigate(p.node.url)}
                  aria-label={fm(ocm.card, {
                    name: p.node.name,
                    title: p.node.title || fm(ocm.noTitle),
                  })}
                  aria-current={hit ? "true" : undefined}
                  className={`flex h-full w-full flex-col items-start justify-center rounded-lg border px-3 text-start ${
                    hit ? "border-tone-line bg-tone-note" : "border-border bg-surface"
                  }`}
                  data-card={p.node.id}
                >
                  <span className="text-sm font-semibold">{p.node.name}</span>
                  <span className="text-xs text-fg-muted">{p.node.title || fm(ocm.noTitle)}</span>
                  <span className="text-xs text-fg-muted">{p.node.department_name}</span>
                </button>
                {p.childCount > 0 ? (
                  <button
                    type="button"
                    onClick={() => toggle(p.node.id)}
                    aria-expanded={!p.collapsed}
                    className="absolute -bottom-5 start-1/2 -translate-x-1/2 rounded-full border border-border bg-surface px-2 text-xs"
                  >
                    {p.collapsed ? fm(ocm.expand, { count: p.childCount }) : fm(ocm.collapse)}
                  </button>
                ) : null}
              </div>
            );
          })}
        </div>
      </div>
    );

  return (
    <div className="flex flex-col gap-4" data-org-chart-page="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="page-title">{fm(ocm.title)}</h1>
        <Link href={`/o/${org}/people/departments`} className="text-sm text-fg underline">
          {fm(ocm.departments)}
        </Link>
      </div>
      {toolbar}
      <p role="status" aria-live="polite" className="text-sm text-fg-muted">
        {query.trim() ? fm(ocm.found, { count: found.length }) : ""}
      </p>
      {body}
      {view === "chart" ? <p className="text-xs text-fg-muted">{fm(ocm.hint)}</p> : null}
    </div>
  );
}
