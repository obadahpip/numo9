// Test harness: the sign-in screens wired the way app/(auth)/ routes wire them
// (src/features/auth/useAuthNavigation.ts), with a plain state machine instead of Expo Router.
import { useState, type ReactNode } from "react";

import { SessionProvider, useSessionContext, type Session, type SignInOutcome } from "@/auth";
import { EnableBiometricsScreen } from "@/features/auth/EnableBiometricsScreen";
import { SignInScreen } from "@/features/auth/SignInScreen";
import { TwoFactorScreen } from "@/features/auth/TwoFactorScreen";
import { UnlockScreen } from "@/features/auth/UnlockScreen";
import { VerifyEmailScreen } from "@/features/auth/VerifyEmailScreen";
import { Text } from "@/ui";

export type Route = "signIn" | "verifyEmail" | "twoFactor" | "unlock" | "enableBiometrics" | "home";

export function sessionWrapper(session: Session) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return (
      <SessionProvider session={session} restore={false}>
        {children}
      </SessionProvider>
    );
  };
}

export function AuthFlow({ start = "signIn" }: { start?: Route }) {
  const [route, setRoute] = useState<Route>(start);
  const [history, setHistory] = useState<Route[]>([]);
  const { store } = useSessionContext();
  const go = (next: Route) => {
    setHistory((h) => [...h, route]);
    setRoute(next);
  };
  const back = () => setRoute(history.at(-1) ?? "signIn");
  const onOutcome = (outcome: SignInOutcome) => {
    if (outcome === "needsTwoFactor") go("twoFactor");
    else if (outcome === "verifyEmail") go("verifyEmail");
    else go(store.getState().offerBiometrics ? "enableBiometrics" : "home");
  };
  switch (route) {
    case "signIn":
      return <SignInScreen onOutcome={onOutcome} />;
    case "verifyEmail":
      return <VerifyEmailScreen onOutcome={onOutcome} onBack={() => setRoute("signIn")} />;
    case "twoFactor":
      return <TwoFactorScreen onOutcome={onOutcome} onCancel={back} />;
    case "unlock":
      return (
        <UnlockScreen
          onUnlocked={() => go("home")}
          onOutcome={onOutcome}
          onSignedOut={() => setRoute("signIn")}
        />
      );
    case "enableBiometrics":
      return <EnableBiometricsScreen onDone={() => go("home")} />;
    default:
      return <Text testID={`route-${route}`}>{route}</Text>;
  }
}
