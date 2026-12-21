"use client";

/**
 * Employee profile (M-01-T12, wireframe m01-301), `/o/:org/people/employees/:id`: header (name,
 * employee no., type, province of employment, hire date, status chip, the status actions allowed
 * now), and nine tabs — Overview · Job & pay · Tax · Benefits · Bank · Leave · Documents · Pay
 * history · Audit — on `Alt+1` … `Alt+9` (←/→ also move between tabs). Overview edits identity,
 * contact and address (Province, Postal code) and employment, shows the masked SIN, the
 * effective-dated province of employment with "change province from a date", and the employment
 * periods. Bank shows the masked account and takes new details. Job & pay and Tax are stubs that
 * name the deliverable bringing their data (N-02 / N-03), like Benefits, Leave, Documents and Pay
 * history. Audit opens the record's history (A-04): changes show "SIN — changed", never values.
 *
 * Save with the button or `Ctrl+S` (only the changed fields are sent; field errors from the server
 * show under their fields); Discard reverts. Leaving the page with unsaved changes asks first
 * (`useUnsavedChangesGuard`); switching tabs keeps the changes.
 */
import {
  Badge,
  Button,
  Dialog,
  ErrorState,
  UnsavedChangesDialog,
  formatDate,
  useUnsavedChangesGuard,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";

import { RecordHistory } from "@/audit/RecordHistory";
import { useFormatMessage } from "@/i18n";

import {
  PROVINCES,
  workersApi,
  type FieldErrors,
  type Province,
  type StatusAction,
  type Worker,
  type WorkerInput,
} from "./api";
import { pm, prm } from "./messages";
import { WorkerStatusChip } from "./WorkerList";

export const TABS = [
  "overview",
  "job",
  "tax",
  "benefits",
  "bank",
  "leave",
  "documents",
  "payHistory",
  "audit",
  "onboarding",
] as const;
export type ProfileTab = (typeof TABS)[number];

type Editable = Omit<WorkerInput, "bank" | "sin" | "status">;
const EDITABLE: (keyof Editable)[] = [
  "legal_first_name",
  "legal_last_name",
  "preferred_name",
  "date_of_birth",
  "language",
  "email",
  "phone",
  "address_line1",
  "address_line2",
  "city",
  "province",
  "postal_code",
  "hire_date",
  "pay_method",
];

/** The fields that differ from the loaded record (what Save sends). */
export function changedFields(worker: Worker, draft: Editable): Editable {
  const changes: Record<string, unknown> = {};
  for (const key of EDITABLE) {
    const now = draft[key] ?? null;
    const before = (worker[key as keyof Worker] as unknown) ?? null;
    if (key in draft && now !== before && !(now === "" && before === null)) changes[key] = now;
  }
  return changes as Editable;
}

function TextInput({
  label,
  value,
  onChange,
  errors,
  type = "text",
  required = false,
  disabled = false,
  autoComplete,
  name,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  errors?: string[];
  type?: string;
  required?: boolean;
  disabled?: boolean;
  autoComplete?: string;
  name: string;
}) {
  const id = useId();
  const errorId = `${id}-error`;
  return (
    <div className="grid gap-1" data-field={name}>
      <label
        htmlFor={id}
        className={`text-sm font-medium text-fg ${
          required ? "after:ms-0.5 after:text-fg-danger after:content-['*']" : ""
        }`}
      >
        {label}
      </label>
      <input
        id={id}
        type={type}
        value={value}
        disabled={disabled}
        required={required}
        autoComplete={autoComplete}
        aria-invalid={errors?.length ? true : undefined}
        aria-describedby={errors?.length ? errorId : undefined}
        onChange={(event) => onChange(event.target.value)}
        className="min-h-11 rounded-md border border-border-strong bg-surface px-3 text-sm text-fg disabled:bg-surface-muted"
      />
      {errors?.length ? (
        <p id={errorId} className="text-sm font-medium text-fg-danger">
          {errors.join(" ")}
        </p>
      ) : null}
    </div>
  );
}

function SelectInput({
  label,
  value,
  onChange,
  options,
  errors,
  disabled = false,
  name,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
  errors?: string[];
  disabled?: boolean;
  name: string;
}) {
  const id = useId();
  return (
    <div className="grid gap-1" data-field={name}>
      <label htmlFor={id} className="text-sm font-medium text-fg">
        {label}
      </label>
      <select
        id={id}
        value={value}
        disabled={disabled}
        aria-invalid={errors?.length ? true : undefined}
        onChange={(event) => onChange(event.target.value)}
        className="min-h-11 rounded-md border border-border-strong bg-surface px-2 text-sm text-fg"
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      {errors?.length ? (
        <p className="text-sm font-medium text-fg-danger">{errors.join(" ")}</p>
      ) : null}
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-3" aria-label={title}>
      <h2 className="text-base font-semibold text-fg">{title}</h2>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{children}</div>
    </section>
  );
}

/** What the SIN area shows; M-01-T13 puts the MaskedField here. */
export type SinSlot = (worker: Worker) => ReactNode;

export interface WorkerProfileProps {
  org: string;
  id: string;
  /** May the person change the worker (`hr.worker.edit`)? */
  canEdit?: boolean;
  navigate?: (href: string) => void;
  /** Renders the SIN (masked) — the MaskedField of M-01-T13 by default. */
  renderSin?: SinSlot;
  /** Renders the bank account (masked) on the Bank tab. */
  renderBank?: SinSlot;
  /** Renders the Job & pay tab's content above its stub (M-02-T11: the assignment panel). */
  renderJob?: SinSlot;
  /** Renders the Leave tab (M-03-T14: balances, ledger, adjustment). */
  renderLeave?: SinSlot;
  /** The tab opened first (`?tab=tax` — pay-run pre-flight fix links, N-02-T15). */
  initialTab?: ProfileTab;
  /** Renders the Benefits tab (N-03-T14: pay items and the automobile calculator). */
  renderBenefits?: SinSlot;
  /** Renders the Tax tab (M-04-T12: the TD1 helper). */
  renderTax?: SinSlot;
  /** Renders the Onboarding tab (M-04-T11: the onboarding / offboarding checklist). */
  renderOnboarding?: SinSlot;
  /** Renders next to the status chip (N-11-T10: the classification badge). */
  renderBadge?: SinSlot;
  /** Renders the self-service access panel at the end of Overview (M-06-T11: invite / link). */
  renderSelfService?: SinSlot;
}

export function WorkerProfile({
  org,
  id,
  canEdit = true,
  navigate,
  renderSin,
  renderBank,
  renderJob,
  renderLeave,
  initialTab = "overview",
  renderBenefits,
  renderBadge,
  renderOnboarding,
  renderTax,
  renderSelfService,
}: Readonly<WorkerProfileProps>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [worker, setWorker] = useState<Worker | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error" | "missing">("loading");
  const [attempt, setAttempt] = useState(0);
  const [draft, setDraft] = useState<Editable>({});
  const [bank, setBank] = useState({ institution: "", transit: "", account: "" });
  const [errors, setErrors] = useState<FieldErrors>({});
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [tab, setTab] = useState<ProfileTab>(initialTab);
  const [pendingAction, setPendingAction] = useState<StatusAction | null>(null);
  const [move, setMove] = useState<{ province: Province | ""; from: string }>({
    province: "",
    from: "",
  });
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  useEffect(() => {
    let cancelled = false;
    setState("loading");
    void workersApi.get(org, id).then((result) => {
      if (cancelled) return;
      if (result.status === 200) {
        setWorker(result.body);
        setDraft({});
        setState("ready");
      } else setState(result.status === 404 ? "missing" : "error");
    });
    return () => {
      cancelled = true;
    };
  }, [org, id, attempt]);

  const changes = useMemo(() => (worker ? changedFields(worker, draft) : {}), [worker, draft]);
  const bankTyped = Boolean(bank.institution || bank.transit || bank.account);
  const dirty = Object.keys(changes).length > 0 || bankTyped;
  const guard = useUnsavedChangesGuard(dirty, navigate);

  const value = (key: keyof Editable): string => {
    const own = draft[key];
    if (own !== undefined && own !== null) return String(own);
    const loaded = worker?.[key as keyof Worker];
    return loaded === null || loaded === undefined ? "" : String(loaded);
  };
  const set = (key: keyof Editable) => (next: string) =>
    setDraft((current) => ({ ...current, [key]: next }));

  const save = useCallback(async () => {
    if (!worker || !dirty || saving || !canEdit) return;
    setSaving(true);
    setNotice("");
    const body: WorkerInput = { ...changes };
    if (bankTyped) body.bank = bank;
    const result = await workersApi.update(org, worker.id, body);
    setSaving(false);
    if (result.status === 200) {
      setWorker(result.body);
      setDraft({});
      setBank({ institution: "", transit: "", account: "" });
      setErrors({});
      setNotice(fm(prm.saved));
    } else {
      setErrors(result.status === 400 ? (result.body as unknown as FieldErrors) : {});
      setNotice(fm(prm.saveFailed));
    }
  }, [worker, dirty, saving, canEdit, changes, bankTyped, bank, org, fm]);

  const discard = () => {
    setDraft({});
    setBank({ institution: "", transit: "", account: "" });
    setErrors({});
    setNotice("");
  };

  // Ctrl+S saves; Alt+1 … Alt+9 open the tabs.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
        event.preventDefault();
        void save();
        return;
      }
      if (event.altKey && /^[1-9]$/.test(event.key)) {
        const next = TABS[Number(event.key) - 1];
        if (next) {
          event.preventDefault();
          setTab(next);
          tabRefs.current[next]?.focus();
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [save]);

  const act = async (action: StatusAction, day?: string, reason?: string) => {
    if (!worker) return;
    const result = await workersApi.status(org, worker.id, { action, day, reason });
    if (result.status === 200) {
      setWorker(result.body);
      setPendingAction(null);
      setNotice(fm(pm.status, { status: result.body.status }));
    } else {
      const body = result.body as unknown as FieldErrors;
      const reasonText = Object.values(body ?? {})
        .flat()
        .join(" ");
      setNotice(fm(prm.actionFailed, { reason: reasonText }));
    }
  };

  const recordMove = async () => {
    if (!worker || !move.province || !move.from) return;
    const result = await workersApi.update(org, worker.id, {
      province_of_employment: move.province,
      province_effective_from: move.from,
    });
    if (result.status === 200) {
      setWorker(result.body);
      setMove({ province: "", from: "" });
      setErrors({});
    } else setErrors(result.body as unknown as FieldErrors);
  };

  if (state === "loading") return <p role="status">{fm(prm.loading)}</p>;
  if (state === "missing") return <p role="alert">{fm(prm.notFound)}</p>;
  if (state === "error" || !worker)
    return (
      <ErrorState
        title={fm(prm.failed)}
        retryLabel={fm(prm.confirm)}
        onRetry={() => setAttempt((n) => n + 1)}
      />
    );

  const provinceOptions = PROVINCES.map((code) => ({
    value: code,
    label: fm(pm.province, { code }),
  }));
  const initials = `${(worker.preferred_name || worker.legal_first_name)[0] ?? ""}${worker.legal_last_name[0] ?? ""}`;
  const disabled = !canEdit;

  const overview = (
    <div className="flex flex-col gap-6">
      <Section title={fm(prm.identity)}>
        <TextInput
          name="legal_first_name"
          label={fm(prm.legalFirst)}
          value={value("legal_first_name")}
          onChange={set("legal_first_name")}
          errors={errors.legal_first_name}
          required
          disabled={disabled}
        />
        <TextInput
          name="legal_last_name"
          label={fm(prm.legalLast)}
          value={value("legal_last_name")}
          onChange={set("legal_last_name")}
          errors={errors.legal_last_name}
          required
          disabled={disabled}
        />
        <TextInput
          name="preferred_name"
          label={fm(prm.preferred)}
          value={value("preferred_name")}
          onChange={set("preferred_name")}
          errors={errors.preferred_name}
          disabled={disabled}
        />
        <TextInput
          name="date_of_birth"
          type="date"
          label={fm(prm.dob)}
          value={value("date_of_birth")}
          onChange={set("date_of_birth")}
          errors={errors.date_of_birth}
          disabled={disabled}
        />
        <SelectInput
          name="language"
          label={fm(prm.language)}
          value={value("language")}
          onChange={set("language")}
          options={["en-ca", "fr-ca"].map((code) => ({
            value: code,
            label: fm(prm.languageName, { code: code.replace("-", "_") }),
          }))}
          disabled={disabled}
        />
        <div className="grid gap-1" data-field="sin">
          <span className="text-sm font-medium text-fg">{fm(prm.sin)}</span>
          {renderSin ? (
            renderSin(worker)
          ) : (
            <span className="font-mono" data-sin-mask="">
              {worker.sin.masked}
            </span>
          )}
          {errors.sin?.length ? (
            <p className="text-sm font-medium text-fg-danger">{errors.sin.join(" ")}</p>
          ) : null}
        </div>
      </Section>
      <Section title={fm(prm.contactSection)}>
        <TextInput
          name="email"
          type="email"
          label={fm(prm.email)}
          value={value("email")}
          onChange={set("email")}
          errors={errors.email}
          disabled={disabled}
        />
        <TextInput
          name="phone"
          type="tel"
          label={fm(prm.phone)}
          value={value("phone")}
          onChange={set("phone")}
          errors={errors.phone}
          disabled={disabled}
        />
        <TextInput
          name="address_line1"
          label={fm(prm.address1)}
          value={value("address_line1")}
          onChange={set("address_line1")}
          errors={errors.address_line1}
          disabled={disabled}
        />
        <TextInput
          name="address_line2"
          label={fm(prm.address2)}
          value={value("address_line2")}
          onChange={set("address_line2")}
          disabled={disabled}
        />
        <TextInput
          name="city"
          label={fm(prm.city)}
          value={value("city")}
          onChange={set("city")}
          disabled={disabled}
        />
        <SelectInput
          name="province"
          label={fm(prm.province)}
          value={value("province")}
          onChange={set("province")}
          options={[{ value: "", label: fm(prm.noProvince) }, ...provinceOptions]}
          errors={errors.province}
          disabled={disabled}
        />
        <TextInput
          name="postal_code"
          label={fm(prm.postalCode)}
          value={value("postal_code")}
          onChange={(next) => set("postal_code")(next.toUpperCase())}
          errors={errors.postal_code}
          disabled={disabled}
          autoComplete="postal-code"
        />
      </Section>
      <Section title={fm(prm.employment)}>
        <TextInput
          name="hire_date"
          type="date"
          label={fm(prm.hireDate)}
          value={value("hire_date")}
          onChange={set("hire_date")}
          errors={errors.hire_date}
          required
          disabled={disabled}
        />
        <TextInput
          name="termination_date"
          type="date"
          label={fm(prm.terminationDate)}
          value={worker.termination_date ?? ""}
          onChange={() => undefined}
          disabled
        />
        <SelectInput
          name="pay_method"
          label={fm(prm.payMethod)}
          value={value("pay_method")}
          onChange={set("pay_method")}
          options={(["direct_deposit", "cheque"] as const).map((method) => ({
            value: method,
            label: fm(pm.payMethod, { method }),
          }))}
          disabled={disabled}
        />
        <div className="grid gap-1">
          <span className="text-sm font-medium text-fg">{fm(prm.linkedContact)}</span>
          <span className="text-sm text-fg">{worker.contact?.name ?? fm(prm.noContact)}</span>
        </div>
      </Section>
      <section className="flex flex-col gap-3" aria-label={fm(prm.provinceOfEmployment)}>
        <h2 className="text-base font-semibold text-fg">{fm(prm.provinceOfEmployment)}</h2>
        <p className="text-xs text-fg-muted">{fm(prm.provinceHint)}</p>
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full max-w-xl text-sm" data-province-history="">
            <thead>
              <tr className="text-start text-fg-muted">
                <th scope="col" className="py-1 text-start">
                  {fm(prm.historyFrom)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(prm.historyTo)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(prm.historyProvince)}
                </th>
              </tr>
            </thead>
            <tbody>
              {worker.province_history.map((row) => (
                <tr key={row.effective_from} className="border-t border-border">
                  <td className="py-1">{formatDate(row.effective_from, { locale })}</td>
                  <td className="py-1">
                    {row.effective_to ? formatDate(row.effective_to, { locale }) : fm(prm.present)}
                  </td>
                  <td className="py-1">
                    {fm(pm.province, { code: row.province })}
                    {row.province === worker.province_of_employment && !row.effective_to ? (
                      <Badge tone="info" className="ms-2">
                        {fm(prm.current)}
                      </Badge>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {canEdit ? (
          <fieldset className="flex flex-wrap items-end gap-3" data-province-move="">
            <legend className="mb-2 text-sm font-semibold text-fg">{fm(prm.moveTitle)}</legend>
            <SelectInput
              name="move_province"
              label={fm(prm.moveProvince)}
              value={move.province}
              onChange={(next) => setMove((m) => ({ ...m, province: next as Province }))}
              options={[{ value: "", label: fm(prm.noProvince) }, ...provinceOptions]}
            />
            <TextInput
              name="move_from"
              type="date"
              label={fm(prm.moveFrom)}
              value={move.from}
              onChange={(next) => setMove((m) => ({ ...m, from: next }))}
              errors={errors.effective_from}
            />
            <Button
              size="sm"
              onClick={() => void recordMove()}
              disabled={!move.province || !move.from}
            >
              {fm(prm.moveApply)}
            </Button>
          </fieldset>
        ) : null}
      </section>
      <section className="flex flex-col gap-2" aria-label={fm(prm.periods)}>
        <h2 className="text-base font-semibold text-fg">{fm(prm.periods)}</h2>
        <ul className="text-sm text-fg">
          {worker.employment_periods.map((period) => (
            <li key={period.start_date}>
              {fm(prm.period, {
                start: formatDate(period.start_date, { locale }),
                end: period.end_date ? formatDate(period.end_date, { locale }) : fm(prm.present),
              })}
              {period.termination_reason ? (
                <span className="ms-2 text-fg-muted">{period.termination_reason}</span>
              ) : null}
            </li>
          ))}
        </ul>
      </section>
      {renderSelfService ? renderSelfService(worker) : null}
    </div>
  );

  const bankTab = (
    <div className="flex max-w-2xl flex-col gap-4">
      <p className="text-sm text-fg-muted">{fm(prm.bankIntro)}</p>
      <div className="grid gap-1" data-field="bank">
        <span className="text-sm font-medium text-fg">{fm(prm.bankAccount)}</span>
        {renderBank ? (
          renderBank(worker)
        ) : (
          <span className="font-mono" data-bank-mask="">
            {worker.bank.masked}
          </span>
        )}
      </div>
      {canEdit ? (
        <fieldset className="grid gap-3 md:grid-cols-3">
          <legend className="mb-2 text-sm text-fg-muted">{fm(prm.bankReplace)}</legend>
          <TextInput
            name="bank_institution"
            label={fm(prm.bankInstitution)}
            value={bank.institution}
            onChange={(next) => setBank((b) => ({ ...b, institution: next }))}
            errors={errors.bank_institution}
            autoComplete="off"
          />
          <TextInput
            name="bank_transit"
            label={fm(prm.bankTransit)}
            value={bank.transit}
            onChange={(next) => setBank((b) => ({ ...b, transit: next }))}
            errors={errors.bank_transit}
            autoComplete="off"
          />
          <TextInput
            name="bank_account"
            label={fm(prm.bankAccountNumber)}
            value={bank.account}
            onChange={(next) => setBank((b) => ({ ...b, account: next }))}
            errors={errors.bank_account}
            autoComplete="off"
          />
        </fieldset>
      ) : null}
    </div>
  );

  const panel = (current: ProfileTab): ReactNode => {
    if (current === "overview") return overview;
    if (current === "bank") return bankTab;
    if (current === "benefits" && renderBenefits) return renderBenefits(worker);
    if (current === "job" && renderJob)
      return (
        <div className="flex flex-col gap-4">
          {renderJob(worker)}
          <p className="rounded-md border border-dashed border-border p-4 text-sm text-fg-muted">
            {fm(prm.stub, { tab: current })}
          </p>
        </div>
      );
    if (current === "leave" && renderLeave) return renderLeave(worker);
    if (current === "onboarding" && renderOnboarding) return renderOnboarding(worker);
    if (current === "tax" && renderTax) return renderTax(worker);
    if (current === "audit")
      return (
        <div className="flex flex-col gap-3">
          <p className="text-sm text-fg-muted">{fm(prm.auditIntro)}</p>
          <div>
            <RecordHistory
              org={org}
              type="people.Worker"
              id={worker.id}
              label={worker.display_name}
            />
          </div>
        </div>
      );
    return (
      <p className="rounded-md border border-dashed border-border p-4 text-sm text-fg-muted">
        {fm(prm.stub, { tab: current })}
      </p>
    );
  };

  return (
    <div className="flex flex-col gap-5" data-worker-profile={worker.id}>
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-center gap-4">
          <span
            aria-hidden="true"
            className="flex size-14 items-center justify-center rounded-full bg-surface-muted text-lg font-semibold"
          >
            {initials}
          </span>
          <div className="flex flex-col gap-1">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-semibold tracking-tight text-fg">
                {worker.display_name}
              </h1>
              <WorkerStatusChip status={worker.status} />
              {renderBadge ? renderBadge(worker) : null}
              {dirty ? <Badge tone="warning">{fm(prm.unsaved)}</Badge> : null}
            </div>
            <p className="text-sm text-fg-muted">
              {fm(prm.meta, {
                number: worker.employee_number,
                type: fm(pm.type, { type: worker.type }),
                province: fm(pm.province, { code: worker.province_of_employment }),
                hired: formatDate(worker.hire_date, { locale }),
              })}
            </p>
          </div>
        </div>
        {canEdit ? (
          <div className="flex flex-wrap items-center gap-2">
            <div role="group" aria-label={fm(prm.statusMenu)} className="flex gap-2">
              {worker.allowed_actions.map((action) => (
                <Button
                  key={action}
                  size="sm"
                  variant="secondary"
                  onClick={() =>
                    action === "terminate" || action === "rehire"
                      ? setPendingAction(action)
                      : void act(action)
                  }
                  data-status-action={action}
                >
                  {fm(prm.action, { action })}
                </Button>
              ))}
            </div>
            <Button size="sm" variant="secondary" onClick={discard} disabled={!dirty}>
              {fm(prm.discard)}
            </Button>
            <Button
              size="sm"
              variant="primary"
              onClick={() => void save()}
              disabled={!dirty || saving}
              aria-keyshortcuts="Control+S"
            >
              {saving ? fm(prm.saving) : fm(prm.save)}
            </Button>
          </div>
        ) : (
          <p className="text-sm text-fg-muted">{fm(prm.readOnly)}</p>
        )}
      </header>
      <p role="status" aria-live="polite" className="text-sm text-fg">
        {notice}
      </p>
      <div role="tablist" aria-label={fm(prm.tabs)} className="flex flex-wrap gap-4 border-b">
        {TABS.map((key, index) => (
          <button
            key={key}
            ref={(node) => {
              tabRefs.current[key] = node;
            }}
            type="button"
            role="tab"
            id={`worker-tab-${key}`}
            aria-selected={tab === key}
            aria-controls={`worker-panel-${key}`}
            aria-keyshortcuts={index < 9 ? `Alt+${index + 1}` : undefined}
            tabIndex={tab === key ? 0 : -1}
            className={`min-h-11 px-1 text-sm ${
              tab === key ? "border-b-2 border-fg font-semibold text-fg" : "text-fg-muted"
            }`}
            onClick={() => setTab(key)}
            onKeyDown={(event) => {
              if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
              const step = event.key === "ArrowRight" ? 1 : TABS.length - 1;
              const next = TABS[(index + step) % TABS.length] ?? "overview";
              setTab(next);
              tabRefs.current[next]?.focus();
            }}
          >
            {fm(prm.tab, { tab: key })}
          </button>
        ))}
      </div>
      <div
        role="tabpanel"
        id={`worker-panel-${tab}`}
        aria-labelledby={`worker-tab-${tab}`}
        data-panel={tab}
      >
        {panel(tab)}
      </div>
      <Dialog
        open={pendingAction !== null}
        onOpenChange={(open) => !open && setPendingAction(null)}
        title={pendingAction ? fm(prm.action, { action: pendingAction }) : ""}
        closeLabel={fm(prm.close)}
        size="sm"
      >
        {pendingAction ? (
          <ActionForm
            action={pendingAction}
            onCancel={() => setPendingAction(null)}
            onConfirm={(day, reason) => void act(pendingAction, day, reason)}
          />
        ) : null}
      </Dialog>
      <UnsavedChangesDialog
        guard={guard}
        labels={{
          leaveTitle: fm(prm.leaveTitle),
          leaveBody: fm(prm.leaveBody),
          stay: fm(prm.stay),
          leave: fm(prm.leave),
          close: fm(prm.close),
        }}
      />
    </div>
  );
}

function ActionForm({
  action,
  onCancel,
  onConfirm,
}: {
  action: StatusAction;
  onCancel: () => void;
  onConfirm: (day: string, reason: string) => void;
}) {
  const fm = useFormatMessage();
  const [day, setDay] = useState(new Date().toISOString().slice(0, 10));
  const [reason, setReason] = useState("");
  return (
    <div className="flex flex-col gap-3">
      <TextInput
        name="action_day"
        type="date"
        label={fm(prm.actionDay, { action })}
        value={day}
        onChange={setDay}
        required
      />
      {action === "terminate" ? (
        <TextInput
          name="action_reason"
          label={fm(prm.actionReason)}
          value={reason}
          onChange={setReason}
        />
      ) : null}
      <div className="flex justify-end gap-2">
        <Button size="sm" variant="secondary" onClick={onCancel}>
          {fm(prm.cancel)}
        </Button>
        <Button size="sm" variant="primary" onClick={() => onConfirm(day, reason)} disabled={!day}>
          {fm(prm.confirm)}
        </Button>
      </div>
    </div>
  );
}
