// Y-01-T20 (wiring): follows the session while the app is open.
//
// - The app lock engages (background ≥ the timeout with biometric unlock on — SessionProvider
//   applies it on AppState "active") → the unlock screen is pushed over whatever was open; the
//   unlock route goes back to it once unlocked (app/(auth)/unlock.tsx).
// - The session ends (Sign out, refresh token refused) → the stack is cleared and sign-in shown.
// Start-up routing is "/"'s job (ShellGate); this only reacts to changes.
import { useRouter, useSegments } from "expo-router";
import { useEffect, useRef } from "react";

import { useSession, type SessionStatus } from "@/auth";

export function SessionRouter() {
  const status = useSession((s) => s.status);
  const router = useRouter();
  const segments = useSegments();
  const previous = useRef<SessionStatus>(status);
  const inAuth = segments[0] === "(auth)";

  useEffect(() => {
    const before = previous.current;
    previous.current = status;
    if (before === status || before === "restoring") return;
    if (status === "locked" && before === "signedIn" && !inAuth) {
      router.push("/unlock");
    } else if (status === "signedOut" && (before === "signedIn" || before === "locked")) {
      if (router.canDismiss()) router.dismissAll();
      router.replace("/sign-in");
    }
  }, [status, router, inAuth]);

  return null;
}
