// Y-02-T45: one guard for every write button of the owner screens — online (ADR-0024), the
// organisation not read-only (U-03 / U-04), and the product in the package (Y-01-T37):
//
//   const write = useWriteGuard("accounting.bills.write");
//   <Button label={t("approve")} disabledReason={write.disabledReason ?? limitReason}
//           onPress={write.guard(approve)} />
//
// `disabledReason` says why the button can't be used ("Needs connection" / "This organisation is
// read-only — you can still view everything" / "Not included in your package"); `guard()` wraps the
// handler so a press never runs while any of them holds — also a press that races a 402 or the
// connection dropping. Without a feature key only "online" and "read-only" apply.
import { useCallback, useMemo } from "react";

import { useT } from "@/i18n";
import { isOnline, useOnlineAction } from "@/net";

import { CORE } from "./decide";
import { useOrgState } from "./orgState";
import { useEntitlement } from "./useEntitlement";

export type WriteBlock = "offline" | "read_only" | "package";

export interface WriteGuard {
  /** Nothing blocks the write now. */
  allowed: boolean;
  /** What blocks it (first of: offline, read-only, not in the package), else null. */
  blockedBy: WriteBlock | null;
  /** The Button / ConfirmSheet disabled reason, else undefined. */
  disabledReason: string | undefined;
  /** Wraps a handler so it never runs while a block holds (checked again at press time). */
  guard: <Args extends unknown[]>(handler: (...args: Args) => void) => (...args: Args) => void;
}

export function useWriteGuard(feature: string = CORE): WriteGuard {
  const t = useT("mobileSettings.guard");
  const online = useOnlineAction();
  const state = useOrgState();
  const entitlement = useEntitlement(feature);
  const readOnly = state.kind === "read_only" || entitlement.reason === "read_only";
  const gated = !readOnly && entitlement.state === "gated";

  let blockedBy: WriteBlock | null = null;
  if (!online.online) blockedBy = "offline";
  else if (readOnly) blockedBy = "read_only";
  else if (gated) blockedBy = "package";

  const disabledReason =
    blockedBy === "offline"
      ? online.disabledReason
      : blockedBy === "read_only"
        ? t("readOnly")
        : blockedBy === "package"
          ? t("notInPackage", { product: entitlement.productName ?? entitlement.product })
          : undefined;

  // The press re-checks the connection (it may drop between renders); a new block re-renders.
  const guard = useCallback(
    <Args extends unknown[]>(handler: (...args: Args) => void) =>
      (...args: Args) => {
        if (blockedBy === null && isOnline()) handler(...args);
      },
    [blockedBy],
  );
  return useMemo(
    () => ({ allowed: blockedBy === null, blockedBy, disabledReason, guard }),
    [blockedBy, disabledReason, guard],
  );
}
