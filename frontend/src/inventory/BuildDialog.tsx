"use client";

/**
 * Build dialog (H-08-T09, wireframe H-08.2) and unbuild dialog (wireframe H-08.3 markers 5–6).
 *
 * Build: assembly (the bill version in force on the date), quantity, location, date; the
 * max-buildable indicator for the quantity ("can build up to N", limiting component highlighted in
 * the table); per component the needed quantity (quantity × gross qty per unit, rounded up — from
 * the roll-up), on hand, current unit cost and cost, the batch / serial picker of tracked
 * components (H-06-T11 `TrackingCell` / `TrackingDialog`, FEFO suggestion for batches) and the
 * status — OK, Short (blocks the build) or Back-order (allowed for that component, doesn't
 * block); a batch- or serial-tracked assembly names its new batch / serials; the optional labour
 * / overhead amount (default: the bill's per-unit amount × quantity) and the absorption account
 * it credits; the preview components + labour = finished goods (× unit cost). "Build N" saves a
 * draft build (or updates the one a refused attempt left) and posts it; a 409 lists the short
 * components, a 423 the lock date. Cancel deletes a draft a refused attempt left.
 *
 * Unbuild: reason (required) and date (the build's by default); 409 (finished goods no longer on
 * hand) and 423 (lock date) are shown as returned.
 */
import { AccountPicker, Badge, Button, Dialog, Input, type PickerAccount } from "@numo9/ui";
import { useEffect, useMemo, useState } from "react";

import { accountsApi } from "@/accounts/api";
import { pickerAccount } from "@/accounts/picker";
import { useDocumentLinesLabels } from "@/documents/labels";
import { useFormatMessage } from "@/i18n";

import { refusal, type LocationRow } from "./api";
import {
  assemblyApi,
  type AssemblyItemRef,
  type Bom,
  type Build,
  type BuildRefusal,
  type MaxBuildable,
  type RollUp,
  type Shortage,
} from "./assemblyApi";
import {
  addMoney,
  availability,
  divideCost,
  multiplyMoney,
  trimDecimal,
  validQty,
  versionInForce,
} from "./assemblyMath";
import { am } from "./assemblyMessages";
import { MaxBuildableIndicator } from "./MaxBuildableIndicator";
import { TrackingCell, TrackingDialog, cleanTracking, type TrackedItem } from "./TrackingPicker";
import type { TrackingValue } from "./trackingApi";

const MONEY = /^\d+(\.\d{1,2})?$/;
const label = (ref: { code: string; name: string }) => `${ref.code} ${ref.name}`;

export interface BuildDialogProps {
  org: string;
  open: boolean;
  /** The assembled item (tracking mode for the units made). */
  item: TrackedItem;
  /** The item's bill versions: the one in force on the build date is used. */
  boms: readonly Bom[];
  locations: readonly LocationRow[];
  location: string;
  today: string;
  onClose: () => void;
  onBuilt: (build: Build) => void;
}

export function BuildDialog(props: Readonly<BuildDialogProps>) {
  if (!props.open) return null;
  return <BuildForm {...props} />;
}

function BuildForm({
  org,
  item,
  boms,
  locations,
  location: initialLocation,
  today,
  onClose,
  onBuilt,
}: Readonly<BuildDialogProps>) {
  const fm = useFormatMessage();
  const lineLabels = useDocumentLinesLabels("purchase");
  const [quantity, setQuantity] = useState("1");
  const [location, setLocation] = useState(initialLocation);
  const [date, setDate] = useState(today);
  const [reference, setReference] = useState("");
  const [labour, setLabour] = useState<string | null>(null);
  const [account, setAccount] = useState<string | null>(null);
  const [accounts, setAccounts] = useState<PickerAccount[]>([]);
  const [tracking, setTracking] = useState<Record<string, TrackingValue | null>>({});
  const [made, setMade] = useState<TrackingValue | null>(null);
  const [picking, setPicking] = useState<string | null>(null);
  const [rollUp, setRollUp] = useState<RollUp | null>(null);
  const [max, setMax] = useState<MaxBuildable | null>(null);
  const [draft, setDraft] = useState<Build | null>(null);
  const [shortages, setShortages] = useState<{ detail: string; rows: Shortage[] } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const bom = useMemo(() => versionInForce(boms, date), [boms, date]);
  const quantityOk = validQty(quantity);
  const qty = quantityOk ? trimDecimal(quantity.trim()) : "1";

  useEffect(() => {
    void accountsApi
      .list(org, "active")
      .then((r) => setAccounts(r.status === 200 ? r.body.results.map(pickerAccount) : []))
      .catch(() => setAccounts([]));
  }, [org]);
  useEffect(() => {
    setAccount((current) => current ?? bom?.absorption_account?.id ?? null);
  }, [bom]);

  useEffect(() => {
    if (!bom || !location) {
      setRollUp(null);
      return;
    }
    let live = true;
    void assemblyApi.rollUp(org, bom.id, { location, quantity: qty, date }).then((r) => {
      if (live) setRollUp(r.status === 200 ? r.body : null);
    });
    return () => {
      live = false;
    };
  }, [org, bom, location, qty, date]);

  useEffect(() => {
    if (!bom || !location) {
      setMax(null);
      return;
    }
    let live = true;
    void assemblyApi.maxBuildable(org, bom.id, location).then((r) => {
      if (live) setMax(r.status === 200 ? r.body : null);
    });
    return () => {
      live = false;
    };
  }, [org, bom, location]);

  const labourDefault = bom ? (multiplyMoney(bom.labour_cost, qty) ?? "0.00") : "0.00";
  const labourValue = labour ?? labourDefault;
  const labourOk = labourValue.trim() === "" || MONEY.test(labourValue.trim());
  const labourAmount = labourOk && labourValue.trim() !== "" ? labourValue.trim() : "0";
  const needsAccount = labourOk && !/^0*(\.0*)?$/.test(labourAmount) && !account;

  const held = useMemo(() => {
    const out: Record<string, { onHand: string; backorder: boolean }> = {};
    for (const row of max?.components ?? [])
      out[row.component.id] = { onHand: row.on_hand, backorder: row.backorder_allowed };
    return out;
  }, [max]);
  // The bill list leaves the lines out: the version in force with its lines (tracking modes).
  const [detail, setDetail] = useState<Bom | null>(null);
  useEffect(() => {
    if (!bom) {
      setDetail(null);
      return;
    }
    let live = true;
    void assemblyApi.bom(org, bom.id).then((r) => {
      if (live && r.status === 200) setDetail(r.body);
    });
    return () => {
      live = false;
    };
  }, [org, bom]);
  const trackedOf = (component: AssemblyItemRef): TrackedItem => ({
    id: component.id,
    code: component.code,
    name: component.name,
    tracking_mode:
      detail?.lines?.find((l) => l.component.id === component.id)?.component.tracking_mode ??
      component.tracking_mode ??
      "none",
  });

  const preview = rollUp ? addMoney(rollUp.components, labourAmount) : null;
  const unit = preview ? divideCost(preview, qty) : null;
  const limiting = max?.limiting?.id ?? "";
  const itemMode = item.tracking_mode ?? "none";
  const canSubmit = Boolean(bom) && quantityOk && labourOk && !needsAccount && !busy;

  const body = () => ({
    quantity: qty,
    location,
    date,
    labour_amount: labourAmount,
    absorption_account: account,
    reference: reference.trim(),
    tracking: cleanTracking(made),
    lines: (rollUp?.lines ?? [])
      .filter((line) => trackedOf(line.component).tracking_mode !== "none")
      .map((line) => ({
        component: line.component.id,
        tracking: cleanTracking(tracking[line.component.id]),
      })),
  });

  const submit = async () => {
    setBusy(true);
    setError("");
    setShortages(null);
    const saved = draft
      ? await assemblyApi.updateBuild(org, draft.id, { ...body(), version: draft.version })
      : await assemblyApi.createBuild(org, { item: item.id, ...body() });
    if (saved.status !== 200 && saved.status !== 201) {
      setBusy(false);
      setError(refusal(saved.body) || fm(am.failed));
      return;
    }
    setDraft(saved.body);
    const posted = await assemblyApi.postBuild(org, saved.body.id);
    setBusy(false);
    if (posted.status === 200) {
      onBuilt(posted.body);
      return;
    }
    const refused = posted.body as BuildRefusal;
    if (posted.status === 409 && refused.shortages?.length)
      setShortages({ detail: refusal(refused), rows: refused.shortages });
    else setError(refusal(refused) || fm(am.failed));
    // The refused post rolled back: the draft keeps its version and a later attempt updates it.
  };

  const cancel = () => {
    if (draft) void assemblyApi.deleteBuild(org, draft.id);
    onClose();
  };

  const cell = "px-2 py-2 align-middle";
  const head = `${cell} text-start font-semibold`;
  const end = `${cell} text-end tabular-nums`;
  const field = "flex flex-col gap-1 text-sm font-semibold text-fg";
  const select = "min-h-10 rounded-md border border-border bg-surface px-2 text-sm text-fg";
  const pickingLine = picking
    ? (rollUp?.lines ?? []).find((line) => line.component.id === picking)
    : undefined;

  return (
    <>
      <Dialog
        open
        onOpenChange={(next) => (next ? undefined : cancel())}
        title={fm(am.buildTitle, { item: label(item) })}
        description={fm(am.buildIntro)}
        closeLabel={fm(am.close)}
        size="lg"
        footer={
          <>
            <Button onClick={cancel}>{fm(am.cancel)}</Button>
            <Button
              variant="primary"
              onClick={() => void submit()}
              disabled={!canSubmit}
              data-build-submit=""
            >
              {fm(am.buildN, { quantity: qty })}
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-4" data-build-dialog="">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <p className={field}>
              {fm(am.assembly)}
              <span className="font-normal" data-build-assembly="">
                {bom
                  ? fm(am.assemblyVersion, { item: label(item), version: bom.version })
                  : label(item)}
              </span>
            </p>
            <label className={field}>
              {fm(am.quantity)}
              <Input
                inputMode="decimal"
                className="w-32 text-end"
                value={quantity}
                aria-invalid={!quantityOk}
                onChange={(e) => setQuantity(e.target.value)}
              />
            </label>
            <div className={field}>
              <label htmlFor="build-location">{fm(am.location)}</label>
              <select
                id="build-location"
                className={select}
                value={location}
                onChange={(e) => setLocation(e.target.value)}
              >
                {locations
                  .filter((l) => l.status === "active")
                  .map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.name}
                    </option>
                  ))}
              </select>
            </div>
            <label className={field}>
              {fm(am.date)}
              <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
            </label>
            <label className={field}>
              {fm(am.reference)}
              <Input value={reference} onChange={(e) => setReference(e.target.value)} />
            </label>
          </div>
          {!quantityOk ? <p className="text-sm text-fg-danger">{fm(am.invalidQuantity)}</p> : null}
          {!bom ? (
            <p role="alert" className="text-sm text-fg-danger">
              {fm(am.noBillOn, { date })}
            </p>
          ) : (
            <MaxBuildableIndicator max={max} wanted={qty} />
          )}

          {bom && rollUp ? (
            <div className="overflow-x-auto">
              <table
                className="w-full text-sm text-fg"
                aria-label={fm(am.componentsTable)}
                data-build-components=""
              >
                <thead className="bg-surface-muted">
                  <tr>
                    <th className={head}>{fm(am.colComponent)}</th>
                    <th className={`${cell} text-end font-semibold`}>{fm(am.colNeeded)}</th>
                    <th className={`${cell} text-end font-semibold`}>{fm(am.colOnHand)}</th>
                    <th className={`${cell} text-end font-semibold`}>{fm(am.colUnitCost)}</th>
                    <th className={`${cell} text-end font-semibold`}>{fm(am.colCost)}</th>
                    <th className={head}>{fm(am.colTracking)}</th>
                    <th className={head}>{fm(am.colStatus)}</th>
                  </tr>
                </thead>
                <tbody>
                  {rollUp.lines.map((line) => {
                    const stock = held[line.component.id];
                    const onHand = stock?.onHand ?? "0";
                    const status = availability(line.needed, onHand, stock?.backorder ?? false);
                    const tracked = trackedOf(line.component);
                    const isLimiting = line.component.id === limiting;
                    return (
                      <tr
                        key={line.component.id}
                        className={`border-t border-border ${isLimiting ? "bg-surface-warning-subtle" : ""}`}
                        data-build-line={line.component.code}
                        data-limiting={isLimiting ? "" : undefined}
                      >
                        <td className={cell}>
                          {label(line.component)}
                          {isLimiting ? (
                            <Badge tone="warning" className="ms-2">
                              {fm(am.limitingMark)}
                            </Badge>
                          ) : null}
                        </td>
                        <td className={end} data-needed="">
                          {line.needed}
                        </td>
                        <td className={end} data-on-hand="">
                          {onHand}
                        </td>
                        <td className={end}>{trimDecimal(line.unit_cost)}</td>
                        <td className={end}>{line.cost}</td>
                        <td className={`${cell} min-w-40`}>
                          <TrackingCell
                            id={`build-tracking-${line.component.id}`}
                            label={fm(am.trackingFor, { component: label(line.component) })}
                            item={tracked}
                            quantity={line.needed}
                            value={tracking[line.component.id] ?? undefined}
                            onOpen={() => setPicking(line.component.id)}
                          />
                        </td>
                        <td className={cell} data-status={status.state}>
                          {status.state === "ok" ? (
                            <Badge tone="success">{fm(am.statusOk)}</Badge>
                          ) : status.state === "short" ? (
                            <Badge tone="danger">
                              {fm(am.statusShort, { qty: status.missing })}
                            </Badge>
                          ) : (
                            <Badge tone="warning">
                              {fm(am.statusBackorder, { qty: status.missing })}
                            </Badge>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <p className="mt-1 text-xs text-fg-muted">{fm(am.fefoNote)}</p>
            </div>
          ) : null}

          {itemMode !== "none" ? (
            <div className="flex max-w-xs flex-col gap-1 text-sm font-semibold text-fg">
              {fm(am.madeTracking)}
              <TrackingCell
                id="build-tracking-made"
                label={fm(am.madeTracking)}
                item={item}
                quantity={qty}
                value={made ?? undefined}
                onOpen={() => setPicking("made")}
              />
            </div>
          ) : null}

          <div className="flex flex-wrap items-end gap-4">
            <label className={field}>
              {fm(am.labourAmount)}
              <Input
                inputMode="decimal"
                className="w-32 text-end"
                value={labourValue}
                aria-invalid={!labourOk}
                onChange={(e) => setLabour(e.target.value)}
              />
            </label>
            <div className={`${field} min-w-72`}>
              <span id="build-absorption">{fm(am.absorptionAccount)}</span>
              <AccountPicker
                aria-labelledby="build-absorption"
                accounts={accounts}
                context="journal"
                value={account}
                onChange={(value) => setAccount(value)}
                typeLabels={lineLabels.accountTypes}
                emptyMessage={fm(am.noAccounts)}
              />
            </div>
          </div>
          {!labourOk ? <p className="text-sm text-fg-danger">{fm(am.invalidLabour)}</p> : null}
          {needsAccount ? (
            <p className="text-sm text-fg-danger">{fm(am.labourNeedsAccount)}</p>
          ) : null}

          {rollUp && preview ? (
            <dl
              className="grid max-w-md grid-cols-[1fr_auto] gap-x-6 gap-y-1 text-sm text-fg"
              data-build-preview=""
            >
              <dt>{fm(am.componentsAtCost)}</dt>
              <dd className="text-end tabular-nums" data-preview="components">
                {rollUp.components}
              </dd>
              <dt>{fm(am.labour)}</dt>
              <dd className="text-end tabular-nums" data-preview="labour">
                {addMoney(labourAmount, "0")}
              </dd>
              <dt className="font-semibold">
                {fm(am.finishedGoods, { quantity: qty, unit: unit ?? "" })}
              </dt>
              <dd className="text-end font-semibold tabular-nums" data-preview="total">
                {preview}
              </dd>
            </dl>
          ) : null}

          {shortages ? (
            <div
              role="alert"
              className="rounded-md border border-border-danger bg-surface-danger-subtle p-3 text-sm text-fg"
              data-build-shortages=""
            >
              <p className="font-semibold">{fm(am.shortTitle)}</p>
              {shortages.detail ? <p>{shortages.detail}</p> : null}
              <ul className="list-disc ps-5">
                {shortages.rows.map((row) => (
                  <li key={row.component.id}>
                    {fm(am.shortLine, {
                      component: label(row.component),
                      onHand: row.on_hand,
                      needed: row.needed,
                    })}
                  </li>
                ))}
              </ul>
              <p>{fm(am.shortHint)}</p>
            </div>
          ) : null}
          {error ? (
            <p role="alert" className="text-sm text-fg-danger" data-build-error="">
              {error}
            </p>
          ) : null}
        </div>
      </Dialog>
      {picking === "made" ? (
        <TrackingDialog
          org={org}
          open
          item={item}
          quantity={Number(qty)}
          location={location}
          date={date}
          value={made ?? undefined}
          onClose={() => setPicking(null)}
          onDone={(value) => {
            setMade(value);
            setPicking(null);
          }}
        />
      ) : null}
      {picking && picking !== "made" && pickingLine ? (
        <TrackingDialog
          org={org}
          open
          item={trackedOf(pickingLine.component)}
          quantity={-Number(pickingLine.needed)}
          location={location}
          date={date}
          value={tracking[picking] ?? undefined}
          onClose={() => setPicking(null)}
          onDone={(value) => {
            setTracking((all) => ({ ...all, [picking]: value }));
            setPicking(null);
          }}
        />
      ) : null}
    </>
  );
}

export function UnbuildDialog({
  org,
  build,
  onClose,
  onDone,
}: Readonly<{
  org: string;
  build: Build | null;
  onClose: () => void;
  onDone: (build: Build) => void;
}>) {
  if (!build) return null;
  return <UnbuildForm org={org} build={build} onClose={onClose} onDone={onDone} />;
}

function UnbuildForm({
  org,
  build,
  onClose,
  onDone,
}: Readonly<{
  org: string;
  build: Build;
  onClose: () => void;
  onDone: (build: Build) => void;
}>) {
  const fm = useFormatMessage();
  const [reason, setReason] = useState("");
  const [date, setDate] = useState(build.date);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const field = "flex flex-col gap-1 text-sm font-semibold text-fg";

  const submit = async () => {
    if (!reason.trim()) {
      setError(fm(am.reasonNeeded));
      return;
    }
    setBusy(true);
    setError("");
    const r = await assemblyApi.unbuild(org, build.id, { reason: reason.trim(), date });
    setBusy(false);
    if (r.status === 200) onDone(r.body);
    else setError(refusal(r.body) || fm(am.failed));
  };

  return (
    <Dialog
      open
      onOpenChange={(next) => (next ? undefined : onClose())}
      title={fm(am.unbuildTitle, { number: build.number })}
      description={fm(am.unbuildIntro, {
        location: build.location.name,
        quantity: build.quantity,
        item: label(build.item),
      })}
      closeLabel={fm(am.close)}
      footer={
        <>
          <Button onClick={onClose}>{fm(am.cancel)}</Button>
          <Button
            variant="danger"
            onClick={() => void submit()}
            disabled={busy}
            data-unbuild-submit=""
          >
            {fm(am.unbuildConfirm)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3" data-unbuild-dialog="">
        <label className={field}>
          {fm(am.reason)}
          <Input
            value={reason}
            required
            aria-invalid={Boolean(error) && !reason.trim()}
            onChange={(e) => setReason(e.target.value)}
          />
        </label>
        <label className={field}>
          {fm(am.date)}
          <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
        {error ? (
          <p role="alert" className="text-sm text-fg-danger" data-unbuild-error="">
            {error}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}
