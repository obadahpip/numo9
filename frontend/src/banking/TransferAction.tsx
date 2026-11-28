"use client";

/**
 * "Transfer money" on the banking pages (F-06-T08): the button and the transfer dialog in place,
 * with **Alt+T** opening it anywhere on the page (wireframe 48, marker 1). Elsewhere in the
 * organisation Alt+T (and `N T`) is the quick-create entry, which opens `/banking/transfer`; here
 * the page claims the key first (a `document` listener runs before the global `window` one, and
 * `preventDefault` tells it the key was handled).
 */
import { Button, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useState } from "react";

import { anotherDialogOpen, isTypingTarget } from "@/search/shortcuts";
import { useFormatMessage } from "@/i18n";

import type { BankTransfer } from "./api";
import { TransferDialog, type TransferInitial } from "./TransferDialog";
import { tm } from "./transferMessages";

/** Alt+T (any layout: `code` is the physical key, so ⌥T on a Mac counts too). */
export function isTransferShortcut(
  event: Pick<KeyboardEvent, "key" | "code" | "altKey" | "ctrlKey" | "metaKey">,
): boolean {
  return (
    event.altKey &&
    !event.ctrlKey &&
    !event.metaKey &&
    (event.code === "KeyT" || event.key === "t" || event.key === "T")
  );
}

export function useTransferShortcut(onOpen: () => void): void {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!isTransferShortcut(event) || event.defaultPrevented) return;
      if (isTypingTarget(event.target) || anotherDialogOpen()) return;
      event.preventDefault();
      onOpen();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onOpen]);
}

export interface TransferActionProps {
  org: string;
  /** Pre-fills the dialog (an account page: that account is the From side). */
  initial?: TransferInitial;
  onSaved?: (transfer: BankTransfer) => void;
}

export function TransferAction({ org, initial, onSaved }: Readonly<TransferActionProps>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [open, setOpen] = useState(false);
  const [saved, setSaved] = useState("");
  const [round, setRound] = useState(0);
  useTransferShortcut(() => setOpen(true));
  return (
    <>
      <Button
        variant="secondary"
        onClick={() => setOpen(true)}
        aria-keyshortcuts="Alt+T"
        data-transfer-action=""
      >
        {fm(tm.newTransfer)}
      </Button>
      <TransferDialog
        // a fresh dialog each time it opens (pre-fill and balances read again)
        key={round}
        org={org}
        open={open}
        initial={initial}
        onOpenChange={(next) => {
          setOpen(next);
          if (!next) setRound((n) => n + 1);
        }}
        onSaved={(transfer) => {
          setSaved(
            fm(tm.saved, {
              amount: formatMoney(transfer.amount, { locale, currency: transfer.currency }),
              from: transfer.from_account?.name ?? "",
              to: transfer.to_account?.name ?? "",
            }),
          );
          onSaved?.(transfer);
        }}
      />
      <p role="status" className="text-sm text-fg" data-transfer-saved="">
        {saved}
      </p>
    </>
  );
}
