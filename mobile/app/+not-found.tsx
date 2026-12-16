// Y-01-T32: an app link or route that doesn't exist — never a blank screen.
import { useRouter } from "expo-router";

import { RouteNotFoundScreen } from "@/errors";

export default function NotFound() {
  const router = useRouter();
  return <RouteNotFoundScreen onHome={() => router.replace("/")} />;
}
