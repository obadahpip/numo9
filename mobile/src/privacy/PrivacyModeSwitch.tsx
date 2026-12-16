/** Y-01-T29: the "Privacy mode" switch for Settings (Y-02-T44) and quick toggles. */
import { useT } from "@/i18n";
import { Switch } from "@/ui";

import { usePrivacyMode } from "./context";

export function PrivacyModeSwitch({ testID }: { testID?: string }) {
  const t = useT("mobilePlatform.privacy");
  const { privacyMode, setPrivacyMode } = usePrivacyMode();
  return (
    <Switch
      label={t("modeLabel")}
      description={t("modeDescription")}
      value={privacyMode}
      onValueChange={setPrivacyMode}
      testID={testID}
    />
  );
}
