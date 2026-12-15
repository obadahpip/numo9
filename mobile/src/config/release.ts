/**
 * Y-04-T17: the release name every build and update reports to Sentry —
 * `ca.numo9.app@<version>+<build>` (bundle id, semantic version from mobile/package.json, the
 * store build number set by EAS). It is the @sentry/react-native default, written down here so
 * telemetry (Y-01-T30), the release workflow and the dashboards (Y-04-T24) agree on one name.
 */
import * as Application from "expo-application";

export const PRODUCTION_APP_ID = "ca.numo9.app";

export function releaseName(appId: string, version: string, build: string | number): string {
  if (!/^\d+\.\d+\.\d+$/.test(version)) throw new Error(`not a semantic version: ${version}`);
  if (!/^\d+$/.test(String(build))) throw new Error(`not a build number: ${build}`);
  return `${appId}@${version}+${build}`;
}

/** The running binary's release name, or null where the native values are unknown (tests, web). */
export function currentReleaseName(): string | null {
  const { applicationId, nativeApplicationVersion, nativeBuildVersion } = Application;
  if (!applicationId || !nativeApplicationVersion || !nativeBuildVersion) return null;
  return releaseName(applicationId, nativeApplicationVersion, nativeBuildVersion);
}
