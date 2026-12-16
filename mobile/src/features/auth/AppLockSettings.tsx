// Y-01-T19: the app-lock part of Settings (UX §3.3 "Settings: biometric timeout"): biometric
// unlock on / off and "Ask to unlock after 1 / 5 / 15 minutes" (default 5) in the background.
import { useState } from "react";
import { View } from "react-native";

import { LOCK_TIMEOUT_OPTIONS, useSession, type LockTimeoutMinutes } from "@/auth";
import { useT } from "@/i18n";
import { SegmentedFilter, Switch, Text, useTheme } from "@/ui";

import { FormMessage } from "./components";

export function AppLockSettings() {
  const t = useT("mobileAuth");
  const theme = useTheme();
  const s = useSession();
  const [error, setError] = useState<string | null>(null);
  const method = s.biometricMethod;

  const toggle = async (on: boolean) => {
    setError(null);
    if (!on) {
      await s.disableBiometrics();
      return;
    }
    const result = await s.enableBiometrics(
      t("biometric.confirmPrompt", { method }),
      t("biometric.cancel"),
    );
    if (result === "unavailable") setError(t("biometric.unavailable"));
    else if (result !== "enabled" && result !== "cancelled") {
      setError(t("biometric.enableFailed", { method }));
    }
  };

  const options = LOCK_TIMEOUT_OPTIONS.map((minutes) => ({
    value: String(minutes) as `${LockTimeoutMinutes}`,
    label: t("lock.minutes", { count: minutes }),
  }));

  return (
    <View style={{ gap: theme.space["3"] }} testID="app-lock-settings">
      <Switch
        label={t("lock.switch", { method })}
        description={s.biometricEnabled ? undefined : t("lock.switchOffHint")}
        value={s.biometricEnabled}
        onValueChange={(on) => void toggle(on)}
        disabledReason={
          !s.biometricAvailable && !s.biometricEnabled ? t("biometric.unavailable") : undefined
        }
        testID="app-lock-switch"
      />
      <FormMessage message={error} testID="app-lock-error" />
      {s.biometricEnabled ? (
        <View style={{ gap: theme.space["1"] }}>
          <Text variant="label">{t("lock.after")}</Text>
          <SegmentedFilter
            accessibilityLabel={t("lock.after")}
            options={options}
            value={String(s.lockTimeout) as `${LockTimeoutMinutes}`}
            onChange={(value) => void s.setLockTimeout(Number(value) as LockTimeoutMinutes)}
            testID="app-lock-timeout"
          />
          <Text variant="caption" tone="muted">
            {t("lock.afterHint", { method })}
          </Text>
        </View>
      ) : null}
    </View>
  );
}
