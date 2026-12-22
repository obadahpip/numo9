/**
 * Appearance constants shared by the root layout (server) and `appearance.ts` (client) — this
 * module has no "use client", so the layout receives the real string, not a client reference.
 */

export const APPEARANCE_KEY = "numo9.appearance";

/** Pages rendered inside the application shell (the public website stays light). */
export const APP_PATH = /^\/(o|p|console|account|help|me)(\/|$)/;

/**
 * Pre-paint script (Z-02-T02): on app pages, apply a stored dark or system appearance to <html>
 * before the first paint. Static text — no request data — so it is safe as inline script; the root
 * layout adds the request's CSP nonce.
 */
export const appearanceScript = `(function(){try{if(!${APP_PATH.toString()}.test(location.pathname))return;var v=localStorage.getItem(${JSON.stringify(
  APPEARANCE_KEY,
)});if(v==="dark"||v==="system")document.documentElement.dataset.theme=v;}catch(e){}})();`;
