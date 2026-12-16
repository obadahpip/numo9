// Y-02-T42 / T44: "Show amounts on the lock screen" — push notifications carry no amounts by
// default ("•••", backend numo9.notifications.push); GET / PATCH /api/v1/mobile/preferences
// {show_amounts}. In Settings and in the notification preferences.
import { useT } from "@/i18n";
import { Switch, useSnackbar } from "@/ui";

import { useMobilePreferences, useSetShowAmounts } from "./api";

/** Amounts in push notifications on the lock screen (off by default: "•••"). */
export function LockScreenAmounts() {
  const t = useT("mobileSettings.settings");
  const prefs = useMobilePreferences();
  const set = useSetShowAmounts();
  const snackbar = useSnackbar();
  return (
    <Switch
      testID="settings-show-amounts"
      label={t("showAmounts")}
      description={
        prefs.isError && !prefs.data ? t("showAmountsUnavailable") : t("showAmountsHint")
      }
      value={prefs.data?.show_amounts ?? false}
      disabledReason={
        prefs.isPending ? t("loading") : prefs.isError && !prefs.data ? t("offline") : undefined
      }
      onValueChange={(show) =>
        set.mutate(show, { onError: () => snackbar.show({ message: t("notSaved") }) })
      }
    />
  );
}
