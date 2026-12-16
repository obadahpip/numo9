// Y-01-T16: native sign-in (UX §3.3 "Welcome / Sign in"). Email + password posted to the token
// endpoint (password grant of the first-party client); the OS offers saved passwords
// (textContentType / autoComplete). Wrong credentials, unverified email, locked account
// (with the wait), the security check (CAPTCHA, web only) and offline each get their own text.
import * as WebBrowser from "expo-web-browser";
import { useRef, useState, type ComponentRef } from "react";
import { TextInput } from "react-native";

import { resolveApiBaseUrl } from "@/api";
import { useSession, type SignInOutcome } from "@/auth";
import { useT } from "@/i18n";
import { Button, TextField } from "@/ui";

import { AuthScreen, FormMessage, PasswordField } from "./components";
import { useAuthErrorMessage } from "./messages";

export interface SignInScreenProps {
  /** Where the sign-in landed: signed in, 2FA code needed, or email verification needed. */
  onOutcome: (outcome: SignInOutcome) => void;
  /** "Forgot your password?" — default: the web's reset page in the in-app browser. */
  onForgotPassword?: () => void;
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function SignInScreen({ onOutcome, onForgotPassword }: SignInScreenProps) {
  const t = useT();
  const message = useAuthErrorMessage();
  const signIn = useSession((s) => s.signIn);
  const endedReason = useSession((s) => s.endedReason);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [emailError, setEmailError] = useState<string | null>(null);
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const passwordRef = useRef<ComponentRef<typeof TextInput>>(null);

  const submit = async () => {
    const trimmed = email.trim();
    const eError =
      trimmed === ""
        ? t("mobileAuth.signIn.emailRequired")
        : EMAIL.test(trimmed)
          ? null
          : t("auth.common.emailInvalid");
    const pError = password === "" ? t("auth.common.passwordRequired") : null;
    setEmailError(eError);
    setPasswordError(pError);
    setFormError(null);
    if (eError || pError) return;
    setBusy(true);
    try {
      const outcome = await signIn(trimmed, password);
      setBusy(false);
      if (outcome === "signedIn") setPassword("");
      onOutcome(outcome);
    } catch (error) {
      setBusy(false);
      setFormError(message(error, "signIn"));
    }
  };

  const forgot =
    onForgotPassword ??
    (() => {
      void WebBrowser.openBrowserAsync(`${resolveApiBaseUrl()}/reset`);
    });

  return (
    <AuthScreen title={t("auth.login.title")} lead={t("mobileAuth.signIn.lead")} testID="sign-in">
      <FormMessage
        message={
          endedReason === "session_ended" && !formError ? t("mobileAuth.signIn.sessionEnded") : null
        }
        tone="info"
        testID="sign-in-ended"
      />
      <FormMessage message={formError} testID="sign-in-error" />
      <TextField
        label={t("auth.common.email")}
        value={email}
        onChangeText={setEmail}
        error={emailError}
        keyboardType="email-address"
        autoCapitalize="none"
        autoCorrect={false}
        textContentType="username"
        autoComplete="email"
        importantForAutofill="yes"
        returnKeyType="next"
        submitBehavior="submit"
        onSubmitEditing={() => passwordRef.current?.focus()}
        testID="sign-in-email"
      />
      <PasswordField
        ref={passwordRef}
        label={t("auth.common.password")}
        value={password}
        onChangeText={setPassword}
        error={passwordError}
        returnKeyType="go"
        onSubmitEditing={() => void submit()}
        testID="sign-in-password"
      />
      <Button
        label={t("auth.login.submit")}
        onPress={() => void submit()}
        loading={busy}
        testID="sign-in-submit"
      />
      <Button
        label={t("auth.login.forgot")}
        variant="ghost"
        accessibilityHint={t("mobileAuth.signIn.forgotHint")}
        onPress={forgot}
        testID="sign-in-forgot"
      />
    </AuthScreen>
  );
}
