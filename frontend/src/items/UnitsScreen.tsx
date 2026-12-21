"use client";

/**
 * Unit catalogue (H-02-T11), `/o/:org/inventory/units`: the organisation's units grouped by what
 * they measure (count, mass, volume, length, time) with search and dimension chips, the in-use
 * badge of each unit (items, with the document lines in its accessible text), the global
 * conversions, and add / edit (code, English and French names, dimension). Deleting a unit in
 * use is refused by the server (409, H-02-T09): its message — naming the counts and what to do —
 * is shown as is. Codes are data and are never translated; names are.
 */
import {
  Button,
  Input,
  UNIT_DIMENSIONS,
  UnitCatalogue,
  type CatalogueUnit,
  type UnitCatalogueLabels,
  type UnitDimension,
} from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useId, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { unitsApi, type UnitRow } from "./api";
import { refusalText } from "./PriceListsScreen";
import { um } from "./unitMessages";

interface Draft {
  id: string | null;
  code: string;
  name: string;
  nameFr: string;
  dimension: UnitDimension;
  isSystem: boolean;
}

const EMPTY: Draft = {
  id: null,
  code: "",
  name: "",
  nameFr: "",
  dimension: "count",
  isSystem: false,
};

export function catalogueUnit(row: UnitRow): CatalogueUnit {
  return {
    id: row.id,
    code: row.code,
    name: row.name,
    dimension: row.dimension,
    aliases: row.aliases,
    isSystem: row.is_system,
    inUse: row.in_use,
    conversions: row.conversions,
  };
}

export function UnitsScreen({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [units, setUnits] = useState<UnitRow[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [query, setQuery] = useState("");
  const [dimension, setDimension] = useState<UnitDimension | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [notice, setNotice] = useState("");
  const [problem, setProblem] = useState("");

  const load = useCallback(() => {
    void unitsApi.list(org).then((r) => {
      if (r.status === 200) setUnits(r.body.results);
      setLoaded(true);
    });
  }, [org]);
  useEffect(load, [load]);

  const dimensionName = useCallback((d: UnitDimension) => fm(um[d]), [fm]);
  const labels: UnitCatalogueLabels = useMemo(
    () => ({
      dimensions: {
        count: fm(um.count),
        mass: fm(um.mass),
        volume: fm(um.volume),
        length: fm(um.length),
        time: fm(um.time),
      },
      code: fm(um.code),
      name: fm(um.name),
      kind: fm(um.kind),
      inUse: fm(um.inUse),
      conversions: fm(um.conversions),
      actions: fm(um.actions),
      system: fm(um.system),
      custom: fm(um.custom),
      items: (count) => fm(um.items, { count }),
      inUseDetail: (items, lines) => fm(um.inUseDetail, { items, lines }),
      notInUse: fm(um.notInUse),
      edit: fm(um.edit),
      editUnit: (code) => fm(um.editUnit, { code }),
      delete: fm(um.delete),
      deleteUnit: (code) => fm(um.deleteUnit, { code }),
    }),
    [fm],
  );

  const text = query.trim().toLowerCase();
  const shown = units.filter(
    (u) =>
      (!dimension || u.dimension === dimension) &&
      (!text ||
        u.code.toLowerCase().includes(text) ||
        Object.values(u.name_i18n).some((n) => n.toLowerCase().includes(text))),
  );
  const counts = (d: UnitDimension) => units.filter((u) => u.dimension === d).length;

  const edit = (unit: CatalogueUnit) => {
    const row = units.find((u) => u.id === unit.id);
    if (!row) return;
    setProblem("");
    setDraft({
      id: row.id,
      code: row.code,
      name: row.name_i18n["en-ca"] ?? row.name,
      nameFr: row.name_i18n["fr-ca"] ?? "",
      dimension: row.dimension,
      isSystem: row.is_system,
    });
  };

  const save = async () => {
    if (!draft) return;
    const names: Record<string, string> = { "en-ca": draft.name.trim() };
    if (draft.nameFr.trim()) names["fr-ca"] = draft.nameFr.trim();
    const body = {
      ...(draft.isSystem ? {} : { code: draft.code.trim() }),
      name_i18n: names,
      dimension: draft.dimension,
    };
    const r = draft.id
      ? await unitsApi.update(org, draft.id, body)
      : await unitsApi.create(org, body);
    if (r.status === 200 || r.status === 201) {
      setNotice(fm(um.saved, { code: r.body.code }));
      setProblem("");
      setDraft(null);
      load();
    } else setProblem(refusalText(r.body) || fm(um.failedPlain));
  };

  const remove = async (unit: CatalogueUnit) => {
    const r = await unitsApi.remove(org, unit.id);
    if (r.status === 204 || r.status === 200) {
      setNotice(fm(um.deleted, { code: unit.code }));
      setProblem("");
      load();
      return;
    }
    // 409 inventory.unit.in_use: the server's message names the counts and the way out.
    setNotice("");
    setProblem(r.body?.detail || refusalText(r.body) || fm(um.failedPlain));
  };

  const field = "flex flex-col gap-1 text-sm font-semibold text-fg";
  const chip = (active: boolean) =>
    `rounded-full border px-3 py-1 text-sm ${active ? "border-border-strong bg-surface-muted font-semibold text-fg" : "border-border text-fg"}`;

  return (
    <div className="flex flex-col gap-5" data-units-page="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(um.title)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(um.intro)}</p>
        </div>
        <div className="flex items-center gap-3">
          <Link href={`/o/${org}/inventory/items`} className="text-sm text-fg-link underline">
            {fm(um.itemsLink)}
          </Link>
          <Button
            variant="primary"
            onClick={() => {
              setProblem("");
              setDraft({ ...EMPTY });
            }}
          >
            {fm(um.add)}
          </Button>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Input
          type="search"
          aria-label={fm(um.search)}
          placeholder={fm(um.search)}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="max-w-64"
        />
        <div role="group" aria-label={fm(um.filters)} className="flex flex-wrap gap-2">
          <button
            type="button"
            aria-pressed={dimension === null}
            className={chip(dimension === null)}
            onClick={() => setDimension(null)}
          >
            {fm(um.all, { count: units.length })}
          </button>
          {UNIT_DIMENSIONS.map((d) => (
            <button
              key={d}
              type="button"
              aria-pressed={dimension === d}
              className={chip(dimension === d)}
              onClick={() => setDimension(d)}
            >
              {fm(um.dimensionChip, { dimension: dimensionName(d), count: counts(d) })}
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
        <p role="alert" className="text-sm text-fg-danger" data-unit-problem="">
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
            {draft.id ? fm(um.editTitle, { code: draft.code }) : fm(um.addTitle)}
          </h2>
          <div className={field}>
            <label htmlFor={`${ids}-code`}>{fm(um.code)}</label>
            <Input
              id={`${ids}-code`}
              value={draft.code}
              maxLength={16}
              readOnly={draft.isSystem}
              aria-describedby={`${ids}-code-hint`}
              onChange={(e) => setDraft({ ...draft, code: e.target.value.replace(/\s/g, "") })}
              translate="no"
            />
            <span id={`${ids}-code-hint`} className="text-xs font-normal text-fg-muted">
              {draft.isSystem ? fm(um.systemCode) : fm(um.codeHint)}
            </span>
          </div>
          <label className={field}>
            {fm(um.name)}
            <Input
              value={draft.name}
              onChange={(e) => setDraft({ ...draft, name: e.target.value })}
            />
          </label>
          <label className={field}>
            {fm(um.nameFr)}
            <Input
              lang="fr-CA"
              value={draft.nameFr}
              onChange={(e) => setDraft({ ...draft, nameFr: e.target.value })}
            />
          </label>
          <label className={field}>
            {fm(um.dimension)}
            <select
              className="min-h-10 rounded-md border border-border bg-surface px-2 text-sm text-fg"
              value={draft.dimension}
              onChange={(e) => setDraft({ ...draft, dimension: e.target.value as UnitDimension })}
            >
              {UNIT_DIMENSIONS.map((d) => (
                <option key={d} value={d}>
                  {dimensionName(d)}
                </option>
              ))}
            </select>
          </label>
          <div className="flex gap-2 md:col-span-4">
            <Button type="submit" variant="primary">
              {fm(um.save)}
            </Button>
            <Button type="button" onClick={() => setDraft(null)}>
              {fm(um.cancel)}
            </Button>
          </div>
        </form>
      ) : null}
      {loaded && shown.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(um.none)}</p>
      ) : (
        <UnitCatalogue
          units={shown.map(catalogueUnit)}
          labels={labels}
          onEdit={edit}
          onDelete={(unit) => void remove(unit)}
        />
      )}
    </div>
  );
}
