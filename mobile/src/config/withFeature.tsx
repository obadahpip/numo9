/**
 * Y-01-T31: feature kill-switch. A feature switched off in the remote config (U-06 flag `false`)
 * renders a clear "temporarily unavailable" state instead of the screen — never a crash, never a
 * blank. Switch a defective mobile feature off without a store release.
 *
 *   export default withFeature("mobile.capture", { feature: t("capture") })(CaptureScreen);
 *   if (!useFeature("mobile.approvals")) return <FeatureUnavailable />;
 */
import type { ComponentType } from "react";
import { Linking } from "react-native";

import { useT } from "@/i18n";
import { EmptyState } from "@/ui";

import { useFeature, useRemoteConfig } from "./RemoteConfigProvider";

export interface FeatureUnavailableProps {
  /** The feature's display name in the current language ("Receipt capture"). */
  feature?: string;
  onOpenUrl?: (url: string) => void;
  testID?: string;
}

export function FeatureUnavailable({
  feature,
  onOpenUrl,
  testID = "feature-unavailable",
}: FeatureUnavailableProps) {
  const t = useT("mobilePlatform.featureOff");
  const { config } = useRemoteConfig();
  const status = config.urls.status;
  return (
    <EmptyState
      testID={testID}
      icon="warning"
      title={t("title")}
      body={feature ? t("body", { feature }) : t("bodyNoFeature")}
      action={
        status
          ? {
              label: t("status"),
              onPress: () => (onOpenUrl ? onOpenUrl(status) : void Linking.openURL(status)),
            }
          : undefined
      }
    />
  );
}

export interface WithFeatureOptions {
  /** Display name for the unavailable state. */
  feature?: string;
  /** Replace the default unavailable state. */
  Fallback?: ComponentType;
}

/** HOC: render `Component` only while `flag` is on; otherwise the unavailable state. */
export function withFeature(flag: string, options: WithFeatureOptions = {}) {
  return function wrap<P extends object>(Component: ComponentType<P>): ComponentType<P> {
    function FeatureGated(props: P) {
      const enabled = useFeature(flag);
      if (enabled) return <Component {...props} />;
      const { Fallback } = options;
      return Fallback ? <Fallback /> : <FeatureUnavailable feature={options.feature} />;
    }
    FeatureGated.displayName = `withFeature(${flag})(${Component.displayName ?? Component.name ?? "Component"})`;
    return FeatureGated;
  };
}
