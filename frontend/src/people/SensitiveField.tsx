"use client";

/**
 * A worker's SIN or bank account as a MaskedField (M-01-T13) wired to the audited reveal
 * endpoints: Reveal → `POST …/reveal-sin` (or `reveal-bank`). A 401
 * `security.reauthentication_required` opens "Confirm it's you": the password goes to allauth's
 * re-authentication (valid 5 minutes), then the reveal is asked again. 403 says the person lacks
 * the permission (`payroll.sin.view` / `payroll.bank.view`). The value is never stored beyond the
 * field's own 60-second display.
 */
import { Button, Dialog, MaskedField, type MaskedFieldLabels } from "@numo9/ui";
import { useId, useMemo, useRef, useState } from "react";

import { useFormatMessage } from "@/i18n";
import { reauthenticate } from "@/security-settings/api";

import { workersApi, type Masked } from "./api";
import { mfm } from "./messages";

export type Sensitive = "sin" | "bank";

export interface SensitiveFieldProps {
  org: string;
  workerId: string;
  kind: Sensitive;
  value: Masked;
  /** May the person reveal it (`payroll.sin.view` / `payroll.bank.view`)? */
  canReveal?: boolean;
  onAdd?: () => void;
}

function formatSin(digits: string): string {
  return digits.length === 9
    ? `${digits.slice(0, 3)} ${digits.slice(3, 6)} ${digits.slice(6)}`
    : digits;
}

export function SensitiveField({
  org,
  workerId,
  kind,
  value,
  canReveal = true,
  onAdd,
}: Readonly<SensitiveFieldProps>) {
  const fm = useFormatMessage();
  const passwordId = useId();
  const [error, setError] = useState("");
  const [asking, setAsking] = useState(false);
  const [password, setPassword] = useState("");
  const [passwordError, setPasswordError] = useState("");
  const pending = useRef<((confirmed: boolean) => void) | null>(null);
  const field = fm(kind === "sin" ? mfm.sin : mfm.bank);

  const labels = useMemo<MaskedFieldLabels>(
    () => ({
      label: field,
      reveal: fm(mfm.reveal),
      revealing: fm(mfm.revealing),
      hide: (time) => fm(mfm.hide, { time }),
      maskedDescription: (digits) => fm(mfm.maskedDescription, { field, digits }),
      revealedAnnouncement: (seconds) => fm(mfm.revealedAnnouncement, { field, seconds }),
      remasked: fm(mfm.remasked, { field }),
      empty: fm(kind === "sin" ? mfm.emptySin : mfm.emptyBank),
    }),
    [fm, field, kind],
  );

  const fetchValue = async (): Promise<{ status: number; text: string | null }> => {
    if (kind === "sin") {
      const result = await workersApi.revealSin(org, workerId);
      return {
        status: result.status,
        text: result.status === 200 ? formatSin(result.body.value) : null,
      };
    }
    const result = await workersApi.revealBank(org, workerId);
    const bank = result.body;
    return {
      status: result.status,
      text: result.status === 200 ? `${bank.institution}-${bank.transit}-${bank.account}` : null,
    };
  };

  const confirmPassword = () =>
    new Promise<boolean>((resolve) => {
      pending.current = resolve;
      setPassword("");
      setPasswordError("");
      setAsking(true);
    });

  const onReveal = async (): Promise<string | null> => {
    setError("");
    let answer = await fetchValue();
    if (answer.status === 401) {
      const confirmed = await confirmPassword();
      if (!confirmed) return null;
      answer = await fetchValue();
    }
    if (answer.status === 200) return answer.text;
    setError(fm(answer.status === 403 ? mfm.noPermission : mfm.failed));
    return null;
  };

  const submitPassword = async () => {
    const result = await reauthenticate(password);
    if (result.status === 200) {
      setAsking(false);
      setPassword("");
      pending.current?.(true);
      pending.current = null;
    } else setPasswordError(fm(mfm.wrongPassword));
  };

  const cancel = () => {
    setAsking(false);
    setPassword("");
    pending.current?.(false);
    pending.current = null;
  };

  return (
    <>
      <MaskedField
        masked={value.masked}
        labels={labels}
        canReveal={canReveal}
        onReveal={onReveal}
        onAdd={onAdd}
        error={error || undefined}
      />
      <Dialog
        open={asking}
        onOpenChange={(open) => !open && cancel()}
        title={fm(mfm.confirmTitle)}
        description={fm(mfm.confirmBody)}
        closeLabel={fm(mfm.close)}
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={cancel}>
              {fm(mfm.cancel)}
            </Button>
            <Button variant="primary" onClick={() => void submitPassword()} disabled={!password}>
              {fm(mfm.confirm)}
            </Button>
          </>
        }
      >
        <form
          className="grid gap-1"
          onSubmit={(event) => {
            event.preventDefault();
            void submitPassword();
          }}
        >
          <label htmlFor={passwordId} className="text-sm font-medium text-fg">
            {fm(mfm.password)}
          </label>
          <input
            id={passwordId}
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            aria-invalid={passwordError ? true : undefined}
            className="min-h-11 rounded-md border border-border-strong bg-surface px-3 text-sm"
          />
          {passwordError ? (
            <p role="alert" className="text-sm font-medium text-fg-danger">
              {passwordError}
            </p>
          ) : null}
        </form>
      </Dialog>
    </>
  );
}
