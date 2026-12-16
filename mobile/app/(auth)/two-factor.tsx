import { useRouter } from "expo-router";

import { TwoFactorScreen, useAuthNavigation } from "@/features/auth";

export default function TwoFactorRoute() {
  const router = useRouter();
  const { onOutcome } = useAuthNavigation();
  return <TwoFactorScreen onOutcome={onOutcome} onCancel={() => router.back()} />;
}
