"use client";

/**
 * `/o/:org/banking/transfer` (F-06-T07): the transfer dialog opened on its own — from the
 * quick-create `N T`, a remedy of the negative-balance panel (F-07-T06: `?from=&to=&amount=&date=`)
 * or a preset link (`?preset=fund_petty_cash`). Saved, it opens the from-account's page (the
 * transfer shows on both accounts); closed, it goes back to Banking.
 */
import { TransferDialog, type TransferInitial } from "./TransferDialog";

export interface TransferScreenProps {
  org: string;
  initial?: TransferInitial;
  navigate?: (href: string) => void;
}

export function TransferScreen({ org, initial, navigate }: Readonly<TransferScreenProps>) {
  const go = (href: string) => (navigate ? navigate(href) : window.location.assign(href));
  return (
    <TransferDialog
      org={org}
      open
      initial={initial}
      navigate={navigate}
      onOpenChange={(open) => {
        if (!open) go(`/o/${org}/banking`);
      }}
      onSaved={(transfer) =>
        go(`/o/${org}/banking${transfer.from_account ? `/${transfer.from_account.id}` : ""}`)
      }
    />
  );
}
