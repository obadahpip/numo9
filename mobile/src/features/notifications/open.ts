// Y-02-T42 / T43: open a link the API sent (a notification's `link`, a search result's `url`):
// a record the app has a screen for → its app route through the link router (organisation check,
// "Switch to <Org>?"); any other page of the web app → the in-app browser.
import { webUrl, openWeb } from "@/features/more/web";
import { linkRoute, parseRecordLink } from "@/links";

export interface Navigator {
  push: (href: never) => void;
}

/** Where `link` opens: "app" (pushed), "web" (in-app browser) or "none" (no link). */
export function openLink(
  link: string | null | undefined,
  router: Navigator,
): "app" | "web" | "none" {
  if (!link) return "none";
  const record = parseRecordLink(link);
  if (record) {
    router.push(linkRoute(record) as never);
    return "app";
  }
  if (!link.startsWith("/") && !/^https:\/\//.test(link)) return "none";
  openWeb(webUrl(link));
  return "web";
}

/** Would `link` open an app screen (true) or the web (false)? */
export function opensInApp(link: string | null | undefined): boolean {
  return parseRecordLink(link) !== null;
}
