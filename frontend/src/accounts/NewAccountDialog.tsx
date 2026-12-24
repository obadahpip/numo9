"use client";

/**
 * "New account" on the chart of accounts: code, name and type — `POST /api/v1/o/<org>/accounts`.
 * The types offered are the ones the organisation's chart already uses, with their names from
 * the API, so the list always matches the books' own vocabulary.
 */
import { Button, Dialog, INPUT_BASE, Input } from "@numo9/ui";
import { useId, useMemo, useState } from "react";

import { apiRequest } from "@/auth/client";
import { defineMessages, useFormatMessage } from "@/i18n";

import { refusal, type Account } from "./api";

export const nam = defineMessages({
  open: { id: "accounts.new.open", defaultMessage: "New account", description: "Button" },
  title: { id: "accounts.new.title", defaultMessage: "New account", description: "Dialog title" },
  code: { id: "accounts.new.code", defaultMessage: "Code", description: "Field" },
  name: { id: "accounts.new.name", defaultMessage: "Name", description: "Field" },
  type: { id: "accounts.new.type", defaultMessage: "Type", description: "Field" },
  choose: { id: "accounts.new.choose", defaultMessage: "Choose…", description: "Option" },
  option: {
    id: "accounts.new.option",
    defaultMessage: "{type} — {subtype}",
    description: "Type option, e.g. 'Asset — Current asset'",
  },
  save: { id: "accounts.new.save", defaultMessage: "Add account", description: "Button" },
  cancel: { id: "accounts.new.cancel", defaultMessage: "Cancel", description: "Button" },
  added: {
    id: "accounts.new.added",
    defaultMessage: "{code} {name} was added.",
    description: "Notice after an account was added",
  },
  failed: {
    id: "accounts.new.failed",
    defaultMessage: "The account wasn't added. Check the code and try again.",
    description: "Error",
  },
});

export function NewAccountDialog({
  org,
  accounts,
  open,
  onOpenChange,
  onAdded,
}: Readonly<{
  org: string;
  accounts: readonly Account[];
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onAdded: (account: Account) => void;
}>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [subtype, setSubtype] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const types = useMemo(() => {
    const seen = new Map<string, { type: string; subtype: string; label: string }>();
    for (const account of accounts) {
      if (!seen.has(account.subtype)) {
        seen.set(account.subtype, {
          type: account.type,
          subtype: account.subtype,
          label: fm(nam.option, { type: account.type_label, subtype: account.subtype_label }),
        });
      }
    }
    return [...seen.values()].sort((a, b) => a.label.localeCompare(b.label));
  }, [accounts, fm]);

  const save = async () => {
    const chosen = types.find((entry) => entry.subtype === subtype);
    if (!chosen) return;
    setBusy(true);
    setError("");
    const result = await apiRequest<Account>(`/api/v1/o/${encodeURIComponent(org)}/accounts`, {
      method: "POST",
      body: { code: code.trim(), name: name.trim(), type: chosen.type, subtype: chosen.subtype },
    });
    setBusy(false);
    if (result.status === 201) {
      setCode("");
      setName("");
      setSubtype("");
      onOpenChange(false);
      onAdded(result.body);
    } else setError(refusal(result) ?? fm(nam.failed));
  };

  const field = "flex flex-col gap-1 text-sm font-medium text-fg";
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={fm(nam.title)}
      closeLabel={fm(nam.cancel)}
      size="sm"
      footer={
        <>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            {fm(nam.cancel)}
          </Button>
          <Button
            variant="primary"
            loading={busy}
            disabled={busy || !code.trim() || !name.trim() || !subtype}
            onClick={() => void save()}
          >
            {fm(nam.save)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <label htmlFor={`${ids}-code`} className={field}>
          {fm(nam.code)}
          <Input
            id={`${ids}-code`}
            value={code}
            maxLength={10}
            onChange={(event) => setCode(event.target.value)}
          />
        </label>
        <label htmlFor={`${ids}-name`} className={field}>
          {fm(nam.name)}
          <Input
            id={`${ids}-name`}
            value={name}
            maxLength={200}
            onChange={(event) => setName(event.target.value)}
          />
        </label>
        <label htmlFor={`${ids}-type`} className={field}>
          {fm(nam.type)}
          <select
            id={`${ids}-type`}
            className={INPUT_BASE}
            value={subtype}
            onChange={(event) => setSubtype(event.target.value)}
          >
            <option value="">{fm(nam.choose)}</option>
            {types.map((entry) => (
              <option key={entry.subtype} value={entry.subtype}>
                {entry.label}
              </option>
            ))}
          </select>
        </label>
        {error ? (
          <p role="alert" className="text-sm font-medium text-fg-danger">
            {error}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}
