// Y-01-T16…T19: where each sign-in outcome leads (Expo Router, routes under app/(auth)/).
// After a full sign-in: "Use Face ID next time?" once, then Home ("/" — the shell decides between
// Home and the organisation switcher).
import { useRouter } from "expo-router";
import { useCallback } from "react";

import { useSessionContext, type SignInOutcome } from "@/auth";

export const AUTH_ROUTES = {
  signIn: "/sign-in",
  verifyEmail: "/verify-email",
  twoFactor: "/two-factor",
  unlock: "/unlock",
  enableBiometrics: "/enable-biometrics",
  home: "/",
} as const;

export function useAuthNavigation() {
  const router = useRouter();
  const { store } = useSessionContext();
  const onOutcome = useCallback(
    (outcome: SignInOutcome) => {
      if (outcome === "needsTwoFactor") router.push(AUTH_ROUTES.twoFactor);
      else if (outcome === "verifyEmail") router.push(AUTH_ROUTES.verifyEmail);
      else if (store.getState().offerBiometrics) router.replace(AUTH_ROUTES.enableBiometrics);
      else router.replace(AUTH_ROUTES.home);
    },
    [router, store],
  );
  return {
    onOutcome,
    toSignIn: useCallback(() => router.replace(AUTH_ROUTES.signIn), [router]),
    toHome: useCallback(() => router.replace(AUTH_ROUTES.home), [router]),
  };
}
