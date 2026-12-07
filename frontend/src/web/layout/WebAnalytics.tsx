"use client";

import { usePathname } from "next/navigation";
import { useEffect } from "react";

import { configureAnalytics, trackEvent } from "../analytics";
import { ctaOf } from "../funnelEvents";

/**
 * Cookie-less analytics hook-up (Q-01-T08, funnel Q-01-T26): configures `trackEvent`, sends one
 * `pageview` per route change and a `cta_click` for every click on a call to action (one listener
 * on the document: `data-cta` elements and CMS block links to a funnel entry — `funnelEvents.ts`).
 * Renders nothing. Without an endpoint it does nothing at all.
 */
export function WebAnalytics({ endpoint, domain }: { endpoint: string | null; domain: string }) {
  const pathname = usePathname();
  useEffect(() => {
    configureAnalytics(endpoint ? { endpoint, domain } : null);
    return () => configureAnalytics(null);
  }, [endpoint, domain]);
  useEffect(() => {
    if (endpoint) trackEvent("pageview");
  }, [endpoint, pathname]);
  useEffect(() => {
    if (!endpoint) return;
    const onClick = (event: MouseEvent) => {
      const found = ctaOf(event.target);
      if (found) trackEvent("cta_click", found);
    };
    document.addEventListener("click", onClick, { capture: true });
    return () => document.removeEventListener("click", onClick, { capture: true });
  }, [endpoint]);
  return null;
}
