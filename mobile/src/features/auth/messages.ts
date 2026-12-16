// Y-01-T16 / T17: the text for a refused sign-in — the web's `auth` texts where they fit
// (same words on both), `mobileAuth` for the app's own cases. Never "Something went wrong" alone:
// server errors carry the support reference.
import { AuthError, minutesToWait } from "@/auth";
import { useT } from "@/i18n";
import { shortReference } from "@/ui";

export type AuthErrorContext = "signIn" | "twoFactor" | "recovery";

export function useAuthErrorMessage() {
  const t = useT();
  return (error: unknown, context: AuthErrorContext = "signIn"): string => {
    if (!(error instanceof AuthError)) {
      return t("auth.common.serverError");
    }
    const attempts =
      error.remainingAttempts !== null
        ? ` ${t("mobileAuth.signIn.attemptsLeft", { count: error.remainingAttempts })}`
        : "";
    switch (error.kind) {
      case "invalid_credentials":
        return t("auth.login.mismatch") + attempts;
      case "mfa_invalid":
        return (
          (context === "recovery"
            ? t("auth.twoFactor.wrongRecovery")
            : t("auth.twoFactor.wrongCode")) + attempts
        );
      case "locked":
        return context === "signIn"
          ? t("auth.login.locked", { minutes: minutesToWait(error.retryAfterSeconds) })
          : t("mobileAuth.twoFactor.locked", { minutes: minutesToWait(error.retryAfterSeconds) });
      case "captcha_required":
        return t("mobileAuth.signIn.captchaRequired");
      case "offline":
        return t("auth.common.offline");
      case "session_ended":
        return t("mobileAuth.signIn.sessionEnded");
      case "email_unverified":
      case "mfa_required":
        return error.description ?? t("auth.common.serverError");
      case "server":
        return `${t("auth.common.serverError")} ${t("mobileUi.error.reference", {
          code: shortReference(error.reference),
        })}`;
    }
  };
}
