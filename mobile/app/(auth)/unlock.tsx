import { useRouter } from "expo-router";

import { UnlockScreen, useAuthNavigation } from "@/features/auth";

export default function UnlockRoute() {
  const router = useRouter();
  const { onOutcome, toSignIn, toHome } = useAuthNavigation();
  // Back to where the person was when the app locked (the shell pushed this route), else Home.
  const resume = () => (router.canGoBack() ? router.back() : toHome());
  return <UnlockScreen onUnlocked={resume} onOutcome={onOutcome} onSignedOut={toSignIn} />;
}
