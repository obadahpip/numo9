// Y-01-T20: the app shell's platform pieces — import from "@/shell".
export { ApiProvider, appApiClient, useApi } from "./api";
export { AppProviders, type AppProvidersProps } from "./AppProviders";
export { setSignedInEmail, signedInUserKey, userKeyForEmail } from "./identity";
export { SHELL_PREFS_KEY, useShellPrefs, type Experience, type ShellPrefs } from "./prefs";
export { RootNavigator } from "./RootNavigator";
export { installSessionLayers, meQueryKey, SessionBridge } from "./SessionBridge";
export { SessionRouter } from "./SessionRouter";
