"use client";

/**
 * Self-service profile (M-06-T05, wireframe m06-502 frames 1–2), `/o/:org/me/profile`:
 *
 * - **Immediate** — home address and telephone, emergency contact: Save → `PATCH …/me/profile`,
 *   applied at once and recorded in the employer's history; server field errors under the field
 *   (postal code that doesn't match the province…);
 * - **Direct deposit** — the account masked (`•••• 4521`) with its status; the change form
 *   (institution / transit / account, the void cheque or bank letter uploaded with the A-06
 *   presigned flow through `…/me/uploads`) → `POST …/me/profile/changes` kind bank;
 * - **Tax credits (TD1)** — the year's forms; a change (federal or the province of employment,
 *   total claim amount, additional tax) → kind td1;
 * - both say when they apply (the next unprocessed pay run's date) and whether HR approves first
 *   (the organisation's setting); **Your changes** lists them with icon + word statuses and the
 *   reason of a rejection. Legal name, SIN (masked) and pay are read-only: HR changes them.
 */
import { Button, ErrorState, formatDate, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState, type ReactNode } from "react";

import { apiRequest } from "@/auth/client";
import { precheck, sendToBucket } from "@/files/upload";
import { useFormatMessage } from "@/i18n";

import { meBase, meError, type MeErrors } from "./api";
import { snm } from "./messages";
import { spm } from "./profileMessages";
import { SelfServiceFrame } from "./SelfServiceFrame";

export interface ProfileChange {
  id: string;
  kind: "bank" | "td1";
  status: "pending" | "applied" | "rejected";
  values: Record<string, unknown>;
  effective_from: string;
  rejection_reason: string;
}

export interface Profile {
  legal_name: string;
  sin: string;
  phone: string;
  address: { line1: string; line2: string; city: string; province: string; postal_code: string };
  emergency_contact: { name: string; relationship: string; phone: string };
  province_of_employment: string;
  direct_deposit: { account: string; status: string; pending: string | null };
  td1: {
    tax_year: number;
    forms: {
      id: string;
      jurisdiction: string;
      tax_year: number;
      total_claim_amount: string;
      claim_code: string;
    }[];
  };
  approvals: { bank: boolean; td1: boolean };
  next_effective: string;
  changes: ProfileChange[];
}

const FIELD = "min-h-11 w-full rounded-md border border-border-strong bg-surface px-3 text-sm";

function Field({
  label,
  name,
  value,
  onChange,
  error,
  inputMode,
}: Readonly<{
  label: string;
  name: string;
  value: string;
  onChange: (value: string) => void;
  error?: string;
  inputMode?: "numeric" | "decimal" | "tel" | "text";
}>) {
  const id = useId();
  return (
    <label htmlFor={id} className="grid gap-1 text-sm font-medium">
      {label}
      <input
        id={id}
        name={name}
        className={FIELD}
        value={value}
        inputMode={inputMode}
        onChange={(event) => onChange(event.target.value)}
        aria-invalid={error ? true : undefined}
      />
      {error ? (
        <span className="text-xs font-normal text-fg-danger" data-error={name}>
          {error}
        </span>
      ) : null}
    </label>
  );
}

function Card({ title, children }: Readonly<{ title: string; children: ReactNode }>) {
  return (
    <section className="rounded-xl border border-border bg-surface p-4" aria-label={title}>
      <h2 className="text-sm font-semibold text-fg-muted">{title}</h2>
      <div className="mt-3 grid gap-3">{children}</div>
    </section>
  );
}

type Errors = Record<string, string>;

function fieldErrors(body: unknown, fields: string[]): Errors {
  const found: Errors = {};
  for (const field of fields) {
    const text = meError(body, field);
    if (text) found[field] = text;
  }
  if (!Object.keys(found).length) found.form = meError(body) || "!";
  return found;
}

export function MyProfile({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const date = (iso: string) => formatDate(iso, { locale, timeZone: "America/Toronto" });
  const [profile, setProfile] = useState<Profile | null>(null);
  const [failed, setFailed] = useState(false);
  const [contact, setContact] = useState<Record<string, string>>({});
  const [bank, setBank] = useState({ institution: "", transit: "", account: "" });
  const [document, setDocument] = useState<{ id: string; name: string } | null>(null);
  const [td1, setTd1] = useState({ jurisdiction: "FED", total: "", additional: "" });
  const [errors, setErrors] = useState<Errors>({});
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    const result = await apiRequest<Profile>(`${meBase(org)}/profile`);
    if (result.status !== 200) {
      setFailed(true);
      return;
    }
    const body = result.body;
    setProfile(body);
    setFailed(false);
    setContact({
      address_line1: body.address.line1,
      address_line2: body.address.line2,
      city: body.address.city,
      province: body.address.province,
      postal_code: body.address.postal_code,
      phone: body.phone,
      emergency_contact_name: body.emergency_contact.name,
      emergency_contact_relationship: body.emergency_contact.relationship,
      emergency_contact_phone: body.emergency_contact.phone,
    });
  }, [org]);

  useEffect(() => {
    void load();
  }, [load]);

  if (failed)
    return <ErrorState title={fm(spm.failed)} retryLabel={fm(snm.retry)} onRetry={load} />;
  if (profile === null) return null;

  const setOne = (name: string) => (value: string) => setContact((c) => ({ ...c, [name]: value }));
  const saveContact = async () => {
    setErrors({});
    const result = await apiRequest<Profile | MeErrors>(`${meBase(org)}/profile`, {
      method: "PATCH",
      body: contact,
    });
    if (result.status === 200) {
      setProfile(result.body as Profile);
      setNotice(fm(spm.saved));
    } else setErrors(fieldErrors(result.body, Object.keys(contact)));
  };

  const upload = async (file: File) => {
    setErrors({});
    if (precheck(file)) {
      setErrors({ document: fm(spm.uploadFailed) });
      return;
    }
    const started = await apiRequest<{
      document: { id: string; name: string };
      upload: { url: string; fields: Record<string, string> };
    }>(`${meBase(org)}/uploads`, { method: "POST", body: { name: file.name, size: file.size } });
    const sent =
      started.status === 201 ? await sendToBucket(started.body.upload, file, () => undefined) : 0;
    const done =
      sent >= 200 && sent < 300
        ? await apiRequest<{ id: string; name: string }>(
            `${meBase(org)}/uploads/${started.body.document.id}/finalize`,
            { method: "POST" },
          )
        : null;
    if (done?.status === 200) {
      setDocument({ id: done.body.id, name: done.body.name });
      setNotice(fm(spm.uploaded, { name: done.body.name }));
    } else setErrors({ document: fm(spm.uploadFailed) });
  };

  const sendChange = async (body: Record<string, unknown>, fields: string[]) => {
    setErrors({});
    const result = await apiRequest<ProfileChange | MeErrors>(`${meBase(org)}/profile/changes`, {
      method: "POST",
      body,
    });
    if (result.status === 201) {
      const change = result.body as ProfileChange;
      setNotice(fm(spm.sent, { status: change.status, date: date(change.effective_from) }));
      setBank({ institution: "", transit: "", account: "" });
      setDocument(null);
      setTd1((t) => ({ ...t, total: "", additional: "" }));
      await load();
    } else setErrors(fieldErrors(result.body, fields));
  };

  const when = (approval: boolean) =>
    fm(spm.when, { approval: approval ? "yes" : "no", date: date(profile.next_effective) });
  const deposit = profile.direct_deposit;
  return (
    <div data-me-profile="" className="grid gap-4">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(spm.title)}</h1>
      <p role="status" aria-live="polite" className="min-h-5 text-sm">
        {notice}
      </p>
      {errors.form ? (
        <p role="alert" className="text-sm text-fg-danger">
          {errors.form}
        </p>
      ) : null}
      <Card title={fm(spm.legalName)}>
        <p className="font-semibold">{profile.legal_name}</p>
        <p className="text-sm">{fm(spm.sin, { sin: profile.sin })}</p>
        <p className="text-xs text-fg-muted">{fm(spm.legal)}</p>
      </Card>
      <Card title={fm(spm.address)}>
        <Field
          label={fm(spm.line1)}
          name="address_line1"
          value={contact.address_line1 ?? ""}
          onChange={setOne("address_line1")}
          error={errors.address_line1}
        />
        <Field
          label={fm(spm.line2)}
          name="address_line2"
          value={contact.address_line2 ?? ""}
          onChange={setOne("address_line2")}
          error={errors.address_line2}
        />
        <Field
          label={fm(spm.city)}
          name="city"
          value={contact.city ?? ""}
          onChange={setOne("city")}
          error={errors.city}
        />
        <Field
          label={fm(spm.province)}
          name="province"
          value={contact.province ?? ""}
          onChange={setOne("province")}
          error={errors.province}
        />
        <Field
          label={fm(spm.postalCode)}
          name="postal_code"
          value={contact.postal_code ?? ""}
          onChange={setOne("postal_code")}
          error={errors.postal_code}
        />
        <Field
          label={fm(spm.phone)}
          name="phone"
          inputMode="tel"
          value={contact.phone ?? ""}
          onChange={setOne("phone")}
          error={errors.phone}
        />
      </Card>
      <Card title={fm(spm.emergency)}>
        <Field
          label={fm(spm.emergencyName)}
          name="emergency_contact_name"
          value={contact.emergency_contact_name ?? ""}
          onChange={setOne("emergency_contact_name")}
          error={errors.emergency_contact_name}
        />
        <Field
          label={fm(spm.relationship)}
          name="emergency_contact_relationship"
          value={contact.emergency_contact_relationship ?? ""}
          onChange={setOne("emergency_contact_relationship")}
          error={errors.emergency_contact_relationship}
        />
        <Field
          label={fm(spm.emergencyPhone)}
          name="emergency_contact_phone"
          inputMode="tel"
          value={contact.emergency_contact_phone ?? ""}
          onChange={setOne("emergency_contact_phone")}
          error={errors.emergency_contact_phone}
        />
        <Button
          variant="primary"
          className="min-h-12"
          onClick={() => void saveContact()}
          data-save-contact=""
        >
          {fm(spm.save)}
        </Button>
      </Card>
      <Card title={fm(spm.deposit)}>
        <p className="text-sm">
          {deposit.account
            ? fm(spm.depositLine, {
                account: deposit.account,
                status: fm(spm.depositStatus, { status: deposit.status }),
              })
            : fm(spm.depositNone)}
        </p>
        <Field
          label={fm(spm.institution)}
          name="institution"
          inputMode="numeric"
          value={bank.institution}
          onChange={(v) => setBank((b) => ({ ...b, institution: v }))}
          error={errors.bank_institution ?? errors.institution}
        />
        <Field
          label={fm(spm.transit)}
          name="transit"
          inputMode="numeric"
          value={bank.transit}
          onChange={(v) => setBank((b) => ({ ...b, transit: v }))}
          error={errors.bank_transit ?? errors.transit}
        />
        <Field
          label={fm(spm.account)}
          name="account"
          inputMode="numeric"
          value={bank.account}
          onChange={(v) => setBank((b) => ({ ...b, account: v }))}
          error={errors.bank_account ?? errors.account}
        />
        <label className="grid gap-1 text-sm font-medium">
          {fm(spm.cheque)}
          <input
            type="file"
            accept="image/*,application/pdf"
            capture="environment"
            className="text-sm"
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) void upload(file);
            }}
          />
          {errors.document ? (
            <span className="text-xs font-normal text-fg-danger" data-error="document">
              {errors.document}
            </span>
          ) : null}
        </label>
        <p className="rounded-md bg-surface-muted p-3 text-xs">{when(profile.approvals.bank)}</p>
        <Button
          variant="primary"
          className="min-h-12"
          data-send-bank=""
          onClick={() =>
            void sendChange({ kind: "bank", ...bank, document: document?.id ?? null }, [
              "bank_institution",
              "bank_transit",
              "bank_account",
              "institution",
              "transit",
              "account",
              "document",
            ])
          }
        >
          {fm(spm.sendBank, { approval: profile.approvals.bank ? "yes" : "no" })}
        </Button>
      </Card>
      <Card title={fm(spm.td1)}>
        {profile.td1.forms.length ? (
          <ul className="text-sm">
            {profile.td1.forms.map((form) => (
              <li key={form.id}>
                {fm(spm.td1Form, {
                  jurisdiction: form.jurisdiction,
                  year: String(form.tax_year),
                  amount: form.total_claim_amount,
                  code: form.claim_code || "—",
                })}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm">{fm(spm.td1None, { year: String(profile.td1.tax_year) })}</p>
        )}
        <label className="grid gap-1 text-sm font-medium">
          {fm(spm.jurisdiction)}
          <select
            className={FIELD}
            value={td1.jurisdiction}
            onChange={(event) => setTd1((t) => ({ ...t, jurisdiction: event.target.value }))}
          >
            <option value="FED">{fm(spm.federal)}</option>
            <option value={profile.province_of_employment}>
              {fm(spm.provincial, { province: profile.province_of_employment })}
            </option>
          </select>
        </label>
        <Field
          label={fm(spm.total)}
          name="total_claim_amount"
          inputMode="decimal"
          value={td1.total}
          onChange={(v) => setTd1((t) => ({ ...t, total: v }))}
          error={errors.total_claim_amount}
        />
        <Field
          label={fm(spm.additionalTax)}
          name="additional_tax"
          inputMode="decimal"
          value={td1.additional}
          onChange={(v) => setTd1((t) => ({ ...t, additional: v }))}
          error={errors.additional_tax}
        />
        <p className="rounded-md bg-surface-muted p-3 text-xs">{when(profile.approvals.td1)}</p>
        <Button
          variant="primary"
          className="min-h-12"
          data-send-td1=""
          onClick={() =>
            void sendChange(
              {
                kind: "td1",
                jurisdiction: td1.jurisdiction,
                tax_year: profile.td1.tax_year,
                total_claim_amount: td1.total,
                ...(td1.additional ? { additional_tax: td1.additional } : {}),
              },
              ["jurisdiction", "tax_year", "total_claim_amount", "additional_tax"],
            )
          }
        >
          {fm(spm.sendTd1, { approval: profile.approvals.td1 ? "yes" : "no" })}
        </Button>
      </Card>
      {profile.changes.length ? (
        <section aria-label={fm(spm.changes)}>
          <h2 className="text-base font-bold">{fm(spm.changes)}</h2>
          <ul className="mt-2 grid gap-2">
            {profile.changes.map((change) => (
              <li
                key={change.id}
                className="rounded-xl border border-border p-3 text-sm"
                data-change={change.status}
              >
                {fm(spm.change, {
                  kind: change.kind,
                  status: change.status,
                  date: date(change.effective_from),
                })}
                {change.rejection_reason ? (
                  <p className="text-xs text-fg-danger">
                    {fm(spm.reason, { reason: change.rejection_reason })}
                  </p>
                ) : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}

export function ProfileScreen({ org }: Readonly<{ org: string }>) {
  return (
    <SelfServiceFrame org={org} tab="profile">
      {() => <MyProfile org={org} />}
    </SelfServiceFrame>
  );
}
