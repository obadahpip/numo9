// Y-01-T19: the app lock (UX flow 2 "Return unlock"). Biometric first (prompted on arrival);
// fallbacks: the Numo9 password (a full sign-in at the token endpoint — 2FA included), or the
// phone's passcode after the OS locked the sensor out. When the fingerprints / faces of the
// phone changed, biometric unlock is switched off and only the password unlocks.
import { useEffect, useRef, useState } from "react";

import { useSession, type SignInOutcome, type UnlockDecision } from "@/auth";
import { useT } from "@/i18n";
import { Button } from "@/ui";

import { AuthScreen, FormMessage, PasswordField } from "./components";
import { useAuthErrorMessage } from "./messages";

export interface UnlockScreenProps {
  /** Unlocked with the biometric or the phone's passcode. */
  onUnlocked: () => void;
  /** The password fallback went through the sign-in (signed in, or 2FA code needed). */
  onOutcome: (outcome: SignInOutcome) => void;
  onSignedOut: () => void;
}

export function UnlockScreen({ onUnlocked, onOutcome, onSignedOut }: UnlockScreenProps) {
  const t = useT();
  const errorMessage = useAuthErrorMessage();
  const email = useSession((s) => s.email) ?? "";
  const method = useSession((s) => s.biometricMethod);
  const biometricEnabled = useSession((s) => s.biometricEnabled);
  const passwordRequired = useSession((s) => s.passwordRequired);
  const lockedOut = useSession((s) => s.biometricLockedOut);
  const actions = useSession();
  const [usePassword, setUsePassword] = useState(false);
  const [password, setPassword] = useState("");
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const prompted = useRef(false);

  const passwordMode = usePassword || passwordRequired || !biometricEnabled;

  const describe = (decision: UnlockDecision | "unlocked"): string | null => {
    switch (decision) {
      case "invalidated":
        return t("mobileAuth.unlock.invalidated");
      case "lockout":
        return t("mobileAuth.unlock.lockout");
      case "failed":
      case "unavailable":
        return t("mobileAuth.unlock.failed");
      default:
        return null;
    }
  };

  const biometric = async () => {
    setMessage(null);
    const decision = await actions.unlockWithBiometrics(t("mobileAuth.unlock.prompt"));
    if (decision === "unlocked") onUnlocked();
    else setMessage(describe(decision));
  };

  const devicePasscode = async () => {
    const result = await actions.unlockWithDevicePasscode(
      t("mobileAuth.unlock.prompt"),
      t("mobileAuth.biometric.cancel"),
    );
    if (result === "unlocked") onUnlocked();
    else setMessage(describe(result));
  };

  const submitPassword = async () => {
    if (password === "") {
      setPasswordError(t("auth.common.passwordRequired"));
      return;
    }
    setPasswordError(null);
    setMessage(null);
    setBusy(true);
    try {
      const outcome = await actions.unlockWithPassword(password);
      setBusy(false);
      setPassword("");
      onOutcome(outcome);
    } catch (error) {
      setBusy(false);
      setMessage(errorMessage(error, "signIn"));
    }
  };

  // Prompt once on arrival (the OS sheet appears over the lock screen).
  useEffect(() => {
    if (prompted.current || passwordMode) return;
    prompted.current = true;
    void biometric();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per mount
  }, []);

  return (
    <AuthScreen
      title={t("mobileAuth.unlock.title")}
      lead={
        passwordMode
          ? t("mobileAuth.unlock.passwordLead", { email })
          : t("mobileAuth.unlock.lead", { email })
      }
      testID="unlock"
    >
      <FormMessage
        message={message ?? (passwordRequired ? t("mobileAuth.unlock.invalidated") : null)}
        tone={passwordRequired && message === null ? "info" : "danger"}
        testID="unlock-message"
      />
      {passwordMode ? (
        <>
          {/* The account name lets the keychain offer the saved password. */}
          <PasswordField
            label={t("auth.common.password")}
            value={password}
            onChangeText={setPassword}
            error={passwordError}
            autoFocus
            returnKeyType="go"
            onSubmitEditing={() => void submitPassword()}
            testID="unlock-password"
          />
          <Button
            label={t("mobileAuth.unlock.submit")}
            onPress={() => void submitPassword()}
            loading={busy}
            testID="unlock-submit"
          />
          {biometricEnabled && !passwordRequired ? (
            <Button
              label={t("mobileAuth.unlock.useBiometric", { method })}
              variant="ghost"
              onPress={() => {
                setUsePassword(false);
                void biometric();
              }}
              testID="unlock-use-biometric"
            />
          ) : null}
        </>
      ) : (
        <>
          <Button
            label={t("mobileAuth.unlock.unlockWith", { method })}
            onPress={() => void biometric()}
            testID="unlock-biometric"
          />
          {lockedOut ? (
            <Button
              label={t("mobileAuth.unlock.useDevicePasscode")}
              variant="secondary"
              onPress={() => void devicePasscode()}
              testID="unlock-passcode"
            />
          ) : null}
          <Button
            label={t("mobileAuth.unlock.usePassword")}
            variant="ghost"
            onPress={() => {
              setMessage(null);
              setUsePassword(true);
            }}
            testID="unlock-use-password"
          />
        </>
      )}
      <Button
        label={t("mobileAuth.unlock.signOut")}
        variant="ghost"
        onPress={() => {
          void actions.signOut("user").then(onSignedOut);
        }}
        testID="unlock-sign-out"
      />
    </AuthScreen>
  );
}
