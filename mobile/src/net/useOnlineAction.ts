// Y-01-T25: the online-only guard for ledger-affecting actions (approve, post, send, pay, submit
// revision — ADR-0024). Offline the button is disabled with "Needs connection" and nothing is
// queued:
//
//   const action = useOnlineAction();
//   <Button label={t("approve")} disabledReason={action.disabledReason ?? limitReason}
//           onPress={action.guard(approve)} />
import { useCallback, useMemo } from "react";

import { useT } from "@/i18n";

import { isOnline, useOnline } from "./connectivity";

export interface OnlineAction {
  online: boolean;
  /** "Needs connection" while offline (Button's / ConfirmSheet's disabled reason), else undefined. */
  disabledReason: string | undefined;
  /** Wraps a handler so it never runs offline (a press that races the connection drop). */
  guard: <Args extends unknown[]>(handler: (...args: Args) => void) => (...args: Args) => void;
}

export function useOnlineAction(): OnlineAction {
  const online = useOnline();
  const t = useT("mobileData.online");
  const guard = useCallback(
    <Args extends unknown[]>(handler: (...args: Args) => void) =>
      (...args: Args) => {
        if (isOnline()) handler(...args);
      },
    [],
  );
  const disabledReason = online ? undefined : t("needsConnection");
  return useMemo(() => ({ online, disabledReason, guard }), [online, disabledReason, guard]);
}
