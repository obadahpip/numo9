/** Cookie-less analytics endpoint (Q-01-T08): an https URL in NUMO9_ANALYTICS_URL, else none. */
export function analyticsEndpoint(raw = process.env.NUMO9_ANALYTICS_URL): string | null {
  const value = raw?.trim();
  if (!value) return null;
  try {
    return new URL(value).protocol === "https:" ? value : null;
  } catch {
    return null;
  }
}

/** The site name the analytics service files events under (NUMO9_ANALYTICS_DOMAIN). */
export function analyticsDomain(raw = process.env.NUMO9_ANALYTICS_DOMAIN): string {
  return raw?.trim() || "numo9";
}
