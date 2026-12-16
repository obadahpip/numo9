// Y-01-T16: "Verify your email" with resend. The backend sends a new verification link each
// time an unverified person signs in (numo9.mobile.oauth, allauth's own rate limit applies) — so
// "Send the link again" and "I've opened the link" both repeat the sign-in with the credentials
// kept in memory: verified → signed in; still unverified → a new link is on its way.
import { useState } from "react";

import { useSession, type SignInOutcome } from "@/auth";
import { useT } from "@/i18n";
import { Button } from "@/ui";

import { AuthScreen, FormMessage } from "./components";
import { useAuthErrorMessage } from "./messages";

export interface VerifyEmailScreenProps {
  onOutcome: (outcome: Exclude<SignInOutcome, "verifyEmail">) => void;
  /** "Use a different account": back to the sign-in screen. */
  onBack: () => void;
}

export function VerifyEmailScreen({ onOutcome, onBack }: VerifyEmailScreenProps) {
  const t = useT();
  const message = useAuthErrorMessage();
  const email = useSession((s) => s.verifyEmail) ?? "";
  const resendVerification = useSession((s) => s.resendVerification);
  const cancelVerification = useSession((s) => s.cancelVerification);
  const [busy, setBusy] = useState<"continue" | "resend" | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const retry = async (which: "continue" | "resend") => {
    setBusy(which);
    setError(null);
    setInfo(null);
    try {
      const outcome = await resendVerification();
      setBusy(null);
      if (outcome === "verifyEmail") {
        setInfo(
          t(
            which === "continue"
              ? "mobileAuth.verifyEmail.notYet"
              : "mobileAuth.verifyEmail.resent",
            { email },
          ),
        );
      } else {
        onOutcome(outcome);
      }
    } catch (failure) {
      setBusy(null);
      setError(message(failure, "signIn"));
    }
  };

  return (
    <AuthScreen
      title={t("mobileAuth.verifyEmail.title")}
      lead={t("mobileAuth.verifyEmail.lead", { email })}
      testID="verify-email"
    >
      <FormMessage message={info} tone="info" testID="verify-email-info" />
      <FormMessage message={error} testID="verify-email-error" />
      <Button
        label={t("mobileAuth.verifyEmail.continue")}
        onPress={() => void retry("continue")}
        loading={busy === "continue"}
        disabled={busy !== null}
        testID="verify-email-continue"
      />
      <Button
        label={t("mobileAuth.verifyEmail.resend")}
        variant="secondary"
        onPress={() => void retry("resend")}
        loading={busy === "resend"}
        disabled={busy !== null}
        testID="verify-email-resend"
      />
      <Button
        label={t("mobileAuth.verifyEmail.back")}
        variant="ghost"
        onPress={() => {
          cancelVerification();
          onBack();
        }}
        testID="verify-email-back"
      />
    </AuthScreen>
  );
}
