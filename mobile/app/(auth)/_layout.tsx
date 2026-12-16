// Y-01-T16…T19: the sign-in routes. They need <SessionProvider> (from "@/auth") above them —
// mounted by the app shell's root layout.
import { Stack } from "expo-router";

export default function AuthLayout() {
  return <Stack screenOptions={{ headerShown: false, gestureEnabled: true }} />;
}
