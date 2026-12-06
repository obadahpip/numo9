"use client";

import { usePathname } from "next/navigation";
import { useEffect } from "react";

import { configureAnalytics, trackEvent } from "../analytics";

/**
 * Cookie-less analytics hook-up (Q-01-T08): configures `trackEvent` and sends one `pageview` per
 * route change. Renders nothing. Without an endpoint it does nothing at all.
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
  return null;
}
