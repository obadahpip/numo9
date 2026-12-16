// Y-01-T17: the authenticator code (UX §3.3 "2FA code"). One field with the OS one-time-code
// autofill (iOS textContentType oneTimeCode, Android autoComplete sms-otp); 6 digits submit by
// themselves. "Use a recovery code instead" switches to a recovery code. A wrong code says so
// (and the attempts left when the backend sends them); too many wrong codes lock the account —
// the message names the wait (429 Retry-After).
import { useState } from "react";
import { Platform } from "react-native";

import { AuthError, useSession, type SignInOutcome } from "@/auth";
import { useT } from "@/i18n";
import { Button, TextField } from "@/ui";

import { AuthScreen, FormMessage } from "./components";
import { useAuthErrorMessage } from "./messages";

export interface TwoFactorScreenProps {
  onOutcome: (outcome: SignInOutcome) => void;
  /** Cancel: back to the sign-in (or unlock) screen. */
  onCancel: () => void;
}

const CODE_LENGTH = 6;

export function TwoFactorScreen({ onOutcome, onCancel }: TwoFactorScreenProps) {
  const t = useT();
  const message = useAuthErrorMessage();
  const submitTwoFactor = useSession((s) => s.submitTwoFactor);
  const cancelTwoFactor = useSession((s) => s.cancelTwoFactor);
  const [mode, setMode] = useState<"app" | "recovery">("app");
  const [code, setCode] = useState("");
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (value: string = code) => {
    const clean = value.replace(/\s+/g, "");
    if (mode === "app" && !new RegExp(`^\\d{${CODE_LENGTH}}$`).test(clean)) {
      setFieldError(t("auth.twoFactor.codeIncomplete"));
      return;
    }
    if (mode === "recovery" && clean === "") {
      setFieldError(t("auth.twoFactor.recoveryMissing"));
      return;
    }
    setFieldError(null);
    setFormError(null);
    setBusy(true);
    try {
      const outcome = await submitTwoFactor(clean);
      setBusy(false);
      onOutcome(outcome);
    } catch (error) {
      setBusy(false);
      setCode("");
      if (error instanceof AuthError && error.kind === "session_ended") {
        setFormError(t("auth.twoFactor.expired"));
        return;
      }
      setFormError(message(error, mode === "recovery" ? "recovery" : "twoFactor"));
    }
  };

  const onChange = (value: string) => {
    if (mode === "app") {
      const digits = value.replace(/\D/g, "").slice(0, CODE_LENGTH);
      setCode(digits);
      if (digits.length === CODE_LENGTH && !busy) void submit(digits);
    } else {
      setCode(value);
    }
  };

  const switchMode = () => {
    setMode((m) => (m === "app" ? "recovery" : "app"));
    setCode("");
    setFieldError(null);
    setFormError(null);
  };

  return (
    <AuthScreen
      title={t("auth.twoFactor.title")}
      lead={mode === "app" ? t("auth.twoFactor.lead") : t("auth.twoFactor.recoveryLead")}
      testID="two-factor"
    >
      <FormMessage message={formError} testID="two-factor-error" />
      {mode === "app" ? (
        <TextField
          key="app"
          label={t("auth.twoFactor.codeLabel")}
          value={code}
          onChangeText={onChange}
          error={fieldError}
          keyboardType="number-pad"
          inputMode="numeric"
          textContentType="oneTimeCode"
          autoComplete={Platform.OS === "android" ? "sms-otp" : "one-time-code"}
          importantForAutofill="yes"
          maxLength={CODE_LENGTH}
          autoFocus
          returnKeyType="done"
          onSubmitEditing={() => void submit()}
          testID="two-factor-code"
        />
      ) : (
        <TextField
          key="recovery"
          label={t("auth.twoFactor.recoveryLabel")}
          hint={t("auth.twoFactor.recoveryHint")}
          value={code}
          onChangeText={onChange}
          error={fieldError}
          autoCapitalize="none"
          autoCorrect={false}
          autoComplete="off"
          autoFocus
          returnKeyType="done"
          onSubmitEditing={() => void submit()}
          testID="two-factor-recovery"
        />
      )}
      <Button
        label={t("auth.twoFactor.verify")}
        onPress={() => void submit()}
        loading={busy}
        testID="two-factor-submit"
      />
      <Button
        label={mode === "app" ? t("auth.twoFactor.useRecovery") : t("auth.twoFactor.useApp")}
        variant="ghost"
        onPress={switchMode}
        testID="two-factor-switch"
      />
      <Button
        label={t("mobileAuth.twoFactor.cancel")}
        variant="ghost"
        onPress={() => {
          cancelTwoFactor();
          onCancel();
        }}
        testID="two-factor-cancel"
      />
    </AuthScreen>
  );
}
