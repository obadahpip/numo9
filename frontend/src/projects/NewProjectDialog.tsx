"use client";

/** Create a project (J-01-T09): code, name, customer (or internal), dates, budget and target. */
import { Button, Dialog, Input } from "@numo9/ui";
import { useEffect, useId, useState } from "react";

import { contactsApi, type ContactSummary } from "@/contacts/api";
import { useFormatMessage } from "@/i18n";

import { projectsApi, refusalMessage, type Project, type ProjectInput } from "./api";
import { pm } from "./messages";

export function NewProjectDialog({
  org,
  open,
  onOpenChange,
  onCreated,
}: {
  org: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreated: (project: Project) => void;
}) {
  const fm = useFormatMessage();
  const id = useId();
  const [values, setValues] = useState<ProjectInput>({ code: "", name: "", customer: null });
  const [customers, setCustomers] = useState<ContactSummary[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    void contactsApi
      .list(org, { status: "active", role: "customer" })
      .then((r) => setCustomers(r.status === 200 ? r.body.results : []));
  }, [org, open]);

  const set = (field: keyof ProjectInput, value: string | null) =>
    setValues((current) => ({ ...current, [field]: value === "" ? null : value }));

  const submit = async () => {
    setBusy(true);
    setError("");
    const body = Object.fromEntries(
      Object.entries(values).filter(([, value]) => value !== null && value !== ""),
    ) as ProjectInput;
    const result = await projectsApi.create(org, body);
    setBusy(false);
    if (result.status === 201) {
      onCreated(result.body);
    } else {
      setError(refusalMessage(result.body) ?? fm(pm.saveFailed));
    }
  };

  const field = "flex flex-col gap-1 text-sm font-medium";
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={fm(pm.newProject)}
      closeLabel={fm(pm.close)}
      footer={
        <>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            {fm(pm.cancel)}
          </Button>
          <Button onClick={() => void submit()} disabled={busy}>
            {fm(pm.create)}
          </Button>
        </>
      }
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <label className={field}>
          {fm(pm.code)}
          <Input
            value={values.code ?? ""}
            onChange={(e) => set("code", e.target.value)}
            required
            maxLength={20}
          />
        </label>
        <label className={field}>
          {fm(pm.name)}
          <Input value={values.name ?? ""} onChange={(e) => set("name", e.target.value)} required />
        </label>
        <label className={`${field} sm:col-span-2`}>
          {fm(pm.customer)}
          <select
            className="min-h-10 rounded-sm border border-border bg-surface px-2"
            value={values.customer ?? ""}
            onChange={(e) => set("customer", e.target.value)}
          >
            <option value="">{fm(pm.internal)}</option>
            {customers.map((c) => (
              <option key={c.id} value={c.id}>
                {c.display_name}
              </option>
            ))}
          </select>
        </label>
        <label className={field}>
          {fm(pm.startDate)}
          <Input type="date" onChange={(e) => set("start_date", e.target.value)} />
        </label>
        <label className={field}>
          {fm(pm.endDate)}
          <Input type="date" onChange={(e) => set("end_date", e.target.value)} />
        </label>
        <label className={field}>
          {fm(pm.budgetRevenue)}
          <Input inputMode="decimal" onChange={(e) => set("budget_revenue", e.target.value)} />
        </label>
        <label className={field}>
          {fm(pm.budgetCost)}
          <Input inputMode="decimal" onChange={(e) => set("budget_cost", e.target.value)} />
        </label>
        <label className={field}>
          {fm(pm.targetMargin)}
          <Input inputMode="decimal" onChange={(e) => set("target_margin_pct", e.target.value)} />
        </label>
      </div>
      {error ? (
        <p role="alert" id={`${id}-error`} className="mt-3 text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
    </Dialog>
  );
}
