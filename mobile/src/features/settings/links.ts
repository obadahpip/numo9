// Y-02-T44 / Y-04-T25: help links of Settings — from the remote config (`urls`, GET
// /api/v1/mobile/config: NUMO9_SUPPORT_URL / NUMO9_PRIVACY_URL), else the public site's pages.
import * as WebBrowser from "expo-web-browser";

export const DEFAULT_SUPPORT_URL = "https://numo9.ca/support";
export const DEFAULT_PRIVACY_URL = "https://numo9.ca/privacy";

/** The web page to request the deletion of a Numo9 account (Play listing; Y-04-T08). */
export const ACCOUNT_DELETION_WEB_PATH = "/account/delete";

export function supportUrl(urls: Readonly<Record<string, string>>): string {
  return urls.support || DEFAULT_SUPPORT_URL;
}

export function privacyUrl(urls: Readonly<Record<string, string>>): string {
  return urls.privacy || DEFAULT_PRIVACY_URL;
}

/** Open a help page in the in-app browser. */
export function openHelp(url: string): void {
  void WebBrowser.openBrowserAsync(url).catch(() => undefined);
}
