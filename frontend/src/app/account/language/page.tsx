import { AppShell } from "@/components/AppShell";
import { LanguageRegionScreen } from "@/profile/LanguageRegionScreen";

/** Profile › Language and region (X-01-T12), `/account/language`. */
export default function LanguageRegionPage() {
  return (
    <AppShell>
      <LanguageRegionScreen />
    </AppShell>
  );
}
