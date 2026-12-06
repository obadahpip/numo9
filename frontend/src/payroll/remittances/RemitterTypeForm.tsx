"use client";

/**
 * Set or change the remitter type (N-07-T13): type, start date (usually January 1; the current
 * type ends the day before) and the RP account. The server checks the start is the first day of a
 * remitting period of the type and says so in words.
 */
import { Button } from "@numo9/ui";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { rmm } from "./messages";
import {
  refusalMessage,
  remittanceApi,
  type ProfilesBody,
  type RemitterType,
} from "./remittanceApi";

interface Props {
  org: string;
  onSaved: () => void;
  onCancel?: () => void;
}

const FIELD = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";

export function RemitterTypeForm({ org, onSaved, onCancel }: Readonly<Props>) {
  const fm = useFormatMessage();
  const id = useId();
  const [options, setOptions] = useState<ProfilesBody | null>(null);
  const [type, setType] = useState<RemitterType>("regular");
  const [starts, setStarts] = useState("");
  const [account, setAccount] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    void remittanceApi.profiles(org).then((answer) => {
      if (answer.status !== 200) return;
      setOptions(answer.body);
      setAccount(answer.body.current?.registration.id ?? answer.body.rp_accounts[0]?.id ?? "");
    });
  }, [org]);

  if (!options) return null;
  if (options.rp_accounts.length === 0) {
    return <p className="text-sm text-fg-muted">{fm(rmm.noRpAccount)}</p>;
  }

  const save = async () => {
    if (busy || !starts) return;
    setBusy(true);
    setError("");
    const answer = await remittanceApi.changeProfile(org, {
      remitter_type: type,
      effective_from: starts,
      registration: account || null,
    });
    setBusy(false);
    if (answer.status === 201) onSaved();
    else setError(refusalMessage(answer.body) || fm(rmm.unavailable));
  };

  return (
    <form
      aria-label={fm(rmm.setType)}
      className="flex flex-wrap items-end gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      <label className="flex flex-col gap-1 text-sm font-medium text-fg">
        {fm(rmm.typeLabel)}
        <select
          value={type}
          onChange={(event) => setType(event.target.value as RemitterType)}
          className={FIELD}
        >
          {options.remitter_types.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </label>
      <label className="flex flex-col gap-1 text-sm font-medium text-fg">
        {fm(rmm.startsLabel)}
        <input
          type="date"
          required
          value={starts}
          aria-describedby={`${id}-hint`}
          onChange={(event) => setStarts(event.target.value)}
          className={FIELD}
        />
      </label>
      <label className="flex flex-col gap-1 text-sm font-medium text-fg">
        {fm(rmm.accountLabel)}
        <select
          value={account}
          onChange={(event) => setAccount(event.target.value)}
          className={FIELD}
        >
          {options.rp_accounts.map((option) => (
            <option key={option.id} value={option.id}>
              {option.number}
            </option>
          ))}
        </select>
      </label>
      <Button type="submit" variant="primary" disabled={busy || !starts}>
        {fm(rmm.setType)}
      </Button>
      {onCancel && (
        <Button type="button" onClick={onCancel} disabled={busy}>
          {fm(rmm.cancel)}
        </Button>
      )}
      <p id={`${id}-hint`} className="w-full text-xs text-fg-muted">
        {fm(rmm.startsHint)}
      </p>
      {error && (
        <p role="alert" className="w-full text-sm font-medium text-fg-danger">
          {error}
        </p>
      )}
    </form>
  );
}
