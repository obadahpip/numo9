import { EnableBiometricsScreen, useAuthNavigation } from "@/features/auth";

export default function EnableBiometricsRoute() {
  const { toHome } = useAuthNavigation();
  return <EnableBiometricsScreen onDone={toHome} />;
}
