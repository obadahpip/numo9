"use client";

/**
 * Locations (H-03-T09), `/o/:org/inventory/locations`: the organisation's warehouse → zone → bin
 * tree (wireframe H-03.1) with search and Active / Archived chips, each location's stock summary,
 * the default star, add / edit (code, name, inside, address), **drag a location onto another to
 * move it inside** (or onto the top-level zone; the parent picker in the form does the same from
 * the keyboard), make default, archive and restore. The server's rules are shown as they come:
 * a location holding stock can't be archived (409 with the quantity and what to do); archiving
 * the default asks for the new default first.
 */
import { Badge, Button, Dialog, Input } from "@numo9/ui";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { refusal, stockApi, type LocationInput, type LocationRow } from "./api";
import { lm } from "./locationMessages";

interface Draft {
  id: string | null;
  code: string;
  name: string;
  parent: string;
  address_line1: string;
  city: string;
  province: string;
  postal_code: string;
}

const EMPTY: Draft = {
  id: null,
  code: "",
  name: "",
  parent: "",
  address_line1: "",
  city: "",
  province: "",
  postal_code: "",
};

const DRAG_TYPE = "application/x-numo9-location";
/** Icon glyphs of the row buttons (each button has its accessible name). */
const GLYPH = { drag: "⠿", star: "★", edit: "✎", add: "+", archive: "⌫", restore: "↺" } as const;

/** The ids of `id` and every location inside it (a location can't move into its own subtree). */
export function subtreeOf(rows: readonly LocationRow[], id: string): Set<string> {
  const out = new Set([id]);
  let grew = true;
  while (grew) {
    grew = false;
    for (const row of rows) {
      if (row.parent && out.has(row.parent) && !out.has(row.id)) {
        out.add(row.id);
        grew = true;
      }
    }
  }
  return out;
}

export function LocationsScreen({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [rows, setRows] = useState<LocationRow[]>([]);
  const [counts, setCounts] = useState({ active: 0, archived: 0 });
  const [status, setStatus] = useState<"active" | "archived">("active");
  const [query, setQuery] = useState("");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [notice, setNotice] = useState("");
  const [problem, setProblem] = useState("");
  const [archiving, setArchiving] = useState<LocationRow | null>(null);
  const [newDefault, setNewDefault] = useState("");
  const [dragging, setDragging] = useState<string | null>(null);

  const load = useCallback(() => {
    void stockApi.locations(org, "all").then((r) => {
      if (r.status !== 200) return;
      setRows(r.body.results);
      setCounts(r.body.counts);
    });
  }, [org]);
  useEffect(load, [load]);

  const done = (message: string) => {
    setNotice(message);
    setProblem("");
    load();
  };
  const fail = (body: unknown) => {
    setNotice("");
    setProblem(refusal(body) || fm(lm.failed));
  };

  const text = query.trim().toLowerCase();
  const shown = rows.filter(
    (row) =>
      row.status === status &&
      (!text || row.code.toLowerCase().includes(text) || row.name.toLowerCase().includes(text)),
  );
  const active = rows.filter((row) => row.status === "active");

  const save = async () => {
    if (!draft) return;
    const body: LocationInput = {
      code: draft.code.trim(),
      name: draft.name.trim(),
      parent: draft.parent || null,
      address_line1: draft.address_line1,
      city: draft.city,
      province: draft.province,
      postal_code: draft.postal_code,
    };
    const r = draft.id
      ? await stockApi.updateLocation(org, draft.id, body)
      : await stockApi.createLocation(org, body);
    if (r.status === 200 || r.status === 201) {
      setDraft(null);
      done(fm(lm.saved, { code: r.body.code }));
    } else fail(r.body);
  };

  const move = async (id: string, parent: string | null) => {
    const moving = rows.find((row) => row.id === id);
    if (!moving || moving.parent === parent) return;
    const r = await stockApi.updateLocation(org, id, { parent });
    if (r.status === 200) done(fm(lm.moved, { code: r.body.code, path: r.body.path }));
    else fail(r.body);
  };

  const archive = async (row: LocationRow, replacement?: string) => {
    const r = await stockApi.archiveLocation(org, row.id, replacement);
    if (r.status === 200) {
      setArchiving(null);
      done(fm(lm.archivedDone, { name: row.name }));
      return;
    }
    if (r.body?.code === "inventory.location.default_needed" && !replacement) {
      // The default (or a location holding it) needs the new default first.
      setNewDefault(active.find((other) => !subtreeOf(rows, row.id).has(other.id))?.id ?? "");
      setArchiving(row);
      setProblem("");
      return;
    }
    setArchiving(null);
    fail(r.body);
  };

  const field = "flex flex-col gap-1 text-sm font-semibold text-fg";
  const chip = (on: boolean) =>
    `rounded-full border px-3 py-1 text-sm ${on ? "border-border-strong bg-surface-muted font-semibold text-fg" : "border-border text-fg"}`;
  const parents = draft
    ? active.filter((row) => !draft.id || !subtreeOf(rows, draft.id).has(row.id))
    : [];

  return (
    <div className="flex flex-col gap-5" data-locations-page="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(lm.title)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(lm.intro)}</p>
        </div>
        <Button
          variant="primary"
          onClick={() => {
            setProblem("");
            setDraft({ ...EMPTY });
          }}
        >
          {fm(lm.add)}
        </Button>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Input
          type="search"
          aria-label={fm(lm.search)}
          placeholder={fm(lm.search)}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="max-w-64"
        />
        <div role="group" aria-label={fm(lm.statusFilter)} className="flex gap-2">
          {(["active", "archived"] as const).map((value) => (
            <button
              key={value}
              type="button"
              aria-pressed={status === value}
              className={chip(status === value)}
              onClick={() => setStatus(value)}
            >
              {fm(value === "active" ? lm.active : lm.archived, { count: counts[value] })}
            </button>
          ))}
        </div>
      </div>
      {notice ? (
        <p role="status" className="text-sm text-fg-success">
          {notice}
        </p>
      ) : null}
      {problem ? (
        <p role="alert" className="text-sm text-fg-danger">
          {problem}
        </p>
      ) : null}
      {draft ? (
        <form
          aria-labelledby={`${ids}-form`}
          className="grid gap-3 rounded-md border border-border p-3 md:grid-cols-4"
          onSubmit={(e) => {
            e.preventDefault();
            void save();
          }}
        >
          <h2 id={`${ids}-form`} className="text-base font-semibold text-fg md:col-span-4">
            {draft.id ? fm(lm.editTitle, { name: draft.name }) : fm(lm.addTitle)}
          </h2>
          <div className={field}>
            <label htmlFor={`${ids}-code`}>{fm(lm.code)}</label>
            <Input
              id={`${ids}-code`}
              value={draft.code}
              maxLength={32}
              translate="no"
              aria-describedby={`${ids}-code-hint`}
              onChange={(e) => setDraft({ ...draft, code: e.target.value.replace(/\s/g, "") })}
            />
            <span id={`${ids}-code-hint`} className="text-xs font-normal text-fg-muted">
              {fm(lm.codeHint)}
            </span>
          </div>
          <label className={field}>
            {fm(lm.name)}
            <Input
              value={draft.name}
              onChange={(e) => setDraft({ ...draft, name: e.target.value })}
            />
          </label>
          <label className={field}>
            {fm(lm.parent)}
            <select
              className="min-h-10 rounded-md border border-border bg-surface px-2 text-sm text-fg"
              value={draft.parent}
              onChange={(e) => setDraft({ ...draft, parent: e.target.value })}
            >
              <option value="">{fm(lm.topLevel)}</option>
              {parents.map((row) => (
                <option key={row.id} value={row.id}>
                  {row.path}
                </option>
              ))}
            </select>
          </label>
          <label className={field}>
            {fm(lm.street)}
            <Input
              value={draft.address_line1}
              onChange={(e) => setDraft({ ...draft, address_line1: e.target.value })}
            />
          </label>
          <label className={field}>
            {fm(lm.city)}
            <Input
              value={draft.city}
              onChange={(e) => setDraft({ ...draft, city: e.target.value })}
            />
          </label>
          <label className={field}>
            {fm(lm.province)}
            <Input
              value={draft.province}
              maxLength={2}
              onChange={(e) => setDraft({ ...draft, province: e.target.value })}
            />
          </label>
          <label className={field}>
            {fm(lm.postalCode)}
            <Input
              value={draft.postal_code}
              onChange={(e) => setDraft({ ...draft, postal_code: e.target.value })}
            />
          </label>
          <div className="flex gap-2 md:col-span-4">
            <Button type="submit" variant="primary">
              {fm(lm.save)}
            </Button>
            <Button type="button" onClick={() => setDraft(null)}>
              {fm(lm.cancel)}
            </Button>
          </div>
        </form>
      ) : null}
      {status === "active" ? (
        <div
          data-drop-top=""
          aria-hidden={!dragging}
          className={`rounded-md border border-dashed border-border-strong p-3 text-sm text-fg-muted ${dragging ? "" : "invisible"}`}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            const id = e.dataTransfer.getData(DRAG_TYPE) || dragging;
            setDragging(null);
            if (id) void move(id, null);
          }}
        >
          {fm(lm.dropTop)}
        </div>
      ) : null}
      {shown.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(lm.none)}</p>
      ) : (
        <ul role="tree" aria-label={fm(lm.tree)} className="flex flex-col gap-1">
          {shown.map((row) => {
            const blocked = dragging ? subtreeOf(rows, dragging).has(row.id) : true;
            return (
              <li
                key={row.id}
                role="treeitem"
                aria-level={row.depth}
                aria-selected={false}
                data-location={row.code}
                className="flex flex-wrap items-center gap-3 rounded-md border border-border px-3 py-2"
                style={{ marginInlineStart: `${(row.depth - 1) * 1.5}rem` }}
                onDragOver={(e) => {
                  if (!blocked) e.preventDefault();
                }}
                onDrop={(e) => {
                  e.preventDefault();
                  const id = e.dataTransfer.getData(DRAG_TYPE) || dragging;
                  setDragging(null);
                  if (id && !subtreeOf(rows, id).has(row.id)) void move(id, row.id);
                }}
              >
                {row.status === "active" ? (
                  <span
                    draggable
                    role="img"
                    aria-label={fm(lm.dragHandle, { name: row.name })}
                    data-drag-handle=""
                    className="cursor-grab select-none text-fg-muted"
                    onDragStart={(e) => {
                      e.dataTransfer.setData(DRAG_TYPE, row.id);
                      e.dataTransfer.effectAllowed = "move";
                      setDragging(row.id);
                    }}
                    onDragEnd={() => setDragging(null)}
                  >
                    {GLYPH.drag}
                  </span>
                ) : null}
                <span className="font-mono text-sm text-fg" translate="no">
                  {row.code}
                </span>
                <span className="font-semibold text-fg">{row.name}</span>
                {row.is_default ? (
                  <Badge tone="accent">
                    {GLYPH.star} {fm(lm.defaultBadge)}
                  </Badge>
                ) : null}
                {row.status === "archived" ? (
                  <Badge tone="neutral">{fm(lm.archivedBadge)}</Badge>
                ) : null}
                <span className="text-sm text-fg-muted">
                  {row.items_in_stock || Number(row.on_hand) !== 0
                    ? fm(lm.stockSummary, { qty: row.on_hand, items: row.items_in_stock })
                    : fm(lm.noStock)}
                </span>
                <span className="ms-auto flex flex-wrap gap-2">
                  {row.status === "active" ? (
                    <>
                      <Button
                        size="sm"
                        aria-label={fm(lm.edit, { name: row.name })}
                        onClick={() =>
                          setDraft({
                            id: row.id,
                            code: row.code,
                            name: row.name,
                            parent: row.parent ?? "",
                            address_line1: row.address_line1,
                            city: row.city,
                            province: row.province,
                            postal_code: row.postal_code,
                          })
                        }
                      >
                        {GLYPH.edit}
                      </Button>
                      <Button
                        size="sm"
                        aria-label={fm(lm.addInside, { name: row.name })}
                        onClick={() => setDraft({ ...EMPTY, parent: row.id })}
                      >
                        {GLYPH.add}
                      </Button>
                      {!row.is_default ? (
                        <Button
                          size="sm"
                          aria-label={fm(lm.makeDefault, { name: row.name })}
                          onClick={() =>
                            void stockApi.makeDefault(org, row.id).then((r) => {
                              if (r.status === 200) done(fm(lm.madeDefault, { name: row.name }));
                              else fail(r.body);
                            })
                          }
                        >
                          {GLYPH.star}
                        </Button>
                      ) : null}
                      <Button
                        size="sm"
                        variant="danger"
                        aria-label={fm(lm.archive, { name: row.name })}
                        onClick={() => void archive(row)}
                      >
                        {GLYPH.archive}
                      </Button>
                    </>
                  ) : (
                    <Button
                      size="sm"
                      aria-label={fm(lm.restore, { name: row.name })}
                      onClick={() =>
                        void stockApi.restoreLocation(org, row.id).then((r) => {
                          if (r.status === 200) done(fm(lm.restored, { name: row.name }));
                          else fail(r.body);
                        })
                      }
                    >
                      {GLYPH.restore}
                    </Button>
                  )}
                </span>
              </li>
            );
          })}
        </ul>
      )}
      <Dialog
        open={archiving !== null}
        onOpenChange={(open) => (open ? null : setArchiving(null))}
        title={fm(lm.newDefaultTitle, { name: archiving?.name ?? "" })}
        closeLabel={fm(lm.cancel)}
        footer={
          <>
            <Button onClick={() => setArchiving(null)}>{fm(lm.cancel)}</Button>
            <Button
              variant="danger"
              disabled={!newDefault}
              onClick={() => archiving && void archive(archiving, newDefault)}
            >
              {fm(lm.archiveConfirm)}
            </Button>
          </>
        }
      >
        <label className={field}>
          {fm(lm.newDefault)}
          <select
            className="min-h-10 rounded-md border border-border bg-surface px-2 text-sm text-fg"
            value={newDefault}
            onChange={(e) => setNewDefault(e.target.value)}
          >
            {active
              .filter((row) => archiving && !subtreeOf(rows, archiving.id).has(row.id))
              .map((row) => (
                <option key={row.id} value={row.id}>
                  {row.path}
                </option>
              ))}
          </select>
        </label>
      </Dialog>
    </div>
  );
}
