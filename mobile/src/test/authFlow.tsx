// Test harness: the sign-in screens wired the way app/(auth)/ routes wire them, with a plain
// state machine instead of Expo Router.
import { useState, type ReactNode } from "react";

import { SessionProvider, type Session, type SignInOutcome } from "@/auth";
import { Text } from "@/ui";

import { SignInScreen } from "@/features/auth/SignInScreen";
import { TwoFactorScreen } from "@/features/auth/TwoFactorScreen";
import { VerifyEmailScreen } from "@/features/auth/VerifyEmailScreen";

export type Route = "signIn" | "verifyEmail" | "twoFactor" | "home";

export function routeFor(outcome: SignInOutcome): Route {
  return outcome === "needsTwoFactor"
    ? "twoFactor"
    : outcome === "verifyEmail"
      ? "verifyEmail"
      : "home";
}

export function sessionWrapper(session: Session) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return (
      <SessionProvider session={session} restore={false}>
        {children}
      </SessionProvider>
    );
  };
}

export function AuthFlow({
  start = "signIn",
  extra = {},
}: {
  start?: Route;
  extra?: Partial<Record<Route, (go: (route: Route) => void) => ReactNode>>;
}) {
  const [route, setRoute] = useState<Route>(start);
  const custom = extra[route];
  if (custom) return <>{custom(setRoute)}</>;
  switch (route) {
    case "signIn":
      return <SignInScreen onOutcome={(o) => setRoute(routeFor(o))} />;
    case "verifyEmail":
      return (
        <VerifyEmailScreen
          onOutcome={(o) => setRoute(routeFor(o))}
          onBack={() => setRoute("signIn")}
        />
      );
    case "twoFactor":
      return (
        <TwoFactorScreen
          onOutcome={(o) => setRoute(routeFor(o))}
          onCancel={() => setRoute("signIn")}
        />
      );
    default:
      return <Text testID={`route-${route}`}>{route}</Text>;
  }
}
