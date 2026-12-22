"use client";

/**
 * Z-02-T07: gives client code the request's CSP nonce for the `<style>` elements it adds.
 *
 * The dialog's scroll lock (react-remove-scroll, through Radix) injects a small `<style>` when a
 * dialog opens and reads its nonce from webpack's `__webpack_nonce__`. Without it the strict
 * `style-src 'nonce-…'` policy blocks that style (a console CSP error on every dialog page). The
 * assignment runs during the first render, before any dialog can open. Renders nothing.
 */
// Webpack's free variable: assigning it sets the runtime's nonce, reading it returns that nonce.
declare let __webpack_nonce__: string | undefined;

export function StyleNonce({ nonce }: { nonce: string | undefined }) {
  if (nonce && typeof window !== "undefined") {
    try {
      __webpack_nonce__ = nonce;
    } catch {
      // Outside webpack (unit tests) there is no runtime to tell.
    }
  }
  return null;
}

/** The request's style nonce in the browser, once `StyleNonce` has run (else `undefined`). */
export function styleNonce(): string | undefined {
  return typeof __webpack_nonce__ === "string" ? __webpack_nonce__ : undefined;
}

/**
 * The same document with the page's nonce on its first `<style>` element: an `iframe srcdoc`
 * inherits the page's CSP, so a server-rendered preview's stylesheet is otherwise blocked.
 */
export function withStyleNonce(html: string, nonce: string | undefined = styleNonce()): string {
  if (!nonce || !/^[A-Za-z0-9+/=_-]+$/.test(nonce)) return html;
  return html.replace(/<style(?=[\s>])/i, `<style nonce="${nonce}"`);
}
