// Y-01-T19: "Use Face ID next time?" — offered once, after a full sign-in on this phone
// (session.offerBiometrics). Yes → the OS confirms the face / finger, the unlock marker is
// written behind the current biometric set; Not now → not offered again (Settings can turn it on).
import { useState } from "react";

import { useSession } from "@/auth";
import { useT } from "@/i18n";
import { Button } from "@/ui";

import { AuthScreen, FormMessage } from "./components";

export interface EnableBiometricsScreenProps {
  /** Continue into the app (enabled, declined or failed). */
  onDone: () => void;
}

export function EnableBiometricsScreen({ onDone }: EnableBiometricsScreenProps) {
  const t = useT("mobileAuth.biometric");
  const method = useSession((s) => s.biometricMethod);
  const enableBiometrics = useSession((s) => s.enableBiometrics);
  const declineBiometrics = useSession((s) => s.declineBiometrics);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const enable = async () => {
    setBusy(true);
    setError(null);
    const result = await enableBiometrics(t("confirmPrompt", { method }), t("cancel"));
    setBusy(false);
    if (result === "enabled") onDone();
    else if (result === "unavailable") setError(t("unavailable"));
    else if (result !== "cancelled") setError(t("enableFailed", { method }));
  };

  return (
    <AuthScreen
      title={t("offerTitle", { method })}
      lead={t("offerBody", { method })}
      testID="enable-biometrics"
    >
      <FormMessage message={error} testID="enable-biometrics-error" />
      <Button
        label={t("enable", { method })}
        onPress={() => void enable()}
        loading={busy}
        testID="enable-biometrics-yes"
      />
      <Button
        label={t("notNow")}
        variant="ghost"
        disabled={busy}
        onPress={() => {
          void declineBiometrics().then(onDone);
        }}
        testID="enable-biometrics-no"
      />
    </AuthScreen>
  );
}
