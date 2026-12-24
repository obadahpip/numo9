"use client";

/**
 * Corporate tax rates (G-08-T17) — two modes of one screen:
 *
 * - **platform** (`/console/tax-rates`, `platform.tax_rates.manage`): every effective-dated row
 *   per jurisdiction and type with its source, note and whether the client confirmed it; "Mark
 *   confirmed"; **Add a rate** (a change is a new row: "End the open rate the day before" is on by
 *   default, an overlap is refused by the server under its field); the practices' **proposals**
 *   with Accept (adds the rate) / Reject (reason required);
 * - **organisation** (`/o/:org/tax/corporate/rates`, `tax.corporate.view`): the same rows
 *   read-only and **Propose an override** to the platform owner (`tax.corporate.prepare`), with
 *   the organisation's proposals and their decisions.
 *
 * The computation reads the rows in force on each day of the tax year, so a rate effective next
 * year never changes this year's computation (the intro says so).
 */
import { Badge, Button, Checkbox, ErrorState, Input, SkeletonTable } from "@numo9/ui";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { refusalMessage, type Refusal } from "../api";
import { PROVINCES } from "../InputDialogs";
import { useDay, useMoney } from "../Waterfall";
import { orgRatesApi, platformRatesApi, type Proposal, type RateInput, type RateRow } from "./api";
import { ratesMessages as m } from "./messages";

const JURISDICTIONS = ["CA", ...PROVINCES];
const TYPES = { small_business: m.typeSmall, general: m.typeGeneral, abatement: m.typeAbatement };

type Mode = "platform" | "organisation";

function fieldErrors(body: Refusal): Record<string, string> {
  const found: Record<string, string> = {};
  for (const [key, value] of Object.entries(body)) {
    if (Array.isArray(value) && typeof value[0] === "string") found[key] = value[0];
  }
  return found;
}

function RatesTable({
  rows,
  mode,
  onConfirm,
}: {
  rows: RateRow[];
  mode: Mode;
  onConfirm: (row: RateRow) => void;
}) {
  const fm = useFormatMessage();
  const money = useMoney();
  const day = useDay();
  return (
    <div className="relative overflow-x-auto" data-table-scroll="">
      <table className="w-full text-sm" data-testid="rates-table">
        <thead>
          <tr className="text-fg-muted">
            {[
              m.colJurisdiction,
              m.colType,
              m.colRate,
              m.colLimit,
              m.colFrom,
              m.colTo,
              m.colSource,
              m.colConfirmed,
            ].map((header) => (
              <th
                key={header.id}
                scope="col"
                className="py-2 pe-4 text-start text-xs font-semibold whitespace-nowrap text-fg-muted"
              >
                {fm(header)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr
              key={row.id}
              className="border-t border-border align-top"
              data-rate={`${row.jurisdiction}-${row.rate_type}-${row.effective_from}`}
            >
              <th scope="row" className="py-2 pe-4 text-start font-semibold">
                {row.jurisdiction_label}
              </th>
              <td className="py-2 pe-4">{row.rate_type_label}</td>
              <td className="py-2 pe-4 tabular-nums">{fm(m.ratePercent, { rate: row.rate })}</td>
              <td className="py-2 pe-4 tabular-nums">
                {row.business_limit ? money(row.business_limit) : fm(m.no)}
              </td>
              <td className="py-2 pe-4 whitespace-nowrap">{day(row.effective_from)}</td>
              <td className="py-2 pe-4 whitespace-nowrap">
                {row.effective_to ? day(row.effective_to) : fm(m.open)}
              </td>
              <td className="max-w-md py-2 pe-4 text-xs break-words">
                {row.source}
                {row.note ? <span className="block text-fg-muted">{row.note}</span> : null}
              </td>
              <td>
                {row.client_confirmed ? (
                  <Badge tone="success">{fm(m.yes)}</Badge>
                ) : mode === "platform" ? (
                  <Button
                    size="sm"
                    variant="secondary"
                    aria-label={fm(m.confirmRateLabel, {
                      jurisdiction: row.jurisdiction,
                      type: row.rate_type_label,
                      date: day(row.effective_from),
                    })}
                    onClick={() => onConfirm(row)}
                  >
                    {fm(m.confirmRate)}
                  </Button>
                ) : (
                  <Badge tone="warning">{fm(m.no)}</Badge>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RateForm({
  mode,
  onSubmit,
}: {
  mode: Mode;
  onSubmit: (body: RateInput) => Promise<Refusal | null>;
}) {
  const fm = useFormatMessage();
  const [values, setValues] = useState<RateInput>({
    jurisdiction: "ON",
    rate_type: "small_business",
    rate: "",
    business_limit: "",
    effective_from: "",
    effective_to: "",
    source: "",
    note: "",
    end_previous: true,
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const set = (patch: Partial<RateInput>) => setValues((current) => ({ ...current, ...patch }));

  async function submit() {
    setBusy(true);
    setErrors({});
    const body: RateInput = {
      ...values,
      business_limit:
        values.rate_type === "small_business" && values.business_limit
          ? values.business_limit
          : null,
      effective_to: values.effective_to || null,
    };
    if (mode === "organisation") delete body.end_previous;
    const refused = await onSubmit(body);
    setBusy(false);
    if (refused) setErrors(fieldErrors(refused));
  }

  const field = (name: keyof RateInput, label: string, type = "text") => (
    <label className="flex flex-col gap-1 text-sm font-semibold">
      {label}
      <Input
        type={type}
        value={String(values[name] ?? "")}
        aria-invalid={errors[name] ? true : undefined}
        aria-describedby={errors[name] ? `rate-${name}-error` : undefined}
        onChange={(event) => set({ [name]: event.target.value } as Partial<RateInput>)}
      />
      {errors[name] ? (
        <span id={`rate-${name}-error`} className="text-xs font-normal text-fg-danger">
          {errors[name]}
        </span>
      ) : null}
    </label>
  );
  return (
    <section
      aria-labelledby="rate-form"
      className="flex flex-col gap-3 rounded-md border border-border p-4"
      data-testid="rate-form"
    >
      <h2 id="rate-form" className="text-lg font-semibold">
        {fm(mode === "platform" ? m.addTitle : m.proposeTitle)}
      </h2>
      {mode === "organisation" ? (
        <p className="text-sm text-fg-muted">{fm(m.proposeIntro)}</p>
      ) : null}
      <div className="grid gap-3 md:grid-cols-3">
        <label className="flex flex-col gap-1 text-sm font-semibold">
          {fm(m.fieldJurisdiction)}
          <select
            className="rounded-md border border-border p-2"
            value={values.jurisdiction}
            onChange={(event) => set({ jurisdiction: event.target.value })}
          >
            {JURISDICTIONS.map((code) => (
              <option key={code} value={code}>
                {code}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-semibold">
          {fm(m.fieldType)}
          <select
            className="rounded-md border border-border p-2"
            value={values.rate_type}
            onChange={(event) => set({ rate_type: event.target.value })}
          >
            {Object.entries(TYPES).map(([key, message]) => (
              <option key={key} value={key}>
                {fm(message)}
              </option>
            ))}
          </select>
        </label>
        {field("rate", fm(m.fieldRate))}
        {values.rate_type === "small_business" ? field("business_limit", fm(m.fieldLimit)) : null}
        {field("effective_from", fm(m.fieldFrom), "date")}
        {field("effective_to", fm(m.fieldTo), "date")}
        {mode === "platform" ? field("source", fm(m.fieldSource)) : null}
        {field("note", fm(mode === "platform" ? m.fieldNote : m.fieldWhy))}
      </div>
      {mode === "platform" ? (
        <Checkbox
          checked={values.end_previous ?? true}
          onCheckedChange={(checked) => set({ end_previous: checked === true })}
          label={fm(m.endPrevious)}
        />
      ) : null}
      <div>
        <Button
          variant="primary"
          onClick={() => void submit()}
          disabled={busy || !values.rate || !values.effective_from}
        >
          {fm(mode === "platform" ? m.add : m.propose)}
        </Button>
      </div>
    </section>
  );
}

function ProposalsList({
  proposals,
  mode,
  onDecide,
}: {
  proposals: Proposal[];
  mode: Mode;
  onDecide: (proposal: Proposal, accept: boolean, note: string) => void;
}) {
  const fm = useFormatMessage();
  const day = useDay();
  const [notes, setNotes] = useState<Record<string, string>>({});
  return (
    <section
      aria-labelledby="rate-proposals"
      className="flex flex-col gap-2"
      data-testid="rate-proposals"
    >
      <h2 id="rate-proposals" className="text-lg font-semibold">
        {fm(m.proposalsTitle)}
      </h2>
      {proposals.length === 0 ? <p className="text-sm">{fm(m.noProposals)}</p> : null}
      <ul className="flex flex-col gap-2">
        {proposals.map((proposal) => (
          <li key={proposal.id} className="rounded-md border border-border p-3 text-sm">
            <span className="flex flex-wrap items-center gap-2">
              <strong>
                {fm(m.proposalLine, {
                  jurisdiction: proposal.jurisdiction,
                  type: proposal.rate_type,
                  rate: proposal.rate,
                  date: day(proposal.effective_from),
                  organisation: proposal.organisation,
                })}
              </strong>
              <Badge
                tone={
                  proposal.status === "accepted"
                    ? "success"
                    : proposal.status === "rejected"
                      ? "danger"
                      : "warning"
                }
              >
                {proposal.status_label}
              </Badge>
            </span>
            <span className="block text-fg-muted">
              {fm(m.proposalBy, {
                name: proposal.proposed_by ?? proposal.practice ?? "—",
                note: proposal.note,
              })}
            </span>
            {proposal.decision_note ? (
              <span className="block">{fm(m.decisionNote, { note: proposal.decision_note })}</span>
            ) : null}
            {mode === "platform" && proposal.status === "pending" ? (
              <span className="mt-2 flex flex-wrap items-end gap-2">
                <Button variant="primary" size="sm" onClick={() => onDecide(proposal, true, "")}>
                  {fm(m.accept)}
                </Button>
                <label className="flex flex-col gap-1 text-xs font-semibold">
                  {fm(m.rejectNote)}
                  <Input
                    value={notes[proposal.id] ?? ""}
                    onChange={(event) =>
                      setNotes((current) => ({ ...current, [proposal.id]: event.target.value }))
                    }
                  />
                </label>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={!(notes[proposal.id] ?? "").trim()}
                  onClick={() => onDecide(proposal, false, notes[proposal.id] ?? "")}
                >
                  {fm(m.reject)}
                </Button>
              </span>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function RatesScreen({ mode, org }: { mode: Mode; org?: string }) {
  const fm = useFormatMessage();
  const day = useDay();
  const [rates, setRates] = useState<RateRow[] | null>(null);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [filter, setFilter] = useState("");
  const [failed, setFailed] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setFailed(false);
    if (mode === "platform") {
      const [list, pending] = await Promise.all([
        platformRatesApi.list(),
        platformRatesApi.proposals(),
      ]);
      if (list.status !== 200) return setFailed(true);
      setRates(list.body.rates);
      setProposals(pending.status === 200 ? pending.body.proposals : []);
      return;
    }
    const list = await orgRatesApi.list(org ?? "");
    if (list.status !== 200) return setFailed(true);
    setRates(list.body.rates);
    setProposals(list.body.proposals);
  }, [mode, org]);

  useEffect(() => {
    void load();
  }, [load]);

  const shown = useMemo(
    () => (rates ?? []).filter((row) => !filter || row.jurisdiction === filter),
    [rates, filter],
  );

  async function submit(body: RateInput): Promise<Refusal | null> {
    setNotice(null);
    if (mode === "platform") {
      const result = await platformRatesApi.add(body);
      if (result.status !== 201) return result.body;
      setNotice(
        fm(m.added, {
          jurisdiction: result.body.jurisdiction,
          rate: result.body.rate,
          date: day(result.body.effective_from),
        }),
      );
    } else {
      const result = await orgRatesApi.propose(org ?? "", body);
      if (result.status !== 201) return result.body;
      setNotice(fm(m.proposed));
    }
    await load();
    return null;
  }

  async function confirmRate(row: RateRow) {
    const result = await platformRatesApi.confirm(row.id);
    if (result.status !== 200) setError(refusalMessage(result.body) ?? fm(m.failed));
    await load();
  }

  async function decideProposal(proposal: Proposal, accept: boolean, note: string) {
    setError(null);
    const result = await platformRatesApi.decide(proposal.id, { accept, note });
    if (result.status !== 200) setError(refusalMessage(result.body) ?? fm(m.failed));
    await load();
  }

  if (failed)
    return <ErrorState title={fm(m.failed)} retryLabel={fm(m.retry)} onRetry={() => void load()} />;
  if (!rates) {
    return (
      <div aria-busy="true">
        <p className="sr-only" role="status">
          {fm(m.loading)}
        </p>
        <SkeletonTable rows={8} columns={6} />
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">
          {fm(mode === "platform" ? m.platformTitle : m.orgTitle)}
        </h1>
        <p className="max-w-3xl text-sm text-fg-muted">{fm(m.intro)}</p>
        <p className="text-sm text-fg-warning">{fm(m.clientToConfirm)}</p>
      </header>
      {notice ? (
        <p role="status" className="rounded-md bg-surface-inverse p-3 text-fg-inverse">
          {notice}
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="text-fg-danger">
          {error}
        </p>
      ) : null}
      <label className="flex items-center gap-2 text-sm font-semibold">
        {fm(m.filter)}
        <select
          className="rounded-md border border-border p-2"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
        >
          <option value="">{fm(m.all)}</option>
          {JURISDICTIONS.map((code) => (
            <option key={code} value={code}>
              {code}
            </option>
          ))}
        </select>
      </label>
      <div className="overflow-x-auto">
        <RatesTable rows={shown} mode={mode} onConfirm={(row) => void confirmRate(row)} />
      </div>
      <RateForm mode={mode} onSubmit={submit} />
      <ProposalsList
        proposals={proposals}
        mode={mode}
        onDecide={(p, a, n) => void decideProposal(p, a, n)}
      />
    </div>
  );
}
