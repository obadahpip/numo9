/**
 * Embedded Stripe onboarding (P-01-T14, ADR-0017): Stripe's Connect embedded "account onboarding"
 * component, loaded with `@stripe/connect-js` from the publishable key and the Account Session
 * client secret the API returned. When it can't load (blocked script, no network to Stripe), the
 * screen offers the hosted Account Link instead.
 */
export interface EmbeddedOnboarding {
  /** Unmounts the component. */
  destroy: () => void;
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
  return { destroy: () => container.replaceChildren() };
}
