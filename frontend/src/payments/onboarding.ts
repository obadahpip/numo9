/**
 * Embedded Stripe onboarding (P-01-T14, ADR-0020): Stripe's Connect embedded "account onboarding"
 * component, loaded with `@stripe/connect-js` from the publishable key and the Account Session
 * client secret the API returned. When it can't load (blocked script, no network to Stripe), the
 * screen offers the hosted Account Link instead.
 */
export interface EmbeddedOnboarding {
  /** Unmounts the component. */
  destroy: () => void;
}

/** How long Stripe's script may take before the screen offers the hosted page instead. */
export const LOAD_TIMEOUT_MS = 8_000;

/**
 * Resolves when Stripe's Connect script is loaded (``window.StripeConnect``), rejects when the
 * script fails (blocked, offline) or doesn't arrive in time: connect-js itself doesn't report it.
 */
export function connectScriptLoaded(timeoutMs = LOAD_TIMEOUT_MS): Promise<void> {
  return new Promise((resolve, reject) => {
    const started = Date.now();
    const loaded = () => "StripeConnect" in window;
    const script = document.querySelector<HTMLScriptElement>(
      'script[src^="https://connect-js.stripe.com"]',
    );
    script?.addEventListener("error", () => reject(new Error("Stripe Connect script failed")));
    const check = () => {
      if (loaded()) resolve();
      else if (Date.now() - started > timeoutMs) reject(new Error("Stripe Connect timed out"));
      else window.setTimeout(check, 250);
    };
    check();
  });
}

export async function mountOnboarding(
  container: HTMLElement,
  publishableKey: string,
  clientSecret: string,
  onExit: () => void,
): Promise<EmbeddedOnboarding> {
  const { loadConnectAndInitialize } = await import("@stripe/connect-js");
  const instance = loadConnectAndInitialize({
    publishableKey,
    fetchClientSecret: async () => clientSecret,
    appearance: { variables: { colorPrimary: "#111111", borderRadius: "6px" } },
  });
  const element = instance.create("account-onboarding") as HTMLElement & {
    setOnExit?: (listener: () => void) => void;
  };
  element.setOnExit?.(onExit);
  container.replaceChildren(element);
  try {
    await connectScriptLoaded();
  } catch (error) {
    container.replaceChildren();
    throw error;
  }
  return { destroy: () => container.replaceChildren() };
}
