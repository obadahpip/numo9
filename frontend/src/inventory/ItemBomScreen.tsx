"use client";

/**
 * The item's Bill of materials tab (H-08-T08, wireframe H-08.1),
 * `/o/:org/inventory/items/:id/bom`:
 *
 * - **Versions** — v1, v2… with effective date and status; a draft is edited here, an active or
 *   archived version is read-only ("New version" copies it into a draft, so the builds made with
 *   it keep their bill). Activate checks the rules on the server (lines needed, one active
 *   version per date).
 * - **Component grid** — component (tracked stock items, once each), quantity per assembled unit
 *   in the component's base unit, scrap %, gross quantity, unit cost and line cost from the
 *   roll-up. Self-reference and cycles across bills are refused by the server
 *   (`inventory.bom.cycle`, naming the path); the message is shown as returned.
 * - **Labour / overhead** per unit and the absorption account it is credited to (build default).
 * - **Cost roll-up preview** at a location and quantity, current costs (the build posts at the
 *   costs on its own date).
 * - **Max-buildable** of the version in force, with the limiting component, and Build… (the
 *   build dialog, H-08-T09); the item's **builds** with Unbuild… on a posted one.
 */
import {
  AccountPicker,
  Badge,
  Button,
  Input,
  ItemPicker,
  type PickerAccount,
  type PickerItem,
} from "@numo9/ui";
import { useCallback, useEffect, useMemo, useState } from "react";

import { accountsApi } from "@/accounts/api";
import { pickerAccount } from "@/accounts/picker";
import { useFeatureAllowed } from "@/catalogue/Gated";
import { useDocumentLinesLabels } from "@/documents/labels";
import { useFormatMessage } from "@/i18n";
import { itemsApi, type Item } from "@/items/api";
import { iem } from "@/items/editorMessages";

import { refusal, stockApi, type LocationRow } from "./api";
import {
  assemblyApi,
  type Bom,
  type BomStatus,
  type Build,
  type MaxBuildable,
  type RollUp,
  type TrackingMode,
} from "./assemblyApi";
import {
  gridProblems,
  grossQty,
  trimDecimal,
  versionInForce,
  type GridProblem,
  type GridRow,
} from "./assemblyMath";
import { am } from "./assemblyMessages";
import { BuildDialog, UnbuildDialog } from "./BuildDialog";
import { BuildsCard } from "./BuildsCard";
import { todayIso } from "./ExpiryChip";
import { MaxBuildableIndicator } from "./MaxBuildableIndicator";
import { ItemTabs } from "./StockCard";

interface ComponentRef {
  id: string;
  code: string;
  name: string;
  base_unit: string | null;
  tracking_mode?: TrackingMode;
}

interface Draft {
  rows: GridRow[];
  labour: string;
  account: string | null;
  effective: string;
}

let keySeq = 0;
const newKey = () => `row-${(keySeq += 1)}`;

function draftOf(bom: Bom): Draft {
  return {
    rows: (bom.lines ?? []).map((line) => ({
      key: line.id,
      component: line.component.id,
      qty: line.qty,
      scrap: line.scrap_pct === "0" ? "" : line.scrap_pct,
    })),
    labour: bom.labour_cost === "0" ? "" : bom.labour_cost,
    account: bom.absorption_account?.id ?? null,
    effective: bom.effective_from,
  };
}

const comparable = (d: Draft) => ({
  ...d,
  rows: d.rows.map((r) => [r.component, r.qty, r.scrap]),
});
const same = (a: Draft, b: Draft) =>
  JSON.stringify(comparable(a)) === JSON.stringify(comparable(b));

const refLabel = (ref: { code: string; name: string }) => `${ref.code} ${ref.name}`;

export function useStatusLabel(): (status: BomStatus) => string {
  const fm = useFormatMessage();
  return (status) =>
    fm(
      status === "draft"
        ? am.statusDraft
        : status === "active"
          ? am.statusActive
          : am.statusArchived,
    );
}

export function ItemBomScreen({
  org,
  id,
  today = todayIso(),
}: Readonly<{ org: string; id: string; today?: string }>) {
  const fm = useFormatMessage();
  const analytics = useFeatureAllowed("inventory.analytics.read"); // H-09-T10: Analytics tab
  const statusLabel = useStatusLabel();
  const lineLabels = useDocumentLinesLabels("purchase");
  const [item, setItem] = useState<Item | null>(null);
  const [failed, setFailed] = useState(false);
  const [boms, setBoms] = useState<Bom[] | null>(null);
  const [selected, setSelected] = useState<string>("");
  const [bom, setBom] = useState<Bom | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [baseline, setBaseline] = useState<Draft | null>(null);
  const [items, setItems] = useState<PickerItem[]>([]);
  const [refs, setRefs] = useState<Record<string, ComponentRef>>({});
  const [accounts, setAccounts] = useState<PickerAccount[]>([]);
  const [locations, setLocations] = useState<LocationRow[]>([]);
  const [location, setLocation] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [rollUp, setRollUp] = useState<RollUp | null>(null);
  const [max, setMax] = useState<MaxBuildable | null>(null);
  const [notice, setNotice] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const [problems, setProblems] = useState<GridProblem[]>([]);
  const [busy, setBusy] = useState(false);
  const [builds, setBuilds] = useState<Build[]>([]);
  const [building, setBuilding] = useState(false);
  const [unbuilding, setUnbuilding] = useState<Build | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    void itemsApi.get(org, id).then((r) => {
      if (r.status === 200) setItem(r.body);
      else setFailed(true);
    });
    void itemsApi.list(org, { types: ["tracked"], limit: 500 }).then((r) => {
      if (r.status !== 200) return;
      setItems(
        r.body.results
          .filter((i) => i.id !== id)
          .map((i) => ({
            id: i.id,
            code: i.code,
            name: i.name,
            type: i.type,
            sku: i.sku,
            barcode: i.barcode,
          })),
      );
      setRefs((known) => {
        const next = { ...known };
        for (const i of r.body.results)
          next[i.id] ??= {
            id: i.id,
            code: i.code,
            name: i.name,
            base_unit: null,
            tracking_mode: i.tracking_mode,
          };
        return next;
      });
    });
    void accountsApi
      .list(org, "active")
      .then((r) => setAccounts(r.status === 200 ? r.body.results.map(pickerAccount) : []))
      .catch(() => setAccounts([]));
    void stockApi.locations(org).then((r) => {
      if (r.status !== 200) return;
      setLocations(r.body.results);
      setLocation((current) => current || (r.body.results.find((l) => l.is_default)?.id ?? ""));
    });
  }, [org, id]);

  const loadBoms = useCallback(
    async (choose?: string) => {
      const r = await assemblyApi.boms(org, { item: id });
      if (r.status !== 200) {
        setFailed(true);
        return;
      }
      const list = [...r.body.results].sort((a, b) => b.version - a.version);
      setBoms(list);
      setSelected((current) => {
        const fallback = versionInForce(list, today)?.id || list[0]?.id || "";
        if (choose !== undefined) return choose || fallback;
        return list.some((b) => b.id === current) ? current : fallback;
      });
    },
    [org, id, today],
  );
  useEffect(() => {
    void loadBoms();
  }, [loadBoms]);

  const show = useCallback((body: Bom) => {
    setBom(body);
    const made = draftOf(body);
    setDraft(made);
    setBaseline(made);
    setProblems([]);
    setRefs((known) => {
      const next = { ...known };
      for (const line of body.lines ?? []) next[line.component.id] = line.component;
      return next;
    });
  }, []);

  useEffect(() => {
    if (!selected) {
      setBom(null);
      setDraft(null);
      setBaseline(null);
      return;
    }
    void assemblyApi.bom(org, selected).then((r) => {
      if (r.status === 200) show(r.body);
      else setFailed(true);
    });
  }, [org, selected, show]);

  // The roll-up of the selected version (saved lines) at the location and quantity.
  const quantityOk = /^\d+(\.\d{1,6})?$/.test(quantity.trim()) && Number(quantity) > 0;
  useEffect(() => {
    if (!bom || !location || !quantityOk) {
      setRollUp(null);
      return;
    }
    let live = true;
    void assemblyApi
      .rollUp(org, bom.id, { location, quantity: quantity.trim(), date: today })
      .then((r) => {
        if (live) setRollUp(r.status === 200 ? r.body : null);
      });
    return () => {
      live = false;
    };
  }, [org, bom, location, quantity, quantityOk, today]);

  // Max-buildable of the version in force.
  const inForce = useMemo(() => (boms ? versionInForce(boms, today) : null), [boms, today]);
  useEffect(() => {
    if (!inForce || !location) {
      setMax(null);
      return;
    }
    let live = true;
    void assemblyApi.maxBuildable(org, inForce.id, location).then((r) => {
      if (live) setMax(r.status === 200 ? r.body : null);
    });
    return () => {
      live = false;
    };
  }, [org, inForce, location, tick]);

  useEffect(() => {
    void assemblyApi.builds(org, { item: id }).then((r) => {
      if (r.status === 200) setBuilds(r.body.results);
    });
  }, [org, id, tick]);

  const editable = bom?.status === "draft";
  const dirty = Boolean(draft && baseline && !same(draft, baseline));
  const costs = useMemo(() => {
    const out: Record<string, { unit: string; cost: string }> = {};
    for (const line of rollUp?.lines ?? [])
      out[line.component.id] = { unit: line.unit_cost, cost: line.cost };
    return out;
  }, [rollUp]);

  const problemText = (p: GridProblem) => {
    if (p.kind === "missing") return fm(am.missingComponent, { line: p.line });
    if (p.kind === "qty") return fm(am.invalidQty, { line: p.line });
    if (p.kind === "scrap") return fm(am.invalidScrap, { line: p.line });
    const ref = refs[p.component];
    return fm(am.duplicateComponent, { component: ref ? `${ref.code} ${ref.name}` : "" });
  };

  const act = async <T,>(
    run: () => Promise<{ status: number; body: T }>,
    ok: number[],
    done: (body: T) => Promise<void> | void,
  ) => {
    setBusy(true);
    setNotice(null);
    const r = await run();
    setBusy(false);
    if (ok.includes(r.status)) await done(r.body);
    else setNotice({ tone: "danger", text: refusal(r.body) || fm(am.loadFailed) });
    return ok.includes(r.status);
  };

  const save = async (): Promise<boolean> => {
    if (!bom || !draft) return false;
    const found = gridProblems(draft.rows);
    setProblems(found);
    if (found.length) return false;
    return act(
      () =>
        assemblyApi.updateBom(org, bom.id, {
          effective_from: draft.effective,
          labour_cost: draft.labour.trim() || "0",
          absorption_account: draft.account,
          lines: draft.rows.map((row) => ({
            component: row.component ?? "",
            qty: row.qty.trim(),
            scrap_pct: row.scrap.trim() || "0",
          })),
        }),
      [200],
      (body) => {
        show(body as Bom);
        setNotice({ tone: "success", text: fm(am.saved) });
        void loadBoms(bom.id);
      },
    );
  };

  const start = () =>
    act(
      () => assemblyApi.createBom(org, { item: id, effective_from: today, lines: [] }),
      [201],
      async (body) => {
        await loadBoms((body as Bom).id);
      },
    );

  const activate = async () => {
    if (!bom) return;
    if (dirty && !(await save())) return;
    await act(
      () => assemblyApi.activate(org, bom.id),
      [200],
      async (body) => {
        const made = body as Bom;
        show(made);
        setNotice({
          tone: "success",
          text: fm(am.activated, { version: made.version, date: made.effective_from }),
        });
        await loadBoms(made.id);
      },
    );
  };

  const archive = () =>
    bom &&
    act(
      () => assemblyApi.archive(org, bom.id),
      [200],
      async (body) => {
        const made = body as Bom;
        show(made);
        setNotice({ tone: "success", text: fm(am.archived, { version: made.version }) });
        await loadBoms(made.id);
      },
    );

  const newVersion = () =>
    bom &&
    act(
      () =>
        assemblyApi.newVersion(
          org,
          bom.id,
          bom.effective_from > today ? bom.effective_from : today,
        ),
      [201],
      async (body) => {
        const made = body as Bom;
        setNotice({
          tone: "success",
          text: fm(am.versionMade, { version: made.version, source: bom.version }),
        });
        await loadBoms(made.id);
      },
    );

  const remove = () =>
    bom &&
    act(
      () => assemblyApi.deleteBom(org, bom.id),
      [204],
      async () => {
        setNotice({ tone: "success", text: fm(am.deleted) });
        setSelected("");
        await loadBoms("");
      },
    );

  const setRow = (key: string, patch: Partial<GridRow>) =>
    setDraft((d) =>
      d ? { ...d, rows: d.rows.map((row) => (row.key === key ? { ...row, ...patch } : row)) } : d,
    );

  const cell = "px-2 py-2 align-middle";
  const head = `${cell} text-start font-semibold`;
  const num = `${cell} text-end tabular-nums`;
  const field = "flex flex-col gap-1 text-sm font-semibold text-fg";
  const select = "min-h-10 rounded-md border border-border bg-surface px-2 text-sm text-fg";
  const itemLabel = item ? `${item.code} ${item.name}` : "";
  const trackingMark = (mode?: TrackingMode) =>
    mode === "batch" ? fm(am.trackingBatch) : mode === "serial" ? fm(am.trackingSerial) : null;
  const typeLabels = {
    tracked: fm(am.typeTracked),
    untracked: fm(am.typeGoods),
    service: fm(am.typeService),
  };
  const locationName = locations.find((l) => l.id === location)?.name ?? "";

  return (
    <div className="flex max-w-6xl flex-col gap-4" data-item-bom="">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">
        {item ? fm(iem.title, { code: item.code, name: item.name }) : null}
      </h1>
      <ItemTabs
        org={org}
        item={id}
        current="bom"
        tracking={(item?.tracking_mode ?? "none") !== "none"}
        analytics={analytics}
      />
      {failed ? (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(am.loadFailed)}
        </p>
      ) : null}
      {item && item.type !== "tracked" ? (
        <p className="text-sm text-fg-muted">{fm(am.notTracked)}</p>
      ) : null}
      {notice ? (
        <p
          role={notice.tone === "danger" ? "alert" : "status"}
          className={`text-sm ${notice.tone === "danger" ? "text-fg-danger" : "text-fg-success"}`}
          data-bom-notice={notice.tone}
        >
          {notice.text}
        </p>
      ) : null}
      {boms === null && !failed ? (
        <p role="status" className="text-sm text-fg-muted">
          {fm(am.loading)}
        </p>
      ) : null}
      {item?.type === "tracked" && boms && boms.length === 0 ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-border p-4">
          <p className="text-sm text-fg">{fm(am.noBom, { item: itemLabel })}</p>
          <Button variant="primary" onClick={() => void start()} disabled={busy}>
            {fm(am.startBom)}
          </Button>
        </div>
      ) : null}

      {boms && boms.length > 0 ? (
        <div className="flex flex-wrap items-end gap-3" data-bom-versions="">
          <div className={field}>
            <label htmlFor="bom-version">{fm(am.version)}</label>
            <select
              id="bom-version"
              className={select}
              value={selected}
              onChange={(e) => setSelected(e.target.value)}
              data-bom-version=""
            >
              {boms.map((b) => (
                <option key={b.id} value={b.id}>
                  {fm(am.versionOption, {
                    version: b.version,
                    date: b.effective_from,
                    status: statusLabel(b.status),
                  })}
                </option>
              ))}
            </select>
          </div>
          {bom ? (
            <Badge
              tone={
                bom.status === "active" ? "success" : bom.status === "draft" ? "info" : "neutral"
              }
              data-bom-status={bom.status}
            >
              {statusLabel(bom.status)}
            </Badge>
          ) : null}
          {bom ? (
            <span className="text-sm text-fg-muted">{fm(am.usedBy, { count: bom.builds })}</span>
          ) : null}
          <div className="ms-auto flex flex-wrap gap-2">
            {bom && editable ? (
              <>
                <Button onClick={() => void remove()} disabled={busy}>
                  {fm(am.deleteDraft)}
                </Button>
                <Button onClick={() => void save()} disabled={busy || !dirty}>
                  {fm(am.saveDraft)}
                </Button>
                <Button variant="primary" onClick={() => void activate()} disabled={busy}>
                  {fm(am.activate)}
                </Button>
              </>
            ) : null}
            {bom && !editable ? (
              <>
                {bom.status === "active" ? (
                  <Button onClick={() => void archive()} disabled={busy}>
                    {fm(am.archive)}
                  </Button>
                ) : null}
                <Button variant="primary" onClick={() => void newVersion()} disabled={busy}>
                  {fm(am.newVersion)}
                </Button>
              </>
            ) : null}
          </div>
        </div>
      ) : null}

      {bom && draft ? (
        <section className="flex flex-col gap-3" data-bom-editor={bom.status}>
          {editable ? (
            <div className="flex flex-wrap items-end gap-4">
              <label className={field}>
                {fm(am.effectiveFrom)}
                <Input
                  type="date"
                  value={draft.effective}
                  onChange={(e) => setDraft({ ...draft, effective: e.target.value })}
                />
              </label>
            </div>
          ) : (
            <p className="text-sm text-fg-muted" data-bom-readonly="">
              {fm(am.readOnlyHint, { status: statusLabel(bom.status).toLowerCase() })}
            </p>
          )}
          <div className="overflow-x-auto rounded-lg border border-border">
            <table
              className="w-full text-sm text-fg"
              aria-label={fm(am.gridLabel, { version: bom.version })}
              data-bom-grid=""
            >
              <thead className="bg-surface-muted">
                <tr>
                  <th className={head}>{fm(am.colComponent)}</th>
                  <th className={`${cell} text-end font-semibold`}>{fm(am.colQty)}</th>
                  <th className={head}>{fm(am.colUnit)}</th>
                  <th className={`${cell} text-end font-semibold`}>{fm(am.colScrap)}</th>
                  <th className={`${cell} text-end font-semibold`}>{fm(am.colGross)}</th>
                  <th className={`${cell} text-end font-semibold`}>{fm(am.colUnitCost)}</th>
                  <th className={`${cell} text-end font-semibold`}>{fm(am.colLineCost)}</th>
                  {editable ? (
                    <th className={cell}>
                      <span className="sr-only">{fm(am.removeLine, { line: "" })}</span>
                    </th>
                  ) : null}
                </tr>
              </thead>
              <tbody>
                {draft.rows.length === 0 ? (
                  <tr>
                    <td className={`${cell} text-fg-muted`} colSpan={editable ? 8 : 7}>
                      {fm(am.noLines)}
                    </td>
                  </tr>
                ) : null}
                {draft.rows.map((row, index) => {
                  const line = index + 1;
                  const ref = row.component ? refs[row.component] : undefined;
                  const mark = trackingMark(ref?.tracking_mode);
                  const cost = row.component ? costs[row.component] : undefined;
                  const gross = grossQty(row.qty, row.scrap);
                  return (
                    <tr
                      key={row.key}
                      className="border-t border-border"
                      data-bom-line={ref?.code ?? ""}
                    >
                      <td className={`${cell} min-w-64`}>
                        {editable ? (
                          <ItemPicker
                            aria-label={fm(am.componentLine, { line })}
                            items={items}
                            value={row.component}
                            onChange={(value) => setRow(row.key, { component: value })}
                            typeLabels={typeLabels}
                            emptyMessage={fm(am.noItems)}
                            placeholder={fm(am.pickComponent)}
                          />
                        ) : (
                          <span>
                            {ref
                              ? mark
                                ? fm(am.componentTracked, { component: refLabel(ref), mode: mark })
                                : refLabel(ref)
                              : null}
                          </span>
                        )}
                      </td>
                      <td className={num}>
                        {editable ? (
                          <Input
                            aria-label={fm(am.qtyLine, { line })}
                            className="w-28 text-end"
                            inputMode="decimal"
                            value={row.qty}
                            onChange={(e) => setRow(row.key, { qty: e.target.value })}
                          />
                        ) : (
                          row.qty
                        )}
                      </td>
                      <td className={cell}>{ref?.base_unit ?? ""}</td>
                      <td className={num}>
                        {editable ? (
                          <Input
                            aria-label={fm(am.scrapLine, { line })}
                            className="w-20 text-end"
                            inputMode="decimal"
                            value={row.scrap}
                            onChange={(e) => setRow(row.key, { scrap: e.target.value })}
                          />
                        ) : (
                          row.scrap || bom.lines?.[index]?.scrap_pct
                        )}
                      </td>
                      <td className={num} data-gross="">
                        {gross ?? ""}
                      </td>
                      <td className={num} data-unit-cost="">
                        {cost ? trimDecimal(cost.unit) : ""}
                      </td>
                      <td className={num} data-line-cost="">
                        {cost?.cost ?? ""}
                      </td>
                      {editable ? (
                        <td className={cell}>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() =>
                              setDraft({
                                ...draft,
                                rows: draft.rows.filter((r) => r.key !== row.key),
                              })
                            }
                          >
                            {fm(am.removeLine, { line })}
                          </Button>
                        </td>
                      ) : null}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {editable ? (
            <div className="flex flex-col gap-2">
              <div>
                <Button
                  onClick={() =>
                    setDraft({
                      ...draft,
                      rows: [
                        ...draft.rows,
                        { key: newKey(), component: null, qty: "1", scrap: "" },
                      ],
                    })
                  }
                >
                  {fm(am.addComponent)}
                </Button>
              </div>
              <p className="text-xs text-fg-muted">
                {fm(am.rulesHint, { item: item?.code ?? "" })}
              </p>
            </div>
          ) : null}
          {problems.length ? (
            <ul role="alert" className="list-disc ps-5 text-sm text-fg-danger" data-bom-problems="">
              {problems.map((p) => (
                <li key={`${p.kind}-${p.line}`}>{problemText(p)}</li>
              ))}
            </ul>
          ) : null}
          <div className="flex flex-wrap items-end gap-4">
            <label className={field}>
              {fm(am.labourPerUnit)}
              {editable ? (
                <Input
                  className="w-32 text-end"
                  inputMode="decimal"
                  value={draft.labour}
                  onChange={(e) => setDraft({ ...draft, labour: e.target.value })}
                />
              ) : (
                <span className="font-normal" data-bom-labour="">
                  {bom.labour_cost}
                </span>
              )}
            </label>
            {editable ? (
              <div className={`${field} min-w-72`}>
                <span id="bom-absorption">{fm(am.absorptionAccount)}</span>
                <AccountPicker
                  aria-labelledby="bom-absorption"
                  accounts={accounts}
                  context="journal"
                  value={draft.account}
                  onChange={(value) => setDraft({ ...draft, account: value })}
                  typeLabels={lineLabels.accountTypes}
                  emptyMessage={fm(am.noAccounts)}
                />
              </div>
            ) : bom.absorption_account ? (
              <p className={field}>
                {fm(am.absorptionAccount)}
                <span className="font-normal">{refLabel(bom.absorption_account)}</span>
              </p>
            ) : null}
          </div>
        </section>
      ) : null}

      {bom ? (
        <section
          aria-labelledby="bom-rollup"
          className="flex flex-col gap-3 rounded-lg border border-border p-4"
          data-bom-rollup=""
        >
          <h2 id="bom-rollup" className="text-lg font-semibold text-fg">
            {fm(am.rollUpTitle)}
          </h2>
          <div className="flex flex-wrap items-end gap-4">
            <div className={field}>
              <label htmlFor="bom-location">{fm(am.location)}</label>
              <select
                id="bom-location"
                className={select}
                value={location}
                onChange={(e) => setLocation(e.target.value)}
              >
                {locations.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.name}
                  </option>
                ))}
              </select>
            </div>
            <label className={field}>
              {fm(am.quantity)}
              <Input
                className="w-24 text-end"
                inputMode="decimal"
                value={quantity}
                aria-invalid={!quantityOk}
                onChange={(e) => setQuantity(e.target.value)}
              />
            </label>
          </div>
          {rollUp ? (
            <>
              <p className="text-sm text-fg-muted">
                {fm(am.rollUpAt, {
                  quantity: rollUp.quantity,
                  item: itemLabel,
                  location: rollUp.location?.name ?? locationName,
                })}
              </p>
              <dl className="grid max-w-md grid-cols-[1fr_auto] gap-x-6 gap-y-1 text-sm text-fg">
                <dt>{fm(am.components)}</dt>
                <dd className="text-end tabular-nums" data-rollup="components">
                  {rollUp.components}
                </dd>
                <dt>{fm(am.labour)}</dt>
                <dd className="text-end tabular-nums" data-rollup="labour">
                  {rollUp.labour}
                </dd>
                <dt className="font-semibold">{fm(am.total)}</dt>
                <dd className="text-end font-semibold tabular-nums" data-rollup="total">
                  {rollUp.total}
                </dd>
                <dt>{fm(am.unitCost)}</dt>
                <dd className="text-end tabular-nums" data-rollup="unit">
                  {trimDecimal(rollUp.unit_cost)}
                </dd>
              </dl>
            </>
          ) : null}
          {dirty ? <p className="text-xs text-fg-warning">{fm(am.rollUpSaved)}</p> : null}
          <p className="text-xs text-fg-muted">{fm(am.rollUpNote)}</p>
        </section>
      ) : null}

      {item?.type === "tracked" && boms && boms.length > 0 ? (
        <MaxBuildableIndicator max={inForce ? max : null} wanted={quantityOk ? quantity : "1"}>
          {inForce ? (
            <Button variant="primary" onClick={() => setBuilding(true)} data-open-build="">
              {fm(am.build)}
            </Button>
          ) : null}
        </MaxBuildableIndicator>
      ) : null}
      {item?.type === "tracked" && boms && boms.length > 0 ? (
        <BuildsCard org={org} builds={builds} onUnbuild={setUnbuilding} />
      ) : null}
      {item && boms ? (
        <BuildDialog
          org={org}
          open={building}
          item={{
            id: item.id,
            code: item.code,
            name: item.name,
            tracking_mode: item.tracking_mode ?? "none",
          }}
          boms={boms}
          locations={locations}
          location={location}
          today={today}
          onClose={() => setBuilding(false)}
          onBuilt={(build) => {
            setBuilding(false);
            setNotice({
              tone: "success",
              text: fm(am.built, {
                number: build.number,
                quantity: trimDecimal(build.quantity),
                item: itemLabel,
                unit: trimDecimal(build.unit_cost),
              }),
            });
            setTick((t) => t + 1);
            void loadBoms();
          }}
        />
      ) : null}
      <UnbuildDialog
        org={org}
        build={unbuilding}
        onClose={() => setUnbuilding(null)}
        onDone={(build) => {
          setUnbuilding(null);
          setNotice({
            tone: "success",
            text: fm(am.unbuilt, { number: build.number, location: build.location.name }),
          });
          setTick((t) => t + 1);
          void loadBoms();
        }}
      />
    </div>
  );
}
