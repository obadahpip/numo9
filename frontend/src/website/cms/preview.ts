/**
 * Preview mode (Q-03-T08): the editor's signed token → Next.js draft mode.
 *
 * `/api/cms/preview?token=…` asks the backend whether the token is valid (it answers the page's
 * latest revision); only then is draft mode turned on, with the token kept in an http-only cookie
 * (`CMS_PREVIEW_COOKIE`, one hour, like the token), and the browser sent to the page. A page in
 * draft mode with the cookie reads the preview endpoint; everyone else reads published content.
 * `/api/cms/preview/exit` turns it off.
 */
export const CMS_PREVIEW_COOKIE = "numo9_cms_preview";
export const CMS_PREVIEW_MAX_AGE = 3600;

/** Only site paths are followed after exit (never another origin: no open redirect). */
export function safeReturnPath(value: string | null): string {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.includes("\\")) {
    return "/";
  }
  return value;
}
