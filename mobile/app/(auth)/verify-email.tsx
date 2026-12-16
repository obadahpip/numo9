import { VerifyEmailScreen, useAuthNavigation } from "@/features/auth";

export default function VerifyEmailRoute() {
  const { onOutcome, toSignIn } = useAuthNavigation();
  return <VerifyEmailScreen onOutcome={onOutcome} onBack={toSignIn} />;
}
