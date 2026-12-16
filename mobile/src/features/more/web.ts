// Y-02-T35…T41: hand-offs to the Numo9 website (the same host as the API). Pages open in the
// in-app browser (expo-web-browser: SFSafariViewController / Custom Tabs) — paying a tax amount,
// sending a purchase order, anything the app leaves to the web.
import * as WebBrowser from "expo-web-browser";

import { resolveApiBaseUrl } from "@/api";

/** Absolute URL of a web path ("/o/<org>/tax/payments") or of a web href the API sent. */
export function webUrl(path: string, baseUrl: string = resolveApiBaseUrl()): string {
  if (/^https?:\/\//.test(path)) return path;
  return `${baseUrl.replace(/\/$/, "")}${path.startsWith("/") ? path : `/${path}`}`;
}

/** Open a web page in the in-app browser. */
export function openWeb(path: string): void {
  void WebBrowser.openBrowserAsync(webUrl(path)).catch(() => undefined);
}

/** Web pages the screens hand off to. */
export const WEB_PATHS = {
  /** The pay review of one obligation (web Tax ▸ Tax payments, `?obligation=`). */
  payObligation: (org: string, obligation: string) =>
    `/o/${org}/tax/payments?obligation=${encodeURIComponent(obligation)}`,
  taxPayment: (org: string, payment: string) => `/o/${org}/tax/payments/${payment}`,
  loan: (org: string, loan: string) => `/o/${org}/finance/loans/${loan}`,
} as const;
