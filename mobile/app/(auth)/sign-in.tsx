import { SignInScreen, useAuthNavigation } from "@/features/auth";

export default function SignInRoute() {
  const { onOutcome } = useAuthNavigation();
  return <SignInScreen onOutcome={onOutcome} />;
}
